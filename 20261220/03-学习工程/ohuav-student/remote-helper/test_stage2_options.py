import unittest
from unittest.mock import patch
from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location('stage2_cli', Path(__file__).with_name('stage2.py'))
stage2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage2)


class Stage2Options(unittest.TestCase):
    def test_choose_waypoints_at_task_start(self):
        with patch.object(stage2, 'read_env', return_value={'USER_ID':'student08'}), \
                patch.object(stage2, 'connection', return_value=([], 'pc')), \
                patch.object(stage2.subprocess, 'call', return_value=0) as run:
            self.assertEqual(stage2.main(['task-start', '--waypoints', 'rviz']), 0)
            cmd = run.call_args.args[0][-1]
            self.assertIn('USER_ID=student08', cmd)
            self.assertIn('UAV_EXPECT_USER=student08', cmd)
            self.assertNotIn('UAV_STAGE2_BACKEND=', cmd)
            self.assertIn('UAV_STAGE2_WAYPOINTS=rviz', cmd)

    def test_lifecycle_commands_do_not_choose_algorithm_or_goals(self):
        for action in ('up', 'reset', 'down'):
            for option, value in (('--waypoints', 'rviz'), ('--backend', 'gcopter')):
                with self.subTest(action=action, option=option), patch('sys.stderr'), self.assertRaises(SystemExit):
                    stage2.main([action, option, value])
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            stage2.main(['task-start', '--next-backend', 'super'])

    def test_completion_prompt_precedes_guarded_reset(self):
        import io
        import json
        import os
        import sys
        from types import SimpleNamespace
        from unittest.mock import mock_open
        user = 'student08'
        auth = dict(user=user, token='test', url='http://localhost/v1/stage1')
        account = SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=user))
        for current in ('gcopter', 'super'):
            calls = []
            output = io.StringIO()
            def respond(request, timeout):
                data = json.loads(request.data)
                calls.append(data)
                result = dict(returncode=0)
                if data['action'] == 'task-start':
                    result['preset_complete'] = dict(run='a'*32, backend=current)
                else:
                    self.assertIn('已到达管理员预设终点', output.getvalue())
                    self.assertIn('a'*32, output.getvalue())
                return io.BytesIO(json.dumps(result).encode())
            with patch.dict(sys.modules, pwd=account), patch('builtins.open', mock_open(read_data=json.dumps(auth))), \
                    patch.dict(os.environ, UAV_EXPECT_USER=user, UAV_STAGE2_ACTION='task-start',
                               UAV_STAGE2_WAYPOINTS='preset'), patch('sys.stdout', output), \
                    patch('urllib.request.urlopen', side_effect=respond):
                exec(stage2.REMOTE, {})
            self.assertEqual(calls[0]['waypoints'], 'preset')
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[-1], dict(user=user, action='reset', completed_run='a'*32))
