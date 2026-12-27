"""Test the container launcher without a device or a live SSH session."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stage1_flight_remote as flight


class FlightTests(unittest.TestCase):
    def setUp(self):
        def mock(name, **kwargs):
            item = patch(name, **kwargs)
            self.addCleanup(item.stop)
            return item.start()

        self.target = '192.0.2.1:8710'
        self.user = 'student08'
        mock('stage1_flight_remote.pwd.getpwuid').return_value.pw_name = self.user
        self.enter_env = patch.dict(os.environ, USER_ID=self.user)
        self.enter_env.start()
        self.addCleanup(self.enter_env.stop)
        self.owner = mock('stage1_flight_remote.require_owner')
        self.resolve = mock('src.uav_hdc.owned_target', return_value=self.target)
        self.shell = mock('src.uav_hdc.shell')
        self.execute = mock('os.execvp')
        mock('builtins.print')

    def test_check_only(self):
        self.assertEqual(flight.launch(True), 0)
        self.shell.assert_called_once()
        self.assertIn('from px4_msgs.msg import', self.shell.call_args.args[1])
        self.execute.assert_not_called()

    def test_missing_messages_blocks_launch(self):
        self.shell.side_effect = RuntimeError("No module named 'px4_msgs'")
        with self.assertRaisesRegex(ValueError, '公共消息安装'):
            flight.launch(False)
        self.execute.assert_not_called()

    def test_not_owner(self):
        self.owner.side_effect = ValueError('owner')
        with self.assertRaises(ValueError):
            flight.launch(False)
        self.resolve.assert_not_called()

    def test_changed_serial(self):
        self.resolve.side_effect = ValueError('板卡序列号不符')
        with self.assertRaises(ValueError):
            flight.launch(False)
        self.shell.assert_not_called()

    def test_launch_only_flight(self):
        with patch('os.open', return_value=42), patch('fcntl.flock'), patch('os.set_inheritable'):
            flight.launch(False)
        args = self.execute.call_args.args[1]
        self.assertEqual(args[:4], ['hdc', '-t', self.target, 'shell'])
        self.assertIn('/students/student08/stage1', args[4])
        self.assertTrue(args[4].endswith('exec python3 -u flight.py'))
        self.assertNotIn('keyboard', args[4])
