"""临时工作区中运行同步接收端，替换 SSH 传输，不连接设备或加载学员代码。"""
import io
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import common
import stage1_sync as sync
from check_exercises import FILES


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(common, 'checked_connection',
                                       side_effect=lambda env, **kw: (*common.connection_options(env=env), {}, {})))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = self.root/"stage1"
        self.local.mkdir()
        self.user = "student01"
        self.enterContext(patch.object(sync, "ROOT", self.root))
        self.enterContext(patch.object(common, "read_env", side_effect=self.config))
        self.enterContext(patch.object(sys, "argv", ["stage1_sync.py"]))
        self.output = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))
        self.run = subprocess.run
        self.ssh = self.enterContext(patch.object(subprocess, "run", side_effect=self.transfer))
        for name in FILES:
            source = (Path(__file__).resolve().parents[1]/"stage1"/name).read_bytes()
            if name == "flight.py":
                source += b"\nraise RuntimeError('must not execute')\n"
            (self.local/name).write_bytes(source)
        (self.local/"terminal.py").write_text("private")
        for user in ("student01", "student02"):
            folder = self.root/user/"work/stage1"
            folder.mkdir(parents=True)
            for name in ("terminal.py", "deploy.py", "check_exercises.py", "open_keyboard.py"):
                (folder/name).write_text("# preinstalled")

    def test_unfinished_exercises_stop_before_ssh(self):
        (self.local/"controller.ets").write_text("export function mapSticks() { throw new Error('TODO') }")
        (self.local/"flight.py").write_text("def parse_teleop_packet(raw): raise NotImplementedError()")
        for args in ([], ["--check"]):
            with patch.object(sys, "argv", ["stage1_sync.py", *args]):
                with self.assertRaises(ValueError) as raised:
                    sync.main()
                for fn in ("mapSticks", "buttonCommand", "encodeInputPacket", "shapeAxis",
                           "parse_teleop_packet", "axes_to_px4_control", "create_control_publisher", "publish_control_msg"):
                    self.assertIn(fn, str(raised.exception))
        self.ssh.assert_not_called()

    def test_deleted_functions_and_placeholders_do_not_pass(self):
        (self.local/"controller.ets").write_text("export function mapSticks() {}")
        with self.assertRaisesRegex(ValueError, "mapSticks"):
            sync.main()
        self.ssh.assert_not_called()

    def config(self):
        return dict(USER_ID=self.user, REMOTE_HOST="192.0.2.10",
                    REMOTE_PORT=str(22200+int(self.user[-2:])))

    def transfer(self, argv, input):
        self.assertEqual(argv[:-1], ["ssh", "-p", self.config()["REMOTE_PORT"],
                                    self.user+"@192.0.2.10"])
        self.assertNotIn(b"private", input)
        self.assertIn('cd "$HOME"/work', argv[-1])
        command = shlex.split(argv[-1].split("exec /bin/sh -c ")[1])[0]
        args = shlex.split(command)
        self.assertEqual(args[:3], ["python3", "-I", "-c"])
        self.assertEqual(args[-1], self.user)
        # 模拟容器账号数据库；使用真实 Python 接收、检查和替换临时目录里的文件。
        home = self.root/self.user
        script = ("import pwd, types\npwd.getpwuid=lambda uid: types.SimpleNamespace(pw_name="
                  + repr(self.user) + ")\n" + args[3])
        return self.run([sys.executable, "-I", "-c", script, self.user], input=input,
                        cwd=home/"work", env={**os.environ, "HOME": str(home)}, capture_output=True)

    def test_two_students_only_receive_their_own_exercises(self):
        for user in ("student01", "student02"):
            self.user = user
            (self.local/"Index.ets").write_text(f"// {user}\n")
            self.assertEqual(sync.main(), 0)
        for user in ("student01", "student02"):
            folder = self.root/user/"work/stage1"
            self.assertEqual((folder/"terminal.py").read_text(), "# preinstalled")
            self.assertEqual(set(p.name for p in folder.iterdir()),
                             set(FILES) | {"Index.ets", "terminal.py", "deploy.py", "check_exercises.py", "open_keyboard.py"})
            self.assertEqual((folder/"Index.ets").read_text(), f"// {user}\n")
            self.assertEqual((folder/"controller.ets").read_bytes(), (self.local/"controller.ets").read_bytes())
            self.assertEqual((folder/"flight.py").read_bytes(), (self.local/"flight.py").read_bytes())

    def test_check_is_offline_and_never_executes_source(self):
        with patch.object(sys, "argv", ["stage1_sync.py", "--check"]):
            self.assertEqual(sync.main(), 0)
        self.assertIn("作业静态检查通过", self.output.getvalue())
        self.ssh.assert_not_called()

    def test_missing_workspace_setup_keeps_existing_files(self):
        folder = self.root/self.user/"work/stage1"
        (folder/"controller.ets").write_text("original")
        (folder/"check_exercises.py").unlink()
        with self.assertRaisesRegex(ValueError, "暂勿部署"):
            sync.main()
        self.assertEqual((folder/"controller.ets").read_text(), "original")
        self.assertFalse((folder/"flight.py").exists())

    def test_invalid_index_stops_before_network(self):
        (self.local/"Index.ets").mkdir()
        with self.assertRaisesRegex(ValueError, "Index.ets"):
            sync.main()
        self.ssh.assert_not_called()

    def test_bad_second_file_stops_before_network(self):
        (self.local/"flight.py").write_text("if (\n")
        with self.assertRaisesRegex(ValueError, "flight.py 第 1 行"):
            sync.main()
        self.ssh.assert_not_called()

    def test_remote_symlink_keeps_both_files(self):
        folder = self.root/self.user/"work/stage1"
        (folder/"controller.ets").write_text("original")
        (folder/"flight.py").symlink_to(self.local/"terminal.py")
        with self.assertRaisesRegex(ValueError, "暂勿部署"):
            sync.main()
        self.assertEqual((folder/"controller.ets").read_text(), "original")
        self.assertEqual((self.local/"terminal.py").read_text(), "private")
