"""个人接入离线回归，临时目录和 SSH 替身，不接触真实密钥。"""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import stage0


class StudentStage0Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / ".env"
        self.report = dict(user="student01", uid=1001, home="/home/student01",
                           work="/home/student01/work", public_share_readonly=True,
                           cross_home_denied=True, docker_socket_absent=True)
        self.state = dict(schema_version=1, group_id=1, status="services_running",
                          students={"student01": {"ssh_port": 22201}},
                          board_pc_address="192.0.2.20", ros_domain_id=21)
        self.calls = []
        self.enterContext(patch.dict(os.environ, {"HOME": tmp.name, "USERPROFILE": tmp.name}, clear=True))
        self.enterContext(patch.object(stage0, "ROOT", self.root))
        self.enterContext(patch("common.ROOT", self.root))
        self.enterContext(patch("laptop_tools.LOCAL", self.root/"config/local.json"))
        self.enterContext(patch.object(subprocess, "run", side_effect=self.mock_run))
        self.out = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))

    def mock_run(self, command, **kwargs):
        self.calls.append(command)
        self.assertEqual(command[0], "ssh")
        self.assertIn("student01@192.0.2.10", command)
        self.assertIn(str(self.identity.resolve() if hasattr(self, "identity") else self.key), command)
        import shlex
        compile(shlex.split(command[-1])[2], '<preflight>', 'exec')
        self.assertNotIn("hdc", command[-1].lower())
        if 'ACCOUNT_OK' in command[-1]:
            return subprocess.CompletedProcess(command, 0, 'ACCOUNT_OK')
        return subprocess.CompletedProcess(command, 0, json.dumps([self.report, self.state]))

    def test_login_before_usb_only_reads_account_and_work_directory(self):
        self.group_config()
        with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess(
                [], 0, 'student01\n/home/student01/work\n')) as run:
            stage0.main(['--ssh-check'])
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[-2:], ['student01@192.0.2.10', 'cd "$HOME/work" && whoami && pwd -P'])
            self.assertIn('22201', cmd)
            self.assertIn('SSH 已连接', self.out.getvalue())
            self.assertNotIn('mock-private', self.out.getvalue())
            self.assertFalse((self.root/'config/local.json').exists())
            run.return_value.stdout = 'student02\n/home/student02/work\n'
            with self.assertRaisesRegex(ValueError, 'SSH 未通过'):
                stage0.main(['--ssh-check'])

    def test_workspace_check_only_after_pairing(self):
        with patch('verify_access.main', side_effect=[ValueError('unavailable'), 0]) as pair, \
                patch('sync.main', return_value=1) as check:
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                stage0.main(['--pair'])
            check.assert_not_called()
            self.assertEqual(stage0.main(['--pair']), 1)
            pair.assert_called_with([], summary=True)
            check.assert_called_once_with(['--check'])

    def test_legacy_file_cannot_replace_missing_classroom_config(self):
        self.path.write_text("GROUP_ID=1\nUSER_ID=student01\n")
        with self.assertRaisesRegex(ValueError, "student.yaml"):
            stage0.verify()
        self.assertFalse(self.calls)

    def test_failed_checks_preserve_previous_state(self):
        self.group_config()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='board01')))
        cache = self.root/"artifacts/runtime.json"
        cache.parent.mkdir()
        cache.write_text("previous")
        for obj, field, value in [
            (self.report, "user", "student02"), (self.report, "cross_home_denied", False),
            (self.state, "status", "partial"), (self.state, "group_id", 2),
            (self.state["students"]["student01"], "ssh_port", 22202),
        ]:
            with self.subTest(field=field), patch.dict(obj, {field: value}), self.assertRaises(ValueError):
                stage0.verify()
            self.assertEqual(cache.read_text(), "previous")
        self.assertFalse(list(cache.parent.glob("stage0-*.json")))

    def test_ssh_only_requires_selected_service(self):
        self.group_config()
        (self.root/'artifacts').mkdir()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='board01')))
        self.state.update(status="partial", dhcp_status="not_started")
        with self.assertRaises(ValueError):
            stage0.verify()
        self.state["students"]["student01"]["ssh_status"] = "running"
        with patch("sys.stderr", self.out):
            stage0.verify()
        self.assertIn("仅开放 SSH", self.out.getvalue())

    def test_conflict_stops_shell_and_file_transfer(self):
        import common, ssh
        self.group_config()
        (self.root/'artifacts').mkdir()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='second')))
        with patch.object(ssh, 'execute') as execute, patch('sys.argv', ['ssh.py', 'pwd']), \
                patch.object(common.subprocess, 'run', return_value=subprocess.CompletedProcess([], 42, '')):
            with self.assertRaisesRegex(ValueError, 'config/student[.]yaml 中的 id'):
                ssh.main()
            execute.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'config/student[.]yaml 中的 id'):
                common.connection(scp=True)

    def test_missing_serial_never_reuses_remote_identity(self):
        import common
        self.group_config()
        (self.root/'artifacts').mkdir()
        (self.root/'artifacts/board-serial.txt').write_text('stale')
        with self.assertRaisesRegex(ValueError, '板号'):
            common.connection()
        self.assertFalse(self.calls)

    def group_config(self):
        config = self.root/"config"
        config.mkdir()
        self.key = config/"group.key"
        self.key.touch(mode=0o600)
        self.key.write_text("mock-private")
        self.identity = self.key
        (self.root/"groups.json").write_text(json.dumps({
            "1": "192.0.2.10", "2": "192.0.2.20", "5": "",
        }))
        path = config / "student.yaml"
        path.write_text("group: 1\nid: 1\n", encoding="utf-8-sig")
        return path

    def test_old_cache_ignored_and_live_group_checked(self):
        import runtime, ssh
        self.group_config()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='board01')))
        artifacts = self.root/'artifacts'
        artifacts.mkdir()
        cache = artifacts/'runtime.json'
        cache.write_text(json.dumps(dict(self.state, group_id=2)))
        marker = artifacts/'ssh-ready.json'
        marker.write_text('broken')
        with patch.object(ssh, 'execute', return_value=0) as execute, patch('sys.argv', ['ssh.py']):
            self.assertEqual(ssh.main(), 0)
            cache.write_text('broken')
            self.state['ros_domain_id'] = 22
            self.assertEqual(runtime.main(), 0)
            self.assertIn('ROS_DOMAIN_ID=22', self.out.getvalue())
            self.state['group_id'] = 2
            with self.assertRaisesRegex(ValueError, 'GROUP_ID'):
                ssh.main()
            execute.assert_called_once()
        self.assertEqual(cache.read_text(), 'broken')
        self.assertEqual(marker.read_text(), 'broken')

    def test_basic_connection_still_checks_board_during_partial_outage(self):
        import common
        self.group_config()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='board01')))
        self.state['status'] = 'partial'
        with self.assertRaisesRegex(ValueError, '未全部就绪'):
            common.connection(require_ready=True)
        self.assertEqual(common.connection()[1], 'student01@192.0.2.10')
        self.assertIn('board-pairs.json', self.calls[-1][-1])

    def test_group_login_and_fast_reconnect(self):
        import common
        import ssh
        path = self.group_config()
        (self.root/"artifacts").mkdir()
        (self.root/'config/local.json').write_text(json.dumps(dict(board_serial='board01')))
        self.path.write_text("GROUP_ID=2\nSTUDENT_ID=8\nSTUDENT_ROOT=.\n")
        original = path.read_text()
        with patch.object(ssh, "execute", return_value=0) as connect, \
                patch("sys.argv", ["ssh.py"]):
            for _ in range(2):
                self.assertEqual(ssh.main(), 0)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(connect.call_count, 2)
            self.assertIn('cd "$HOME"/work', connect.call_args.args[0][-1])
            options, target = common.connection_options(scp=True)
            self.assertEqual(target, "student01@192.0.2.10")
            self.assertEqual(options[:2], ["-P", "22201"])
            self.assertIn(str(self.identity.resolve()), options)
            self.assertEqual(self.identity.read_text(), "mock-private")
            if os.name != "nt":
                self.assertEqual(self.identity.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("ROS_DOMAIN_ID", common.read_env())
            self.assertFalse((self.root/"artifacts/runtime.json").exists())
            self.assertEqual(path.read_text(), original)
            self.assertNotIn("mock-private", self.out.getvalue())
            self.state["students"]["student01"]["ssh_port"] = 22203
            with self.assertRaisesRegex(ValueError, "REMOTE_PORT"):
                ssh.main()
            self.assertEqual(connect.call_count, 2)
            self.assertFalse((self.root/"artifacts/ssh-ready.json").exists())

    def test_local_group_key_and_sync(self):
        import common
        import sync
        self.enterContext(patch.object(sync, 'ROOT', Path(__file__).resolve().parents[1]))
        path = self.group_config()
        group = self.key
        group.touch(mode=0o600)
        group.write_text("fixture")
        self.assertEqual(common.read_env()["SSH_KEY"], str(group.resolve()))
        with patch.object(sync, 'read_env', return_value=dict(USER_ID='student01')), \
                patch.object(sync, 'connection', return_value=([], 'student01@pc')), \
                patch.object(sync.subprocess, 'call', return_value=0) as run:
            with patch('sys.stderr'), self.assertRaises(SystemExit):
                sync.main(['--dry-run'])
            run.assert_not_called()
            for argv in ([], ['--check']):
                self.assertEqual(sync.main(argv), 0)
                command, = run.call_args.args
                self.assertEqual(command[0], 'ssh')
                self.assertIn('python3 -I '+sync.CHECK+' check --version 1 --lesson-checks', command[-1])
                for digest in sync.lesson_checks(sync.ROOT):
                    self.assertIn(digest, command[-1])
                self.assertIn('USER_ID=student01', command[-1])
                self.assertNotIn('input', run.call_args.kwargs)
            run.return_value = 1
            self.assertEqual(sync.main([]), 1)
        with patch.object(sync, 'read_env', return_value=dict(USER_ID='student09')), \
                patch.object(sync, 'connection') as connect, self.assertRaises(ValueError):
            sync.main([])
        connect.assert_not_called()

    def test_student_config_errors_do_not_fall_back(self):
        path = self.group_config()
        text = path.read_text()
        for bad in (text+"port: 22\n", text+"extra: 1\n", text.replace("id: 1", "id: 9"),
                    text.replace("id: 1", "id: 0"), text.replace("id: 1", "id: root"),
                    "group: 1\n"):
            path.write_text(bad)
            with self.assertRaises(ValueError):
                stage0.verify()
        path.write_text(text)
        self.key.unlink()
        with self.assertRaisesRegex(ValueError, "group.key"):
            stage0.verify()
        self.assertFalse(self.calls)

    def test_private_files_not_uploaded(self):
        import upload
        path = self.group_config()
        local = path.parent / "local.json"
        local.write_text("{}")
        with patch.object(upload, "ROOT", self.root), patch.object(upload, "execute") as execute:
            for source in (self.key, path, local, path.parent, self.root):
                with patch("sys.argv", ["upload.py", str(source), "files"]), self.assertRaises(ValueError):
                    upload.main()
            execute.assert_not_called()

    def test_missing_student_config_and_conflicting_identity(self):
        path = self.group_config()
        for key, value in [("REMOTE_USER", "student02"), ("REMOTE_ID", "student02"),
                           ("REMOTE_WORKSPACE_ROOT", "other")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}), self.assertRaisesRegex(ValueError, key):
                stage0.verify()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "student.yaml"):
            stage0.verify()
        self.assertFalse(self.calls)

    def test_classroom_connection_matrix(self):
        import common
        self.group_config()
        checkout = self.root / "学员 checkout"
        checkout.mkdir()
        (self.root / "config").rename(checkout / "config")
        (checkout / "groups.json").write_text(json.dumps({
            str(g): f"192.0.2.{g}" for g in range(1, 9)
        }))
        key = str(checkout.resolve() / "config/group.key")
        with patch.object(common, "ROOT", checkout):
            for group in range(1, 9):
                for seat in range(1, 9):
                    with self.subTest(group=group, seat=seat):
                        (checkout / "config/student.yaml").write_text(
                            f"group: {group}\nid: {seat}\n", encoding="utf-8-sig")
                        env = common.read_env()
                        self.assertEqual(common.remote_path("sample.bin"), "work/sample.bin")
                        for scp, flag in ((False, "-p"), (True, "-P")):
                            options, target = common.connection_options(scp=scp, env=env)
                            self.assertEqual(target, f"student{seat:02d}@192.0.2.{group}")
                            self.assertEqual(options, [flag, str(22200 + seat), "-i", key,
                                                       "-o", "IdentitiesOnly=yes"])
        self.assertFalse(self.calls)

    def test_root_table_updates_ssh_and_scp(self):
        import common
        path = self.group_config()
        path.write_text("group: 1\nid: 08\n")
        groups = self.root/"groups.json"
        groups.write_text(json.dumps({"1": "192.0.2.111"}))
        env = common.read_env()
        for scp in (True, False):
            opts, target = common.connection_options(scp=scp, env=env)
            self.assertEqual(target, "student08@192.0.2.111")
            self.assertEqual(opts[1], "22208")
            self.assertIn(str(self.key.resolve()), opts)
        stamp = groups.stat().st_mtime_ns
        groups.write_text(json.dumps({"1": "not-an-ip"}))
        os.utime(groups, ns=(stamp, stamp))
        with self.assertRaisesRegex(ValueError, "groups.json"):
            common.read_env()

    def test_number_mapping_and_group_addresses(self):
        import common
        path = self.group_config()
        for number in range(1, 9):
            path.write_text(f"group: 2\nid: {number}\n")
            env = common.read_env()
            user = f"student{int(number):02d}"
            self.assertEqual(env["USER_ID"], user)
            self.assertEqual(env["REMOTE_PORT"], str(22200 + int(number)))
            self.assertEqual(common.connection_options(env=env)[1], user + "@192.0.2.20")
            self.assertEqual(common.remote_path("file"), "work/file")
        for group in (5, 8):
            path.write_text(f"group: {group}\nid: 1\n")
            with self.assertRaisesRegex(ValueError, "groups.json"):
                stage0.verify()
        self.assertFalse(self.calls)

    def test_blank_settings_stop_before_checks_or_connection(self):
        path = self.group_config()
        self.path.write_text("GROUP_ID=1\nSTUDENT_ID=1\nSTUDENT_ROOT=.\n")
        self.key.unlink()
        for text, missing in (("group:\nid:\n", "group 和 id"), ("", "group 和 id"),
                              ("group: 1\nid: # seat", "id"), ("group:\nid: 3", "group")):
            path.write_text(text)
            with self.assertRaisesRegex(ValueError, "student.yaml 填写 " + missing):
                stage0.verify()
        self.assertFalse(self.calls)

    def test_checkout_path_and_derived_identity(self):
        import common
        path = self.group_config()
        path.write_text("group: 1  # group\nid: 2\n")
        env = common.read_env()
        self.assertEqual(set(env), {"GROUP_ID", "USER_ID", "REMOTE_HOST", "REMOTE_PORT", "SSH_KEY"})
        self.assertEqual(env["SSH_KEY"], str(self.key.resolve()))
        self.assertEqual(env["USER_ID"], "student02")
        self.assertFalse(self.path.exists())

    def test_manual_identity_overrides_are_rejected(self):
        import common
        path = self.group_config()
        for extra in ("REMOTE_PORT: 20222", "id: 2", "group: 2", "STUDENT_ROOT: .."):
            path.write_text(f"group: 1\nid: 1\n{extra}\n")
            with self.assertRaisesRegex(ValueError, "student.yaml"):
                common.read_env()
