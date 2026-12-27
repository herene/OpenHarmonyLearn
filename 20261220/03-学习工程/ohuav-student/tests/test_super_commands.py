"""Laptop commands never need the Docker or HDC clients on the laptop."""
import sys
import unittest
from unittest.mock import patch

from stage2 import build, sync, run


class SuperCommands(unittest.TestCase):
    def test_build_only_sends_fixed_request_and_digest(self):
        with patch.object(sys, 'argv', ['build.py']), \
                patch.object(build, 'connection', return_value=([], 'course')), \
                patch.object(build, 'workspace_command', side_effect=lambda cmd: cmd), \
                patch.object(build, 'execute', return_value=7) as execute:
            self.assertEqual(build.main(), 7)
        command, = execute.call_args.args
        self.assertEqual(command[:2], ['ssh', 'course'])
        self.assertRegex(command[2], r'--voxelsky [a-f0-9]{64}$')
        self.assertNotIn('manage.py', command[2])

    def test_preview_offline(self):
        with patch.object(sys, 'argv', ['build.py', '--preview']), patch.object(build, 'connection') as connect:
            self.assertEqual(build.main(), 0)
            connect.assert_not_called()

    def test_fixed_personal_mode_and_exit_code(self):
        for module, flags, action in ((sync, [], 'deploy'), (sync, ['--list'], 'deploy'), (run, [], 'start')):
            with patch.object(sys, 'argv', ['command', *flags]), patch.object(module.board, 'main', return_value=9) as main:
                self.assertEqual(module.main(), 9)
                main.assert_called_once_with(['stage2', action, '--personal', *flags])
