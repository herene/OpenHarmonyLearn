import json
import subprocess
import unittest
from unittest.mock import patch

import stage1_tune as tune


class TuneTests(unittest.TestCase):
    def test_ssh_payload(self):
        with patch.object(tune, 'read_env', return_value={'GROUP_ID': '2', 'USER_ID': 'student03'}), \
                patch.object(tune, 'connection', return_value=([], 'student01@group2')), \
                patch('sys.argv', ['stage1_tune.py', 'set', 'MPC_ACC_HOR', '2']), \
                patch.object(tune.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, b'{"ok":true,"result":{"verified":2}}')
            self.assertEqual(tune.main(), 0)
            self.assertEqual(json.loads(run.call_args.kwargs['input']),
                             dict(group='2', args=['set', 'MPC_ACC_HOR', '2']))
            run.return_value = subprocess.CompletedProcess([], 1)
            with self.assertRaisesRegex(ValueError, 'show'):
                tune.main()

    def test_workbench_uses_login_and_posts_once(self):
        import io
        import sys
        from types import SimpleNamespace
        if sys.platform == 'win32':
            self.skipTest('模拟远端 Linux 个人工作台')
        stream = io.BytesIO(b'{"group":"2","args":["show"]}')
        with patch('http.client.HTTPConnection') as connect, \
                patch('pwd.getpwuid', return_value=SimpleNamespace(pw_name='student03')), \
                patch('sys.stdin', SimpleNamespace(buffer=stream)), patch('sys.stdout', new_callable=io.StringIO) as out:
            conn = connect.return_value
            conn.getresponse.return_value = SimpleNamespace(status=200, read=lambda: b'{"ok":true,"result":{}}')
            exec(tune.PROXY, {})
            conn.request.assert_called_once()
            method, path, data, _ = conn.request.call_args.args
            self.assertEqual((method, path), ('POST', '/api/v1/tune'))
            self.assertEqual(json.loads(data), dict(user='student03', group='2', args=['show']))
            self.assertTrue(json.loads(out.getvalue())['ok'])
            conn.close.assert_called_once()
