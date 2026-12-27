import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location('verify_access', HERE/'verify_access.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class AccessVerificationTests(unittest.TestCase):
    def report(self):
        return dict(user='student01', uid=1001, home='/home/student01', work='/home/student01/work',
                    public_share_readonly=True, cross_home_denied=True, docker_socket_absent=True,
                    tools={'python3':'/usr/bin/python3','git':'/usr/bin/git','hdc':'/usr/local/bin/hdc'},
                    python_version='Python 3.10.12', git_version='git version 2.34.1',
                    ros_domain_id=21, rclpy=True, hdc_version='Ver: 3.2.0g',
                    hdc_target='board', hdc_shell=True, board_workspace=True,
                    board_python='Python 3.12.12')

    def test_report_requires_exact_identity_and_all_boundaries(self):
        self.assertEqual(verify.validate_report(self.report(), 'student01', '21')['hdc_target'], 'board')
        for key, value in [('user','student02'), ('uid',0), ('home','/home/other'),
                           ('public_share_readonly',False), ('cross_home_denied',False),
                           ('docker_socket_absent',False), ('rclpy',False),
                           ('hdc_shell',False), ('board_workspace',False), ('hdc_target',''),
                           ('ros_domain_id',22)]:
            report = {**self.report(), key:value}
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify.validate_report(report, 'student01', '21')

    def test_enable_tcp_records_only_selected_usb_device(self):
        from unittest.mock import patch
        import enable_tcp
        with tempfile.TemporaryDirectory() as directory, patch.object(enable_tcp, 'hdc_command', return_value='hdc'), \
                patch('laptop_tools.LOCAL', Path(directory)/'local.json'), patch.object(enable_tcp.subprocess, 'run') as run:
            run.return_value.stdout = 'other USB Connected\nmyboard USB Connected'
            run.return_value.stderr = ''
            local = Path(directory)/'local.json'
            local.write_text(json.dumps(dict(python='python3', hdc='hdc', other=1)))
            enable_tcp.main(['myboard'])
            self.assertEqual(json.loads(local.read_text()), dict(python='python3', hdc='hdc', other=1, board_serial='myboard'))
            self.assertEqual(enable_tcp.board_serial(), 'myboard')
            self.assertEqual(run.call_args.args[0], ['hdc','-t','myboard','tmode','port','8710'])
            with self.assertRaises(ValueError):
                enable_tcp.main(['missing'])
            run.return_value.stderr = '[Fail] not ready'
            with self.assertRaises(ValueError):
                enable_tcp.main(['other'])
            self.assertEqual(enable_tcp.board_serial(), 'myboard')

    def test_verify_rejects_manual_or_missing_board_before_ssh(self):
        with patch.object(verify, 'read_env', return_value=dict(USER_ID='student01')), \
                patch.object(verify, 'board_serial', return_value=None), \
                patch.object(verify, 'checked_connection') as connect:
            with patch('sys.stderr'), self.assertRaises(SystemExit) as error:
                verify.main(['--serial', 'other'])
            self.assertEqual(error.exception.code, 2)
            with self.assertRaisesRegex(ValueError, '缺少本人板号'):
                verify.main([])
            connect.assert_not_called()

    def test_verify_uses_local_board_and_keeps_evidence_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            local = root/'local.json'
            local.write_text(json.dumps(dict(board_serial='myboard', other=1)))
            env = dict(USER_ID='student01')
            report = dict(self.report(), board_serial='myboard')
            evidence = root/'artifacts/report.json'
            with patch('laptop_tools.LOCAL', local), patch.object(verify, 'read_env', return_value=env), \
                    patch.object(verify, 'checked_connection', return_value=([], 'host', {}, {'ros_domain_id': 21})) as connect, \
                    patch.object(subprocess, 'run', return_value=Mock(stdout=json.dumps(report))):
                verify.main(['--output', str(evidence)])
                connect.assert_called_once_with(env=env, serial='myboard')
                self.assertEqual(json.loads(evidence.read_text())['report']['board_serial'], 'myboard')
                self.assertEqual(json.loads(local.read_text()), dict(board_serial='myboard', other=1))

    def test_enable_tcp_auto_selects_the_only_usb_device(self):
        import enable_tcp
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory, patch.object(enable_tcp, 'hdc_command', return_value='hdc'), \
                patch('laptop_tools.LOCAL', Path(directory)/'local.json'), patch.object(enable_tcp.subprocess, 'run') as run:
            run.side_effect = [
                subprocess.CompletedProcess([], 0, 'only USB Connected\n', ''),
                subprocess.CompletedProcess([], 0, '', ''),
            ]
            enable_tcp.main([])
            self.assertEqual(enable_tcp.board_serial(), 'only')
            self.assertEqual(run.call_args_list[-1].args[0], ['hdc', '-t', 'only', 'tmode', 'port', '8710'])

    @unittest.skipIf(sys.platform == "win32", "Linux account")
    def test_account_gate_only_reads_workstation_pairing(self):
        import common, os, pwd
        code = common.ACCOUNT_GATE.replace('/run/uav/board-pairs.json', 'board-pairs.json')
        with tempfile.TemporaryDirectory() as folder:
            registry = Path(folder)/'board-pairs.json'
            def gate(serial):
                return subprocess.run([sys.executable, '-c', code, serial, pwd.getpwuid(os.getuid()).pw_name],
                                      cwd=folder).returncode
            self.assertEqual(gate('first'), 0)
            self.assertEqual(list(Path(folder).iterdir()), [])
            registry.write_text(json.dumps({pwd.getpwuid(os.getuid()).pw_name: dict(serial='first')}))
            self.assertEqual(gate('other'), 42)
            self.assertEqual(gate('first'), 0)
        compile(verify.REMOTE, 'remote', 'exec')
        self.assertIn('/stage0/pair', verify.REMOTE)

    def test_evidence_output_is_private_and_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'evidence/access.json'
            verify.write_exclusive(output, {'ok':True})
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(output.read_text()), {'ok':True})
            with self.assertRaises(FileExistsError):
                verify.write_exclusive(output, {'ok':False})


if __name__ == '__main__':
    unittest.main()
