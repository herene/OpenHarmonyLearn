import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import check
import key_permissions
import laptop_tools


class LocalToolsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.local = Path(temp.name) / 'local.json'
        config = patch.object(laptop_tools, 'LOCAL', self.local)
        config.start()
        self.addCleanup(config.stop)

    def test_recorded_paths(self):
        exe = Path(sys.executable).absolute()
        hdc = self.local.parent / '工具 目录' / 'hdc.exe'
        hdc.parent.mkdir()
        hdc.touch(mode=0o700)
        self.local.write_text(json.dumps({'python': str(exe), 'hdc': str(hdc)}), encoding='utf-8-sig')
        with patch('shutil.which', return_value='other'), patch.object(check, 'check_clients') as clients:
            check.check_python()
            clients.assert_called_once()
            self.assertEqual(laptop_tools.hdc_command(), str(hdc))
            hdc.unlink()
            with self.assertRaisesRegex(ValueError, 'HDC'):
                laptop_tools.hdc_command()

    def test_missing_config_allows_path_but_broken_config_does_not(self):
        with patch('shutil.which', return_value=sys.executable):
            self.assertEqual(laptop_tools.hdc_command(), sys.executable)
            for content in ['{', '[]', '{"hdc":"relative/hdc"}']:
                self.local.write_text(content)
                with self.assertRaises(ValueError):
                    laptop_tools.hdc_command()

    def test_hdc_requires_version(self):
        with patch.object(check, 'hdc_command', return_value='hdc'), patch.object(subprocess, 'run') as run:
            run.return_value.stdout = b'not available'
            with self.assertRaisesRegex(ValueError, 'HDC'):
                check.check_tool('hdc', '-v')
            run.return_value.stdout = b'Ver: 3.2.0g'
            check.check_tool('hdc', '-v')
            self.assertFalse(self.local.exists())

    def test_save_uses_explicit_tools_and_preserves_other_settings(self):
        self.local.write_text('{"other": 1, "board_serial": "board1"}')
        exe = str(Path(sys.executable).resolve())
        with patch.object(check, 'check_tool') as tool, patch.object(check, 'check_clients'), \
                patch.object(check, 'check_group_key') as permissions:
            self.assertEqual(check.main(['--save', '--hdc', exe]), 0)
            tool.assert_called_with('hdc', '-v', hdc=exe)
            permissions.assert_called_once_with(check.ROOT, repair=True)
            self.assertEqual(check.main([]), 0)
            permissions.assert_called_with(check.ROOT, repair=False)
        self.assertEqual(json.loads(self.local.read_text()), dict(other=1, board_serial='board1', python=sys.executable, hdc=exe))

    def test_failed_check_never_changes_local_settings(self):
        for data in ('{', '{"other": 1}'):
            self.local.write_text(data)
            with patch.object(check, 'check_clients'), patch.object(check, 'check_group_key'), \
                    patch.object(check, 'check_tool', side_effect=ValueError('failed')):
                self.assertNotEqual(check.main(['--save', '--hdc', sys.executable]), 0)
            self.assertEqual(self.local.read_text(), data)

    def test_failed_key_check_preserves_local_settings(self):
        self.local.write_text('{"other": 1}')
        with patch.object(check, 'check_clients'), patch.object(check, 'check_tool'), \
                patch.object(check, 'check_group_key', side_effect=ValueError('unsafe')):
            self.assertNotEqual(check.main(['--save', '--hdc', sys.executable]), 0)
            self.assertEqual(self.local.read_text(), '{"other": 1}')

    def test_client_imports_without_packages(self):
        check.check_clients()


class ClassroomKeyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)/"课程 [A] '01'"
        self.key = self.root/'config/group.key'
        self.key.parent.mkdir(parents=True)
        self.key.write_bytes(b'test fixture')

    def test_missing_empty_and_linked_keys_are_not_repaired(self):
        self.key.unlink()
        with self.assertRaises(FileNotFoundError):
            key_permissions.check_group_key(self.root, repair=True)
        self.key.touch()
        with self.assertRaises(ValueError):
            key_permissions.check_group_key(self.root, repair=True)
        self.key.write_bytes(b'fixture')
        os.link(self.key, self.root/'other')
        with self.assertRaises(ValueError):
            key_permissions.check_group_key(self.root, repair=True)

    @unittest.skipIf(os.name == 'nt', 'POSIX modes')
    def test_permission_repair_is_explicit_and_idempotent(self):
        self.key.chmod(0o644)
        with self.assertRaises(ValueError):
            key_permissions.check_group_key(self.root)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o644)
        key_permissions.check_group_key(self.root, repair=True)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        with patch.object(Path, 'chmod', side_effect=AssertionError):
            key_permissions.check_group_key(self.root, repair=True)
            key_permissions.check_group_key(self.root)
        self.assertEqual(self.key.read_bytes(), b'test fixture')
        self.key.unlink()
        self.key.symlink_to(self.root/'unrelated')
        with self.assertRaises(ValueError):
            key_permissions.check_group_key(self.root, repair=True)

    def test_windows_uses_literal_path_and_requires_verified_success(self):
        with patch.dict(os.environ, SystemRoot='C:\\Windows'), patch.object(subprocess, 'run') as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b'KEY_ACL_OK\r\n'
            for repair in (False, True):
                key_permissions.windows_permissions(self.key, repair)
                options = run.call_args.kwargs
                self.assertNotIn(str(self.key), run.call_args.args[0][-1])
                self.assertEqual(options['env']['OHUAV_KEY_PATH'], str(self.key))
                self.assertEqual(options['env']['OHUAV_FIX_KEY'], '1' if repair else '0')
            for status, output in [(1, b'KEY_ACL_OK'), (0, b'')]:
                run.return_value.returncode = status
                run.return_value.stdout = output
                with self.assertRaises(ValueError):
                    key_permissions.windows_permissions(self.key, True)

    @unittest.skipUnless(os.name == 'nt', 'Windows NTFS')
    def test_windows_repairs_inherited_and_explicit_permissions(self):
        subprocess.run(['icacls.exe', str(self.key), '/inheritance:e', '/grant', '*S-1-1-0:(R)'],
                       check=True, capture_output=True)
        with self.assertRaises(ValueError):
            key_permissions.check_group_key(self.root)
        key_permissions.check_group_key(self.root, repair=True)
        key_permissions.check_group_key(self.root)
        key_permissions.check_group_key(self.root, repair=True)
        self.assertEqual(self.key.read_bytes(), b'test fixture')
