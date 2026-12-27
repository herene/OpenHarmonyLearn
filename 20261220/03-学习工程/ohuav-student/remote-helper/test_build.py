"""构建任务选择和阻塞调用的离线回归。"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import build


class BuildTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        staging = patch('src.uav_staging.ROOT', Path(temporary.name))
        staging.start()
        self.addCleanup(staging.stop)
        env = patch.object(build, 'read_env', return_value={})
        env.start()
        self.addCleanup(env.stop)

    def test_common_download_preserves_active_dependency(self):
        import argparse
        from stage2.robopi.compile import package
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/'common.tar.gz'
            args = argparse.Namespace(task='stage2-common', output=dest, download=True)
            def download(argv):
                Path(argv[-1]).write_bytes(b'archive')
                return 0
            with patch.object(build, 'remote_path', side_effect=lambda path: path), \
                    patch.object(build, 'execute', side_effect=download), \
                    patch.object(package, 'verify_archive', return_value=dict(component='common', version='test')) as verify, \
                    patch.object(package, 'install_archive') as install:
                self.assertEqual(build.finish_remote_build(args, build.component_task(args.task), [], 'pc'), 0)
                verify.assert_called_once()
                install.assert_not_called()
                self.assertEqual(dest.read_bytes(), b'archive')

    def test_stage2_next_steps_only_after_successful_planner_build(self):
        from io import StringIO
        for backend, code in [('super', 0), ('common', 0), ('super', 1)]:
            with self.subTest(backend=backend, code=code), patch.object(sys, 'stdout', new_callable=StringIO) as out, \
                    patch.object(sys, 'argv', ['build.py', 'stage2-'+backend]), \
                    patch.object(build, 'connection', return_value=([], 'pc')), \
                    patch.object(build, 'workspace_command', side_effect=lambda cmd: cmd), \
                    patch.object(build, 'execute', return_value=0), \
                    patch.object(build, 'finish_remote_build', return_value=code):
                self.assertEqual(build.main(), code)
                text = out.getvalue()
                if code or backend == 'common':
                    self.assertNotIn('--backend', text)
                    self.assertNotIn('--personal', text)
                    self.assertNotIn('stage2/sync.py', text)
                elif backend == 'super':
                    self.assertIn('python stage2/sync.py', text)
                    self.assertNotIn('--list', text)
                    self.assertNotIn('stage2.py up', text)
                    self.assertNotIn('--backend', text)

    def test_stage2_defaults_to_shared_builder(self):
        for component in ('super', 'common'):
            with self.subTest(component=component), patch.object(sys, 'argv', [
                    'build.py', 'stage2-' + component, '--clean', '--jobs', '3']), \
                    patch.object(build, 'connection', return_value=([], 'pc')), \
                    patch.object(build, 'workspace_command', side_effect=lambda cmd: cmd), \
                    patch.object(build, 'execute', return_value=9) as run:
                self.assertEqual(build.main(), 9)
                run.assert_called_once_with(['ssh', 'pc',
                    'python3 /workspace/classroom/stage2/robopi/compile/classroom_build.py '
                    + component + ' --config artifacts/robopi-stage2/board-config.local.json --jobs 3 --clean'])

    def test_gcopter_rejected_before_connection(self):
        with self.assertRaises(ValueError):
            build.component_task('stage2-gcopter')
        with patch.object(sys, 'argv', ['build.py', 'stage2-gcopter']), \
                patch('sys.stderr'), patch.object(build, 'connection') as connect:
            with self.assertRaises(SystemExit):
                build.main()
            connect.assert_not_called()

    def test_super_and_common_use_shared_builder_without_source_archive(self):
        for name in ('super', 'common'):
            args = ['build.py', 'stage2-' + name, '--jobs', '2']
            with self.subTest(name=name), patch.object(sys, 'argv', args), \
                    patch.object(build, 'connection', return_value=([], 'pc')), \
                    patch.object(build, 'workspace_command', side_effect=lambda cmd: cmd), \
                    patch.object(build, 'read_env', return_value={'USER_ID': 'student08'}), \
                    patch.object(build, 'remote_path', side_effect=lambda path: path), \
                    patch.object(build, 'execute', return_value=0) as execute:
                self.assertEqual(build.main(), 0)
                execute.assert_called_once_with(['ssh', 'pc',
                    'python3 /workspace/classroom/stage2/robopi/compile/classroom_build.py '
                    + name + ' --config artifacts/robopi-stage2/board-config.local.json --jobs 2'])

    def test_preview_reports_shared_command_and_personal_artifact_offline(self):
        import io
        for name in ('common', 'super'):
            with self.subTest(name=name), patch.object(build, 'connection') as connect, \
                    patch('sys.stdout', new_callable=io.StringIO) as out, \
                    patch.object(sys, 'argv', ['build.py', 'stage2-'+name, '--preview']):
                self.assertEqual(build.main(), 0)
                connect.assert_not_called()
                self.assertIn('classroom_build.py '+name+' --config', out.getvalue())
                self.assertIn('components/'+name+'/release.tar.gz', out.getvalue())

    def test_local_component_needs_no_laptop_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'work'
            root.mkdir()
            with patch.object(Path, 'home', return_value=Path(tmp)), patch.object(build, 'ROOT', root.resolve()), \
                    patch.object(sys, 'argv', ['build.py','stage2-super','--local']), \
                    patch('common.read_env', side_effect=AssertionError('laptop config')), \
                    patch.object(build.subprocess, 'call', return_value=0) as run:
                self.assertEqual(build.main(), 0)
                self.assertEqual(run.call_args.args[0][2], 'super')
                self.assertEqual(run.call_args.kwargs['cwd'], root.resolve())

    def test_preview_rejects_local_execution(self):
        with patch.object(sys, 'argv', ['build.py', 'stage2-super', '--local', '--preview']), \
                patch('sys.stderr'), patch.object(build.subprocess, 'call') as run:
            with self.assertRaises(SystemExit):
                build.main()
            run.assert_not_called()

    def test_removed_component_flag_fails_before_connection(self):
        with patch.object(sys, 'argv', ['build.py', 'stage2-super', '--components']), \
                patch('sys.stderr'), patch.object(build, 'connection') as connect:
            with self.assertRaises(SystemExit):
                build.main()
            connect.assert_not_called()

    def test_unknown_task_rejected(self):
        with patch.object(sys, 'argv', ['build.py', 'unknown']), \
                patch.object(build, 'execute') as run, patch('sys.stderr'):
            with self.assertRaises(SystemExit):
                build.main()
            run.assert_not_called()

    def test_teacher_packaging_belongs_to_workstation(self):
        with patch.object(sys, 'argv', ['build.py', 'stage3-aerovla']), patch('sys.stderr'), \
                patch.object(build, 'connection') as connect, self.assertRaises(SystemExit):
            build.main()
        connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
