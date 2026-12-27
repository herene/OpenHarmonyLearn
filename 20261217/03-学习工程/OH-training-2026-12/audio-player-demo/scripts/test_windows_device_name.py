"""Host compatibility tests; PowerShell integration runs when available."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import configure_device_name as configure


class WindowsCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='device-name-windows-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_explicit_windows_path_with_spaces(self):
        executable = r'C:\Program Files\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'
        self.assertEqual(configure.find_hdc(executable), executable)

    def test_windows_path_lookup(self):
        with mock.patch.object(configure.sys, 'platform', 'win32'), \
                mock.patch.object(configure.shutil, 'which', return_value=r'C:\tools\hdc.exe') as which:
            self.assertEqual(configure.find_hdc(), r'C:\tools\hdc.exe')
            which.assert_called_once_with('hdc.exe')

    def test_windows_local_sdk_selects_highest_installed_api(self):
        local = self.root / 'AppData/Local'
        for api in ('9', '23'):
            executable = local / 'OpenHarmony/Sdk' / api / 'toolchains/hdc.exe'
            executable.parent.mkdir(parents=True)
            executable.touch()
        with mock.patch.object(configure.sys, 'platform', 'win32'), \
                mock.patch.object(configure.shutil, 'which', return_value=None), \
                mock.patch.dict(os.environ, {'LOCALAPPDATA': str(local)}, clear=True), \
                mock.patch.object(configure.Path, 'home', return_value=self.root):
            self.assertEqual(configure.find_hdc(), str(executable))

    def test_windows_bundled_deveco_sdk(self):
        programs = self.root / 'Program Files'
        executable = programs / 'Huawei/DevEco Studio/sdk/default/openharmony/toolchains/hdc.exe'
        executable.parent.mkdir(parents=True)
        executable.touch()
        with mock.patch.object(configure.sys, 'platform', 'win32'), \
                mock.patch.object(configure.shutil, 'which', return_value=None), \
                mock.patch.dict(os.environ, {'ProgramFiles': str(programs),
                                            'LOCALAPPDATA': str(self.root / 'local')}, clear=True), \
                mock.patch.object(configure.Path, 'home', return_value=self.root):
            self.assertEqual(configure.find_hdc(), str(executable))

    def test_sdk_environment_variable(self):
        sdk = self.root / 'SDK with spaces'
        executable = sdk / 'toolchains/hdc.exe'
        executable.parent.mkdir(parents=True)
        executable.touch()
        with mock.patch.object(configure.sys, 'platform', 'win32'), \
                mock.patch.object(configure.shutil, 'which', return_value=None), \
                mock.patch.dict(os.environ, {'OHOS_SDK_HOME': str(sdk)}, clear=True):
            self.assertEqual(configure.find_hdc(), str(executable))

    def test_argument_file_preserves_quotes_unicode_and_windows_paths(self):
        path = self.root / 'arguments.json'
        argv = ['--hdc', r'C:\SDK Folder\hdc.exe', '--target', 'board-003',
                'apply', '--name', '开发板 "3" O\'Brien $(literal)', '--activate']
        for encoding in ('utf-8', 'utf-8-sig'):
            with self.subTest(encoding=encoding):
                path.write_text(json.dumps(argv, ensure_ascii=False), encoding=encoding)
                with mock.patch.object(configure, 'Board') as board_type:
                    configure.main(['--arguments-file', str(path)])
                args = board_type.call_args.args[0]
                self.assertEqual(args.hdc, argv[1])
                self.assertEqual(args.name, argv[-2])
                self.assertEqual(args.target, 'board-003')
                self.assertIsNone(args.user_id)
                board_type.return_value.apply.assert_called_once_with(argv[-2])
                board_type.return_value.activate.assert_called_once_with(300)

    def test_invalid_argument_file_rejected(self):
        path = self.root / 'arguments.json'
        for payload in ('apply', {'action': 'apply'}, ['--name', 123]):
            path.write_text(json.dumps(payload), encoding='utf-8')
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, 'array of strings'):
                configure.cli_arguments(['--arguments-file', str(path)])

    def test_hdc_uses_utf8_and_preserves_remote_shell_as_one_argument(self):
        args = argparse.Namespace(hdc=r'C:\SDK Folder\hdc.exe', target='board-003', user_id=None)
        board = configure.Board(args)
        command = "sqlite3 -json /data/settings.db 'SELECT \"开发板\";'"
        result = subprocess.CompletedProcess([], 0, stdout='[{"name":"开发板"}]', stderr='')
        with mock.patch.object(configure.subprocess, 'run', return_value=result) as run:
            self.assertEqual(board.hdc('shell', command), '[{"name":"开发板"}]')
        self.assertEqual(run.call_args.args[0], [args.hdc, '-t', args.target, 'shell', command])
        self.assertEqual(run.call_args.kwargs['encoding'], 'utf-8')
        self.assertFalse(run.call_args.kwargs.get('shell', False))


POWERSHELL = shutil.which('pwsh') or shutil.which('powershell.exe')


@unittest.skipUnless(POWERSHELL, 'PowerShell runtime not installed')
class WindowsEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='windows-entry-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '路径 with spaces'
        self.root.mkdir()
        self.wrapper = self.root / 'configure_device_name_windows.ps1'
        shutil.copyfile(Path(__file__).with_name(self.wrapper.name), self.wrapper)
        # An inert stand-in for the shared implementation: inspect arguments only.
        (self.root / 'configure_device_name.py').write_text(
            'import json, pathlib, sys\n'
            'path = pathlib.Path(sys.argv[2])\n'
            'print(json.dumps({"argv": json.loads(path.read_text(encoding="utf-8-sig")), '
            '"file": str(path)}, ensure_ascii=True))\n'
            'sys.exit(17)\n', encoding='utf-8')

    def run_wrapper(self, *args):
        return subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                               '-File', str(self.wrapper), '-Python', sys.executable, *args],
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)

    def test_forwarding_cleanup_and_exit_code(self):
        name = '开发板 "3" O\'Brien $(literal)'
        result = self.run_wrapper('-Action', 'apply', '-Target', 'board-003', '-Name', name,
                                  '-Hdc', r'C:\SDK Folder\hdc.exe', '-Activate')
        self.assertEqual(result.returncode, 17, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output['argv'], ['--wait-timeout', '300', '--target', 'board-003',
                                         '--hdc', r'C:\SDK Folder\hdc.exe',
                                         'apply', '--name', name, '--activate'])
        self.assertFalse(Path(output['file']).exists())

    def test_missing_target_rejected_before_python_entry(self):
        result = self.run_wrapper('-Action', 'apply', '-Name', 'board-name')
        self.assertEqual(result.returncode, 1)
        self.assertIn('Specify -Target', result.stderr)
        self.assertEqual(result.stdout.strip(), '')


if __name__ == '__main__':
    unittest.main()
