"""个人部署的 SSH 和板端边界，以及 ROS 发现信息的离线回归。"""
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import board
from src import uav_hdc
from stage2 import watch_nodes

SOURCE = b'# sample\r\n'
SHA = hashlib.sha256(SOURCE).hexdigest()


class PersonalTests(unittest.TestCase):
    def test_blank_stops_before_connection(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(board, 'ROOT', Path(temp)), \
                patch.object(board, 'connection') as ssh:
            (Path(temp)/'stage2').mkdir()
            (Path(temp)/'stage2/control.py').write_text("PLANNING_BACKEND='super'")
            for action in ('deploy', 'start'):
                with self.assertRaisesRegex(ValueError, '模板'):
                    board.main(['stage2', action, '--personal'])
            ssh.assert_not_called()

    def test_mock_warning_does_not_block_send_or_start(self):
        from stage2.mock_drone import diagnose
        source = (board.ROOT/'stage2/control.py').read_bytes().replace(b', origin=px4.origin_enu', b'')
        self.assertTrue(any(issues for _, issues in diagnose(source)))
        with patch.object(Path, 'read_bytes', return_value=source), \
                patch.object(board, 'connection', return_value=([], 'test-host')), \
                patch.object(board, 'workspace_command', side_effect=lambda c: c), \
                patch('subprocess.run', return_value=SimpleNamespace(returncode=0)) as ssh, \
                patch.object(board, 'execute', return_value=0) as launch, \
                patch('stage2.mock_drone.diagnose', side_effect=AssertionError('unexpected mock')):
            self.assertEqual(board.main(['stage2', 'deploy', '--personal', '--list']), 0)
            self.assertEqual(ssh.call_args.kwargs['input'], source)
            self.assertEqual(board.main(['stage2', 'start', '--personal']), 0)
            launch.assert_called_once()

    def test_no_mixed_modes(self):
        for args in (['stage2','deploy','--backend','super'], ['stage2','stop'], ['stage3','deploy']):
            with patch('sys.stderr'), self.assertRaises(SystemExit):
                board.main([*args, '--personal'])

    def test_ssh_bytes(self):
        with patch.object(board, 'connection', return_value=([], 'test-host')), \
                patch.object(board, 'workspace_command', side_effect=lambda c: c), \
                patch('pathlib.Path.read_bytes', return_value=SOURCE), \
                patch('stage2.control_program.validate') as check, patch('subprocess.run', return_value=SimpleNamespace(returncode=7)) as ssh:
            self.assertEqual(board.main(['stage2','deploy','--personal','--list']), 7)
            check.assert_called_once_with(SOURCE)
            self.assertEqual(ssh.call_args.kwargs['input'], SOURCE)
            self.assertEqual(shlex.split(ssh.call_args.args[0][-1])[-2:], [SHA, '--list'])

    def remote(self, action='deploy', listing=False, source=SOURCE, manifest=SHA, current=SHA, result=0):
        argv = ['-c', 'stage2', action, '', '', SHA] + (['--list'] if listing else [])
        user = 'student03'
        report = json.dumps({'files': {'control.py': {'sha256': manifest}}})
        pwd = SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=user))
        with patch.dict(sys.modules, pwd=pwd), patch.object(os, 'getuid', return_value=42, create=True), \
                patch.dict(os.environ, USER_ID=user), patch.object(sys, 'argv', argv), \
                patch.object(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(source))), \
                patch.object(uav_hdc, 'owned_target', return_value='paired') as lookup, \
                patch.object(uav_hdc, 'shell', side_effect=['super',current] if action=='start' else [current]) as shell, \
                patch('pathlib.Path.read_text', return_value=report), patch('builtins.print'), \
                patch('subprocess.run', return_value=SimpleNamespace(returncode=result)) as deploy, \
                patch('os.execvp') as launch, patch('urllib.request.urlopen') as match, \
                self.assertRaises(SystemExit) as exit_code:
            exec(board.REMOTE, {})
        match.assert_not_called()
        launch.assert_not_called()
        return exit_code.exception.code, lookup, shell, deploy

    def test_personal_manifest_and_device(self):
        for listing in (False, True):
            code, lookup, shell, deploy = self.remote(listing=listing)
            self.assertEqual(code, 0)
            self.assertEqual(deploy.call_args.kwargs['input'], SOURCE)
            expected = ['--list'] if listing else ['--target','paired']
            self.assertEqual(deploy.call_args.args[0][2:], ['--classroom','--control-stdin',*expected])
            if listing:
                lookup.assert_not_called()
                shell.assert_not_called()
            else:
                lookup.assert_called_once_with('student03')
                self.assertIn('/students/student03/stage2',shell.call_args.args[1])

    def test_personal_start_verifies_without_simulation_proxy(self):
        user = 'student03'
        pwd = SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=user))
        with patch.dict(sys.modules, pwd=pwd), patch.object(os, 'getuid', return_value=42, create=True), \
                patch.dict(os.environ, USER_ID=user), patch.object(sys, 'argv', ['-c','stage2','start','','',SHA]), \
                patch.object(uav_hdc, 'owned_target', return_value='paired'), \
                patch.object(uav_hdc, 'shell', side_effect=['super',SHA]) as shell, \
                patch('builtins.print'), \
                patch('urllib.request.urlopen') as post, \
                patch('os.execvp') as launch:
            exec(board.REMOTE, {})
        self.assertIn('current/control.py', shell.call_args.args[1])
        post.assert_not_called()
        self.assertIn('exec sh start.sh', launch.call_args.args[1][-1])

    def test_bad_input_no_fallback(self):
        code, lookup, _, deploy = self.remote(source=b'partial')
        self.assertIn('传输不完整', code)
        deploy.assert_not_called()
        lookup.assert_not_called()
        self.assertEqual(self.remote(result=2)[0], 2)
        self.assertIn('运行包', self.remote(manifest='different')[0])
        for action in ('deploy','start'):
            self.assertIn('板端', self.remote(action=action,current='different')[0])


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.run_id = 'a'*32
        self.names = [n[0] for n in watch_nodes.NODES.values()]
        # 故意构造与实验无关的接线，验证观察工具按发现结果显示。
        self.topics = {
            '/cloud_registered': (['lidar'], ['mission', 'lidar']),
            '/stage2/run_'+self.run_id+'/command': (['mission'], ['planner']),
            '/stage2/run_'+self.run_id+'/status': (['control'], ['lidar']),
        }

    def get_topic_names_and_types(self):
        return [(name, []) for name in self.topics]

    def get_node_names_and_namespaces(self):
        return [(s.rsplit('/',1)[1],s.rsplit('/',1)[0] or '/') for s in self.names]

    def endpoints(self, name, index):
        result = []
        for role in self.topics.get(name, ([], []))[index]:
            ns, node = watch_nodes.NODES[role][0].rsplit('/',1)
            result.append(SimpleNamespace(node_namespace=ns or '/', node_name=node))
        return result

    def get_publishers_info_by_topic(self,name):
        return self.endpoints(name,0)

    def get_subscriptions_info_by_topic(self,name):
        return self.endpoints(name,1)

    def test_complete_and_missing_fanout(self):
        frame = watch_nodes.diagram(self, 1)
        self.assertIn(self.run_id, frame)
        self.assertIn('已发现连接 4', frame)
        self.topics['/cloud_registered'][1].remove('mission')
        self.assertIn('已发现连接 3', watch_nodes.diagram(self,1))
        self.names = []
        self.assertIn('已发现连接 0', watch_nodes.diagram(self,1))

    def test_different_runs_and_duplicate_nodes(self):
        key = '/stage2/run_'+self.run_id+'/status'
        self.topics[key.replace(self.run_id,'b'*32)] = self.topics.pop(key)
        frame = watch_nodes.diagram(self,1)
        self.assertIn('多个轮次',frame)
        self.assertIn('已发现连接 2',frame)
        self.names.append(self.names[0])
        self.assertIn('同名',watch_nodes.diagram(self,1))
