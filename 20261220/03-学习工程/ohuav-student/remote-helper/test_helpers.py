"""离线验证个人工作区边界，不连接 SSH 或 Docker。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import common
import docker
import download
import ssh
import upload


class HelpersTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(common, 'checked_connection',
                                       side_effect=lambda env, **kw: (*common.connection_options(env=env), {}, {})))
        self.gate = self.enterContext(patch.object(common, 'run_gate', return_value='ACCOUNT_OK'))
        self.runtime = patch.dict(os.environ, {'UAV_RUNTIME_FILE': ''}, clear=False)
        self.runtime.start()
        self.addCleanup(self.runtime.stop)
        self.config = {'REMOTE_HOST': 'server',
                       'REMOTE_PORT': '2222', 'USER_ID': 'student01',
                       'ROS_IMAGE': 'course:test'}
        self.env = patch.object(common, 'read_env', side_effect=lambda: self.config)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.key = patch.object(common, 'key_file', return_value=None)
        self.key.start()
        self.addCleanup(self.key.stop)

    def test_ssh_key_option_is_added(self):
        with patch.object(common, 'key_file', return_value=Path('/tmp/class-key')):
            options, target = common.connection()
        self.assertEqual(options, ['-p', '2222', '-i', '/tmp/class-key', '-o', 'IdentitiesOnly=yes'])
        self.assertEqual(target, 'student01@server')
        self.gate.assert_called_once()

    def test_student_account_defaults_to_work_without_workspace_field(self):
        for user in ('student01', 'student08'):
            self.config = {'REMOTE_HOST': 'pc', 'REMOTE_PORT': '22201', 'USER_ID': user}
            self.assertNotIn('REMOTE_WORKSPACE_ROOT', self.config)
            self.assertEqual(common.remote_path('stage1/keyboard.py'),
                             'work/stage1/keyboard.py')
            command = common.workspace_command('pwd')
            self.assertIn('cd "$HOME"/work', command)
            self.assertIn('REMOTE_WORKSPACE_ROOT=work', command)

    def test_symlink_workspace_cannot_receive_source(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base/'shared').mkdir()
            (base/'work').symlink_to(base/'shared', target_is_directory=True)
            result = subprocess.run(['sh', '-c', common.workspace_command('touch overwritten')],
                                    env={**os.environ, 'HOME':directory})
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((base/'shared/overwritten').exists())

    def test_invalid_identity(self):
        for identity in ('', '../other', 'a/b', '-option', 'a;pwd', 'A'):
            self.config['USER_ID'] = identity
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                common.student_id()

    def test_reject_paths_outside_workspace(self):
        for path in ('/etc/passwd', '../student02', 'a/../../b', '~/.ssh',
                     'C:\\data', 'a\\..\\b', 'a/*', 'a\nb', ''):
            with self.subTest(path=path), self.assertRaises(ValueError):
                common.remote_path(path)

    def test_transfer_arguments_and_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / '中文 file.bin'
            source.write_bytes(bytes(range(256)))
            with patch.object(sys, 'argv', ['upload.py', str(source), 'stage1/']), \
                    patch.object(upload, 'execute', return_value=4) as run:
                self.assertEqual(upload.main(), 4)
                self.assertEqual(run.call_args.args[0], [
                    'scp', '-P', '2222', str(source.resolve()),
                    'student01@server:work/stage1/'])
            with patch.object(sys, 'argv', ['download.py', '-r', 'output/logs', directory]), \
                    patch.object(download, 'execute', return_value=0) as run:
                self.assertEqual(download.main(), 0)
                self.assertEqual(run.call_args.args[0], [
                    'scp', '-P', '2222', '-r',
                    'student01@server:work/output/logs', str(Path(directory).resolve())])

    def test_ssh_terminal(self):
        with patch.object(sys, 'argv', ['ssh.py']), patch.object(ssh, 'execute', return_value=0) as run:
            self.assertEqual(ssh.main(), 0)
            args = run.call_args.args[0]
            self.assertIn('-t', args)
            self.assertIn('work', args[-1])
            self.assertIn('exec "${SHELL:-/bin/sh}" -i', args[-1])

    def test_docker_ssh_preserves_arguments(self):
        with patch.object(sys, 'argv', ['docker.py', 'stage1', 'keyboard', '-t', '--', 'echo', 'hello world']), \
                patch.object(docker, 'execute', return_value=7) as run:
            self.assertEqual(docker.main(), 7)
            args = run.call_args.args[0]
            self.assertEqual(args[:5], ['ssh', '-p', '2222', '-t', 'student01@server'])
            self.assertIn('source ./src/ros_env.sh', args[-1])
            self.assertNotIn('docker run', args[-1])
            self.assertIn('hello world', args[-1])

    def test_named_student_executes_in_existing_environment_without_docker(self):
        # studentNN 未配置 REMOTE_WORKSPACE_ROOT 时应默认进入 ~/work。
        self.config = {'REMOTE_HOST': 'server', 'REMOTE_PORT': '2222', 'USER_ID': 'student02',
                       'ROS_IMAGE': 'course:test'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'work'
            (root/'stage1').mkdir(parents=True)
            (root/'src').mkdir()
            (root/'src/ros_env.sh').write_text('export ROS_DOMAIN_ID=21\n')
            command = ['python3', '-c',
                       'import os,sys; print(os.getcwd()); print(os.environ["ROS_DOMAIN_ID"]); print(sys.argv[1])',
                       'literal $(touch should-not-exist); spaces']
            result = None
            def execute(argv):
                nonlocal result
                self.assertEqual(argv[0], 'bash')
                result = subprocess.run(argv, text=True, capture_output=True)
                return result.returncode
            with patch.object(Path, 'home', return_value=Path(tmp)), \
                    patch.object(docker, 'execute', side_effect=execute), \
                    patch.object(sys, 'argv', ['docker.py', '--local', 'stage1', 'keyboard', '--', *command]):
                self.assertEqual(docker.main(), 0)
            lines = result.stdout.splitlines()
            self.assertEqual(Path(lines[0]).resolve(), (root/'stage1').resolve())
            self.assertEqual(lines[1:], ['21', command[-1]])
            self.assertFalse((root/'stage1/should-not-exist').exists())

    def test_removed_docker_options_fail_before_connection(self):
        for args in (['--image', 'other'], ['--workspace', '/tmp'], ['--writable']):
            with self.subTest(args=args), patch('sys.stderr'), \
                    patch.object(sys, 'argv', ['docker.py', 'stage1', 'keyboard', *args]), \
                    patch.object(docker, 'connection') as connect, patch.object(docker, 'execute') as run:
                with self.assertRaises(SystemExit):
                    docker.main()
                connect.assert_not_called()
                run.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'requires local POSIX shell')
    def test_remote_cwd_and_missing_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'work'
            root.mkdir(parents=True)
            env = {**os.environ, 'HOME': directory}
            result = subprocess.run(['sh', '-c', common.workspace_command('pwd; printf "%s" "$REMOTE_ID"')],
                                    env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, str(root) + '\nstudent01')
            root.rmdir()
            result = subprocess.run(['sh', '-c', common.workspace_command('true; echo SHOULD_NOT_RUN')],
                                    env=env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('SHOULD_NOT_RUN', result.stdout)

    def test_docker_wrong_workspace_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'work'
            root.mkdir(parents=True)
            with patch.object(Path, 'home', return_value=Path(directory)), \
                    patch.object(sys, 'argv', ['docker.py', '--local', 'stage1', 'keyboard']), \
                    patch.object(docker, 'execute') as run:
                with self.assertRaises(ValueError):
                    docker.main()
                run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
