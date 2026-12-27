import os
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import board
from src import uav_hdc


class BoardTests(unittest.TestCase):
    def remote(self, stage, action, actual='student08', backend=''):
        with patch.dict(sys.modules, pwd=SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=actual))), \
             patch.object(os, 'getuid', return_value=42, create=True), \
             patch.dict(os.environ, USER_ID='student08'), \
             patch.object(sys, 'argv', ['-c', stage, action, 'f'*32, backend]), \
             patch.object(uav_hdc, 'owned_target', return_value='board-target') as lookup, \
             patch('py_compile.compile'), patch.object(os, 'execvp') as launch:
            exec(board.REMOTE, {})
            lookup.assert_called_once_with('student08')
            return launch.call_args.args[1]

    def test_backend_selection(self):
        self.assertIn('super', self.remote('stage2', 'deploy', backend='super'))
        with patch.object(uav_hdc, 'shell', return_value='super'), patch('urllib.request.urlopen') as post:
            cmd = self.remote('stage2', 'start')
            self.assertIn('sh start.sh', cmd[-1])
            self.assertIn('/students/student08/stage2', cmd[-1])
            post.assert_not_called()
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            board.main(['stage2', 'start', '--backend', 'super'])

    def test_wrong_backend_prevents_board_launch(self):
        with patch.object(uav_hdc, 'shell', return_value='gcopter'), self.assertRaisesRegex(SystemExit, 'SUPER'):
            self.remote('stage2', 'start')

    def test_backend_rejected_outside_stage2(self):
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            board.main(['stage3', 'health', '--backend', 'super'])

    def test_personal_programs(self):
        for stage, action in [('stage3','control')]:
            cmd = self.remote(stage, action)
            self.assertEqual(cmd[:4], ['hdc', '-t', 'board-target', 'shell'])
            self.assertIn('/students/student08/'+stage, cmd[-1])

    def test_personal_deploy_prints_two_handoff_commands(self):
        import hashlib
        import io
        import json
        user, target = 'student08', '192.0.2.8:8710'
        source = b'personal source'
        digest = hashlib.sha256(source).hexdigest()
        manifest = {'files': {'control.py': {'sha256': digest}}}
        with patch.dict(sys.modules, pwd=SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=user))), \
                patch.object(os, 'getuid', return_value=42, create=True), patch.dict(os.environ, USER_ID=user), \
                patch.object(sys, 'argv', ['-c', 'stage2', 'deploy', '', '', digest]), \
                patch.object(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(source))), \
                patch.object(uav_hdc, 'owned_target', return_value=target), \
                patch.object(uav_hdc, 'shell', return_value=digest), \
                patch('pathlib.Path.read_text', return_value=json.dumps(manifest)), \
                patch('subprocess.run', return_value=SimpleNamespace(returncode=0)), \
                patch('sys.stdout', new_callable=io.StringIO) as out, self.assertRaises(SystemExit) as result:
            exec(board.REMOTE, {})
        self.assertEqual(result.exception.code, 0)
        self.assertIn(f'hdc -t {target} shell', out.getvalue())
        self.assertIn(f'cd /data/local/workspace/students/{user}/stage2 && ./control start', out.getvalue())

    def test_student_commands_exclude_collection(self):
        for stage in ('stage2', 'stage3'):
            with patch('sys.stderr'), self.assertRaises(SystemExit):
                board.main([stage, 'collect', 'f'*32])
            cmd = self.remote(stage, 'deploy', backend='super' if stage == 'stage2' else '')
            self.assertEqual(cmd[-2:], ['--target','board-target'])
            if stage == 'stage2':
                self.assertEqual(cmd[1:5], ['/workspace/classroom/stage2/deploy.py',
                                            '--classroom', '--backend', 'super'])
            else:
                self.assertEqual(cmd[1], 'stage3/deploy.py')
            self.assertEqual('f'*32 in ' '.join(cmd), stage == 'stage3')

    def test_model_and_health(self):
        self.assertIn('/workspace/stage3/start.py model', self.remote('stage3','model')[-1])
        self.assertIn('/health', self.remote('stage3','health')[-1])

    def test_wrong_user(self):
        with self.assertRaises(SystemExit):
            self.remote('stage2', 'start', 'student01')

    def test_stop_personal_stage2(self):
        with patch('pathlib.Path.read_text', return_value='print("stop")'), \
             patch.object(uav_hdc, 'shell', return_value='ok') as shell, \
             patch('builtins.print'), self.assertRaises(SystemExit) as result:
            self.remote('stage2', 'stop')
        self.assertEqual(result.exception.code, 0)
        target, script = shell.call_args.args
        self.assertEqual(target, 'board-target')
        self.assertIn('/students/student08/stage2', script)
        self.assertIn('print("stop")', script)
        with self.assertRaisesRegex(SystemExit, '登录账号'):
            self.remote('stage2', 'stop', 'student01')

    def test_stop_rejects_other_stage_and_selectors(self):
        for args in (['stage3', 'stop'], ['stage2', 'stop', 'a'*32],
                     ['stage2', 'stop', '--backend', 'super']):
            with self.subTest(args=args), patch('sys.stderr'), self.assertRaises(SystemExit):
                board.main(args)
