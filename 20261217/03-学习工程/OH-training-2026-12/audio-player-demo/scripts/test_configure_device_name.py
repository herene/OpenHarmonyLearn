"""Offline tests: real SQLite, simulated HDC transport; no board connections."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

import configure_device_name as configure

ACCOUNT_DUMP = '''
----------------------------------AccountMgr----------------------------------
OsAccount info:
    ID: 100
    Name: u**********
    Type: admin
    Status: active
    isForeground: 1
    dispalyId: 0
    Verified: true
    Create Completed: true
    To Be Removed: false
'''


class LocalBoard(configure.Board):
    """Use local SQLite files for the limited shell/file commands in the helper."""
    def hdc(self, *command, timeout=45):
        remote_root = self.args.backup_root.parent / 'remote'
        remote_root.mkdir(exist_ok=True)

        def local_remote(path):
            if not path.startswith('/data/local/tmp/distributed-name-'):
                raise AssertionError(f'Unexpected remote path: {path}')
            return remote_root / Path(path).name

        if command[0] == 'shell':
            parts = shlex.split(command[1])
            if parts == ['id']:
                return 'uid=0(root) gid=0(root)'
            if parts == ['param', 'get', 'const.ohos.fullname']:
                return 'OpenHarmony-6.1.0.35'
            if command[1] == configure.ACCOUNT_COMMAND:
                return getattr(self, 'account_dump', ACCOUNT_DUMP)
            if command[1] == configure.SOFTBUS_COMMAND:
                return '-----LocalDeviceInfo-----\nDeviceName->l******3'
            if parts[0] == 'sqlite3':
                if parts[-1].startswith('.backup '):
                    target = local_remote(parts[-1][len('.backup '):])
                    parts[-1] = '.backup ' + shlex.quote(str(target))
                result = subprocess.run(parts, capture_output=True, text=True, timeout=timeout)
                if result.returncode:
                    raise RuntimeError(result.stdout + result.stderr)
                return result.stdout.strip()
            if parts[:2] == ['rm', '-f']:
                local_remote(parts[2]).unlink()
                return ''
        elif command[:2] == ('file', 'recv'):
            shutil.copyfile(local_remote(command[2]), command[3])
            return 'FileTransfer finish'
        raise AssertionError(f'Unexpected command: {command}')


@unittest.skipUnless(shutil.which('sqlite3'), 'local sqlite3 CLI required')
class ProvisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='name-tests-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.args = argparse.Namespace(hdc='unused', target='test-board-003', user_id=100,
                                       db=str(self.root / 'settings.db'),
                                       backup_root=self.root / 'backups')
        self.board = LocalBoard(self.args)
        with sqlite3.connect(self.args.db) as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            for table in ('SETTINGSDATA', 'USER_SETTINGSDATA_SECURE_100'):
                connection.execute(f'CREATE TABLE {table} (ID INTEGER PRIMARY KEY AUTOINCREMENT, '
                                   'KEYWORD TEXT, VALUE TEXT CHECK(LENGTH(VALUE)<=1000))')
            connection.executemany('INSERT INTO SETTINGSDATA(KEYWORD, VALUE) VALUES (?, ?)',
                                   [(configure.GLOBAL_KEY, 'lyh-oh-003'),
                                    (configure.GLOBAL_KEY, 'SysLong RoboPi')])
            connection.executemany('INSERT INTO USER_SETTINGSDATA_SECURE_100(KEYWORD, VALUE) VALUES (?, ?)',
                                   [(configure.NAME_KEYS[1], 'SysLong RoboPi'),
                                    ('unrelated.setting', 'keep me')])
        self.output = io.StringIO()
        capture = contextlib.redirect_stdout(self.output)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def all_rows(self):
        with sqlite3.connect(self.args.db) as connection:
            return {table: connection.execute(f'SELECT KEYWORD, VALUE FROM {table} ORDER BY ID').fetchall()
                    for table in ('SETTINGSDATA', 'USER_SETTINGSDATA_SECURE_100')}

    def backup_dir(self):
        return next(self.args.backup_root.iterdir())

    def test_apply_quoted_name_preserves_global_duplicates_and_other_fields(self):
        original = self.all_rows()
        name = "board's $(literal); 中文"
        self.board.apply(name)
        current = self.all_rows()
        self.assertEqual(original['SETTINGSDATA'], current['SETTINGSDATA'])
        self.assertEqual(current['USER_SETTINGSDATA_SECURE_100'],
                         original['USER_SETTINGSDATA_SECURE_100'] + [(configure.CUSTOM_KEY, name)])
        directory = self.backup_dir()
        before = configure.read_backup(directory / 'settingsdata-before.db', 100)
        self.assertNotIn(configure.CUSTOM_KEY, configure.secure_values(before))
        self.assertEqual(self.board.inspect()['target'], self.args.target)

    def test_rollback_removes_previously_missing_keys_and_restores_display(self):
        original = self.all_rows()
        self.board.apply('lyh-oh-003')
        directory = self.backup_dir()
        self.board.sql("UPDATE USER_SETTINGSDATA_SECURE_100 SET VALUE='lyh-oh-003' "
                       "WHERE KEYWORD='settings.general.display_device_name'; "
                       "INSERT INTO USER_SETTINGSDATA_SECURE_100(KEYWORD, VALUE) VALUES "
                       "('settings.general.display_device_name_state', '1');", readonly=False)
        self.board.rollback(directory)
        self.assertEqual(self.all_rows(), original)
        self.assertEqual(len(list(self.args.backup_root.iterdir())), 2)

    def test_existing_custom_name_and_null_state_round_trip(self):
        with sqlite3.connect(self.args.db) as connection:
            connection.executemany('INSERT INTO USER_SETTINGSDATA_SECURE_100(KEYWORD, VALUE) VALUES (?, ?)',
                                   [(configure.CUSTOM_KEY, "old'name"), (configure.NAME_KEYS[2], None)])
        original = self.all_rows()
        self.board.apply('new-name')
        self.board.rollback(self.backup_dir())
        self.assertEqual(self.all_rows(), original)

    def test_duplicate_secure_key_rejected_before_apply(self):
        self.board.sql("INSERT INTO USER_SETTINGSDATA_SECURE_100(KEYWORD, VALUE) VALUES "
                       "('settings.general.display_device_name', 'duplicate');", readonly=False)
        original = self.all_rows()
        with self.assertRaisesRegex(RuntimeError, 'Duplicate secure key'):
            self.board.apply('new-name')
        self.assertEqual(self.all_rows(), original)
        self.assertFalse(self.args.backup_root.exists())

    def test_transaction_guard_rejects_late_duplicate_without_writing(self):
        self.board.sql("INSERT INTO USER_SETTINGSDATA_SECURE_100(KEYWORD, VALUE) VALUES "
                       "('settings.general.display_device_name', 'duplicate');", readonly=False)
        original = self.all_rows()
        with self.assertRaisesRegex(RuntimeError, 'CHECK constraint failed'):
            self.board.sql(configure.mutation_sql(100, {configure.CUSTOM_KEY: 'new-name'}), readonly=False)
        self.assertEqual(self.all_rows(), original)

    def test_wrong_target_user_or_db_rejected_before_device_access(self):
        self.board.apply('new-name')
        directory = self.backup_dir()
        original = self.all_rows()
        for key, value in [('target', 'another-board'), ('user_id', 101), ('db', '/other.db')]:
            with self.subTest(key=key):
                args = argparse.Namespace(**{**vars(self.args), key: value})
                board = configure.Board(args)
                # Invalid context must fail before any HDC access.
                board.hdc = lambda *a, **k: self.fail('Unexpected device access')
                with self.assertRaisesRegex(RuntimeError, 'mismatch'):
                    board.rollback(directory)
        self.assertEqual(self.all_rows(), original)

    def test_changed_backup_rejected(self):
        self.board.apply('new-name')
        directory = self.backup_dir()
        with (directory / 'settingsdata-before.db').open('ab') as stream:
            stream.write(b'corruption')
        original = self.all_rows()
        with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
            self.board.rollback(directory)
        self.assertEqual(self.all_rows(), original)

    def test_repeated_apply_is_upsert_and_has_separate_backups(self):
        self.board.apply('first')
        self.board.apply('second')
        values = [value for key, value in self.all_rows()['USER_SETTINGSDATA_SECURE_100']
                  if key == configure.CUSTOM_KEY]
        self.assertEqual(values, ['second'])
        self.assertEqual(len(list(self.args.backup_root.iterdir())), 2)

    def test_invalid_names_fail_before_backup(self):
        for name in ['', '  ', 'line\nbreak', 'nul\0byte', '中' * 22]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.board.apply(name)
        self.assertFalse(self.args.backup_root.exists())

    def test_auto_detect_user_for_apply_and_rollback(self):
        self.args.user_id = None
        self.board = LocalBoard(self.args)
        original = self.all_rows()
        self.board.apply('auto-user-name')
        directory = self.backup_dir()
        metadata = json.loads((directory / 'metadata.json').read_text())
        self.assertEqual(metadata['user_id'], 100)
        self.assertEqual(self.board.inspect()['user_id_source'], 'AccountMgr')
        LocalBoard(self.args).rollback(directory)
        self.assertEqual(self.all_rows(), original)

    def test_auto_detect_non_100_user(self):
        with sqlite3.connect(self.args.db) as connection:
            connection.execute('ALTER TABLE USER_SETTINGSDATA_SECURE_100 '
                               'RENAME TO USER_SETTINGSDATA_SECURE_101')
        self.args.user_id = None
        self.board = LocalBoard(self.args)
        self.board.account_dump = ACCOUNT_DUMP.replace('ID: 100', 'ID: 101')
        self.board.apply('user-101-name')
        metadata = json.loads((self.backup_dir() / 'metadata.json').read_text())
        self.assertEqual(metadata['user_id'], 101)
        values = configure.secure_values(self.board.sql(configure.names_query(101)))
        self.assertEqual(values[configure.CUSTOM_KEY], 'user-101-name')

    def test_ambiguous_auto_detection_does_not_write(self):
        self.args.user_id = None
        self.board = LocalBoard(self.args)
        self.board.account_dump = ACCOUNT_DUMP + ACCOUNT_DUMP.replace('ID: 100', 'ID: 101')
        original = self.all_rows()
        with self.assertRaisesRegex(RuntimeError, 'Cannot identify'):
            self.board.apply('ambiguous')
        self.assertFalse(self.args.backup_root.exists())
        self.assertEqual(self.all_rows(), original)

    def test_rollback_rejects_changed_foreground_user(self):
        self.args.user_id = None
        self.board = LocalBoard(self.args)
        self.board.apply('new-name')
        original = self.all_rows()
        another_session = LocalBoard(self.args)
        another_session.account_dump = ACCOUNT_DUMP.replace('ID: 100', 'ID: 101')
        with self.assertRaisesRegex(RuntimeError, 'user_id mismatch'):
            another_session.rollback(self.backup_dir())
        self.assertEqual(self.all_rows(), original)


class AccountTests(unittest.TestCase):
    def test_real_board_dump(self):
        self.assertEqual(configure.active_account(ACCOUNT_DUMP)['id'], 100)

    def test_foreground_user_wins_over_background_active_user(self):
        background = ACCOUNT_DUMP.replace('ID: 100', 'ID: 0').replace('isForeground: 1', 'isForeground: 0')
        self.assertEqual(configure.active_account(background + ACCOUNT_DUMP)['id'], 100)

    def test_inactive_user_is_not_selected(self):
        inactive = ACCOUNT_DUMP.replace('ID: 100', 'ID: 101').replace('Status: active', 'Status: inactive')
        self.assertEqual(configure.active_account(inactive + ACCOUNT_DUMP)['id'], 100)

    def test_single_active_user_on_dump_without_foreground_field(self):
        self.assertEqual(configure.active_account(ACCOUNT_DUMP.replace('    isForeground: 1\n', ''))['id'], 100)

    def test_invalid_or_ambiguous_dump_is_rejected(self):
        for dump in [
            'Usage:dump <command> [options]\n-os_account_infos',
            ACCOUNT_DUMP.replace('isForeground: 1', 'isForeground: 0'),
            ACCOUNT_DUMP.replace('Status: active', 'Status: inactive'),
            ACCOUNT_DUMP.replace('To Be Removed: false', 'To Be Removed: true'),
            ACCOUNT_DUMP.replace('Create Completed: true', 'Create Completed: false'),
            ACCOUNT_DUMP + ACCOUNT_DUMP.replace('ID: 100', 'ID: 101'),
            (ACCOUNT_DUMP + ACCOUNT_DUMP.replace('ID: 100', 'ID: 101')).replace('    isForeground: 1\n', ''),
        ]:
            with self.subTest(dump=dump), self.assertRaisesRegex(RuntimeError, 'Cannot identify'):
                configure.active_account(dump)


class ActivationBoard(configure.Board):
    """In-memory board for testing reboot/wait/reload ordering and failures."""
    def __init__(self):
        super().__init__(argparse.Namespace(user_id=None, target='simulated-board'))
        self.calls = []
        self.rebooted = False
        self.old_boot_poll = True
        self.never_reboots = False
        self.unlocks = True
        self.startup_complete = True
        self.display_updates = True
        self.display_name = 'old-name'

    def hdc(self, *command, timeout=45):
        self.calls.append(command)
        if command == ('shell', 'id'):
            return 'uid=0(root)'
        if command == ('shell', configure.ACCOUNT_COMMAND):
            return ACCOUNT_DUMP if self.unlocks else ACCOUNT_DUMP.replace('Verified: true', 'Verified: false')
        if command == ('shell', 'cat /proc/sys/kernel/random/boot_id'):
            old = '11111111-1111-1111-1111-111111111111'
            if not self.rebooted or self.never_reboots:
                return old
            if self.old_boot_poll:
                self.old_boot_poll = False
                return old
            return '22222222-2222-2222-2222-222222222222'
        if command == ('target', 'boot'):
            self.rebooted = True
            return 'Rebooting'
        if command == ('shell', 'param get bootevent.boot.completed'):
            return 'true ' if self.startup_complete else 'false'
        if command == ('shell', configure.SOFTBUS_COMMAND):
            return '-----LocalDeviceInfo-----\nDeviceName->n******e'
        if command == ('shell', 'service_control stop device_manager'):
            return ''
        if command == ('shell', 'service_control start device_manager'):
            if self.display_updates:
                self.display_name = 'new-name'
            return ''
        raise AssertionError(f'Unexpected command: {command}')

    def sql(self, query, readonly=True):
        if not readonly:
            raise AssertionError('Activation must not directly write the database')
        return [{'scope': 'secure', 'KEYWORD': configure.CUSTOM_KEY, 'VALUE': 'new-name'},
                {'scope': 'secure', 'KEYWORD': configure.NAME_KEYS[1], 'VALUE': self.display_name}]


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.board = ActivationBoard()
        self.now = 0
        self.output = io.StringIO()
        patches = [mock.patch.object(configure.time, 'monotonic', side_effect=lambda: self.now),
                   mock.patch.object(configure.time, 'sleep', side_effect=self.advance),
                   contextlib.redirect_stdout(self.output)]
        for patch in patches:
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def advance(self, duration):
        self.now += duration

    def test_reboot_then_wait_then_reload_and_check(self):
        self.board.activate(timeout=9)
        boot = self.board.calls.index(('target', 'boot'))
        completed = self.board.calls.index(('shell', 'param get bootevent.boot.completed'))
        stop = self.board.calls.index(('shell', 'service_control stop device_manager'))
        start = self.board.calls.index(('shell', 'service_control start device_manager'))
        self.assertLess(boot, completed)
        self.assertLess(completed, stop)
        self.assertLess(stop, start)
        self.assertEqual(self.board.calls.count(('target', 'boot')), 1)
        self.assertIn('display name verified: new-name', self.output.getvalue())
        self.assertGreaterEqual(self.now, 3)  # It waited out the initial old boot session.

    def test_old_boot_id_never_counts_as_reconnected(self):
        self.board.never_reboots = True
        with self.assertRaisesRegex(RuntimeError, 'Timed out'):
            self.board.activate(timeout=9)
        self.assertNotIn(('shell', 'service_control stop device_manager'), self.board.calls)

    def test_locked_account_prevents_reload(self):
        self.board.unlocks = False
        with self.assertRaisesRegex(RuntimeError, 'unlocked'):
            self.board.activate(timeout=9)
        self.assertNotIn(('shell', 'service_control stop device_manager'), self.board.calls)

    def test_incomplete_startup_prevents_reload(self):
        self.board.startup_complete = False
        with self.assertRaisesRegex(RuntimeError, 'startup is incomplete'):
            self.board.activate(timeout=9)
        self.assertNotIn(('shell', 'service_control stop device_manager'), self.board.calls)

    def test_display_name_failure_is_not_reported_as_success(self):
        self.board.display_updates = False
        with self.assertRaisesRegex(RuntimeError, 'has not updated'):
            self.board.activate(timeout=9)
        self.assertNotIn('display name verified', self.output.getvalue())


if __name__ == '__main__':
    unittest.main()
