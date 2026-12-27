"""Offline cleanup checks. Never signal a real process or contact a board."""
import json
import os
import signal
import unittest
from unittest.mock import Mock, patch

import stage1_flight_remote as remote
import stage1_process as proc


class CleanupTests(unittest.TestCase):
    @patch('stage1_process.os.readlink', return_value='/work')
    def test_match_only_own_script(self, readlink):
        from unittest.mock import MagicMock
        p = MagicMock()
        p.stat.return_value.st_uid = os.getuid()
        cmd = (p/'cmdline').read_bytes
        cmd.return_value = b'python3\0-u\0flight.py\0'
        self.assertTrue(proc.matches(p, '/work', 'flight.py'))
        self.assertFalse(proc.matches(p, '/other', 'flight.py'))
        self.assertFalse(proc.matches(p, '/work', './stage1/keyboard.py'))
        p.stat.return_value.st_uid += 1
        self.assertFalse(proc.matches(p, '/work', 'flight.py'))

    @patch('stage1_process.os.kill')
    @patch('stage1_process.matches', return_value=True)
    @patch('stage1_process.Path.glob')
    def test_inspect_stop_and_repeat(self, glob, matches, kill):
        p = Mock()
        p.name = '123'
        glob.side_effect = [[p], [p], [], []]
        self.assertIn('123', proc.handle('/work', 'flight.py', True))
        kill.assert_not_called()
        self.assertEqual(proc.handle('/work', 'flight.py', False), '已退出')
        self.assertEqual(proc.handle('/work', 'flight.py', False), '未运行')
        kill.assert_called_once_with(123, signal.SIGINT)

    @patch('stage1_flight_remote.build_opener')
    @patch('stage1_flight_remote.Path.read_text', return_value=json.dumps(
        dict(url='http://localhost', token='test')))
    def test_disarmed_and_owner_required(self, read, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        for user, state in [('student02', 'Disarmed'), ('student01', 'Armed')]:
            response.read.return_value = json.dumps(dict(
                owner=user, returncode=0, stdout='INFO  [commander] ' + state))
            with self.assertRaises(ValueError):
                remote.require_disarmed('student01')
