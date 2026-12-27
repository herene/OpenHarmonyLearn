"""笔记本 Agent 客户端使用本地夹具和模拟 SSH。"""
import hashlib
import json
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent


class AgentDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.session = self.root/'artifacts/session.json'
        self.enterContext(patch.object(agent, 'ROOT', self.root))
        self.enterContext(patch.object(agent, 'read_env', return_value={'GROUP_ID':'1'}))
        self.enterContext(patch.object(agent, 'student_id', return_value='student08'))
        self.remote = self.enterContext(patch.object(agent, 'ssh', return_value=0))
        for name in (*agent.EXERCISES, *agent.LESSON):
            (self.root/name).parent.mkdir(parents=True, exist_ok=True)
            (self.root/name).write_bytes('# 作业\r\n'.encode())

    def call(self, *args):
        return agent.main(['--session', str(self.session), *args])

    def test_init_checks_local_files_and_never_restores_from_git(self):
        self.assertEqual(self.call('init'), 0)
        policy = self.root/agent.EXERCISES[0]
        self.assertEqual(policy.read_bytes(), '# 作业\r\n'.encode())
        policy.unlink()
        with self.assertRaisesRegex(ValueError, 'main 分支'):
            self.call('init')
        self.remote.assert_not_called()

    def test_deploy_submits_only_personal_work_and_tracks_versions(self):
        (self.root/'stage4/question.py').write_text('private')
        (self.root/'stage4/student/extra.py').write_text('private')
        self.assertEqual(self.call('deploy'), 0)
        command, body = self.remote.call_args.args
        args = shlex.split(command)
        self.assertEqual(args[:5], ['python3', '-I', 'stage4/deploy.py', 'student08', '1'])
        self.assertNotIn('private', body.decode())
        data = json.loads(body)
        self.assertEqual(set(data['files']), {'stage4/student/policy.py', 'stage4/student/orchestrator.py'})
        for name, source in data['files'].items():
            self.assertEqual(source.encode(), (self.root/name).read_bytes())
            self.assertEqual(data['hashes'][name], hashlib.sha256(source.encode()).hexdigest())
        for name in agent.LESSON:
            self.assertEqual(data['lesson'][name], hashlib.sha256('# 作业\n'.encode()).hexdigest())
        self.assertEqual(self.call('run', '--dino-min-score', '0.55'), 0)
        launch = shlex.split(self.remote.call_args.args[0])
        self.assertEqual(launch[:3], ['python3', 'artifacts/stage4-pc/releases/'+args[-1]+'/stage4/pc.py', 'run'])
        self.assertEqual(launch[launch.index('--dino-min-score')+1], '0.55')
        self.assertIn('/home/student08/work', launch)
        self.assertEqual(self.session.read_bytes(), self.session.with_name(args[-1]+'.json').read_bytes())

    def test_retired_commands_rejected_before_ssh(self):
        for action in ('land', 'replay'):
            with self.subTest(action=action), self.assertRaises(SystemExit) as error:
                self.call(action)
            self.assertEqual(error.exception.code, 2)
        self.remote.assert_not_called()

    def test_invalid_score_rejected_before_ssh(self):
        for args in (('small', 'nan'), ('small', '0.34'), ('small', '1.1'), ('dual', '0.7')):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.call('run', '--loop', args[0], '--dino-min-score', args[1])
        self.remote.assert_not_called()

    def test_failure_preserves_previous_session(self):
        self.call('deploy')
        original = self.session.read_bytes()
        self.remote.return_value = 9
        self.assertEqual(self.call('deploy'), 9)
        self.assertEqual(self.session.read_bytes(), original)

    def test_source_change_blocks_execution_before_ssh(self):
        self.call('deploy')
        self.remote.reset_mock()
        for name in (*agent.EXERCISES, *agent.LESSON):
            path = self.root/name
            old = path.read_bytes()
            path.write_text('changed')
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,'本地源码已变化'):
                self.call('run')
            path.write_bytes(old)
        self.remote.assert_not_called()

    def test_wrong_account_or_server_root_blocked(self):
        with self.assertRaises(ValueError):
            self.call('deploy', '--server-root', '/home/student01/work')
        for user in ('01', 'root'):
            with patch.object(agent, 'student_id', return_value=user), self.assertRaises(ValueError):
                self.call('deploy')
        self.remote.assert_not_called()


if __name__ == '__main__':
    unittest.main()
