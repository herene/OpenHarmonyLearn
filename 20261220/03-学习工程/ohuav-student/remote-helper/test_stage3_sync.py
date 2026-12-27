"""用临时目录检查 Stage 3 作业同步，不登录、不执行学员代码。"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import stage3_sync as sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/'stage3/control.py'
        self.path.parent.mkdir()
        self.template = """def do_fixed_prompt(): return None
def do_custom_prompt():
    text = ""
    return text
def stable_fly(tools):
    raise NotImplementedError('实现 stable_fly')
def main():
    prompt_text = do_fixed_prompt()
    flight_policy = stable_fly
"""
        self.path.write_text(self.template)
        self.enterContext(patch.object(sync, 'ROOT', self.root))
        self.enterContext(patch.object(sys, 'argv', ['stage3_sync.py']))
        self.enterContext(patch.object(sync, 'workspace_command', side_effect=lambda command: command))
        self.enterContext(patch.object(sync, 'connection', return_value=([], 'student01@host')))
        self.ssh = self.enterContext(patch.object(sync.subprocess, 'run'))
        self.ssh.return_value.returncode = 0

    def test_reject_blank_before_connecting(self):
        for body in (self.template, self.template.replace("raise NotImplementedError('实现 stable_fly')", 'pass'), 'def broken('):
            self.path.write_text(body)
            with self.assertRaises(ValueError):
                sync.main()
        self.ssh.assert_not_called()

    def test_only_source_snapshot_sent(self):
        # An unreachable list of calls tests only the static interface check.
        placeholder = "raise NotImplementedError('实现 stable_fly')"
        fake = "raise AssertionError('never execute')\n    " + '; '.join(
            'tools.' + method + '()' for method in ('observe','execute','action_to_goal','result','infer_async'))
        source = self.template.replace(placeholder, fake)
        self.path.write_text(source)
        with patch.object(sys, 'argv', ['stage3_sync.py','--check']):
            self.assertEqual(sync.main(), 0)
        self.ssh.assert_not_called()
        self.assertEqual(sync.main(), 0)
        self.assertEqual(self.ssh.call_args.kwargs['input'], source.encode())
        self.assertIn('student01@host', self.ssh.call_args.args[0])

    def test_custom_prompt_checked_before_upload(self):
        source = self.template.replace("raise NotImplementedError('实现 stable_fly')",
            ', '.join('tools.' + method + '()' for method in ('observe','execute','action_to_goal','result','infer_async')))
        source = source.replace('prompt_text = do_fixed_prompt()', 'prompt_text = do_custom_prompt()')
        self.path.write_text(source)
        with self.assertRaisesRegex(ValueError, '非空'):
            sync.main()
        self.ssh.assert_not_called()
        self.path.write_text(source.replace('text = ""', 'text = "Find the fountain."'))
        self.assertEqual(sync.checked_source(self.path)[2], 'Find the fountain.')
