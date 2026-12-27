#!/usr/bin/env python3
"""Provision one development board's distributed name, with optional activation.

Recipe verified on OpenHarmony-6.1.0.35. Requires root HDC and sqlite3 on
the board. Does not change the ordinary About name or Bluetooth local name.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

DEFAULT_DB = '/data/app/el1/0/database/com.ohos.settingsdata/entry/rdb/settingsdata.db'
ACCOUNT_COMMAND = 'hidumper -s AccountMgr -a "-os_account_infos"'
SOFTBUS_COMMAND = 'hidumper -s DSoftbus -a "buscenter -l local_device_info"'
GLOBAL_KEY = 'settings.general.device_name'
CUSTOM_KEY = 'settings.general.user_defined_device_name'
NAME_KEYS = (CUSTOM_KEY, 'settings.general.display_device_name',
             'settings.general.display_device_name_state')


def find_hdc(explicit=None):
    if explicit:
        return str(Path(os.path.expandvars(explicit)).expanduser())
    windows = sys.platform == 'win32'
    executable = 'hdc.exe' if windows else 'hdc'
    on_path = shutil.which(executable)
    if on_path:
        return on_path
    roots = []
    if os.environ.get('OHOS_SDK_HOME'):
        roots.append(Path(os.environ['OHOS_SDK_HOME']).expanduser())
    if windows:
        local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
        roots.extend([local / 'OpenHarmony/Sdk', local / 'Huawei/Sdk', Path.home() / 'OpenHarmony/Sdk'])
        if os.environ.get('ProgramFiles'):
            roots.append(Path(os.environ['ProgramFiles']) / 'Huawei/DevEco Studio/sdk')
    else:
        roots.append(Path.home() / 'Library/OpenHarmony/Sdk')
    for root in roots:
        for relative in ('toolchains', 'openharmony/toolchains', 'default/openharmony/toolchains'):
            direct = root / relative / executable
            if direct.is_file():
                return str(direct)
        candidates = [path for base in (root, root / 'openharmony')
                      for path in base.glob(f'*/toolchains/{executable}')
                      if path.is_file() and path.parent.parent.name.isdigit()]
        if candidates:
            return str(max(candidates, key=lambda path: int(path.parent.parent.name)))
    raise RuntimeError(f'Cannot find {executable}; add its directory to PATH or pass --hdc FULL_PATH')


def active_account(output):
    """Select the foreground active account, never the first arbitrary ID."""
    matches = list(re.finditer(r'^\s*ID:\s*(\d+)\s*$', output, re.MULTILINE))
    active = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(output)
        fields = dict(re.findall(r'^\s*([\w ]+):\s*([^\r\n]+)', output[match.end():end], re.MULTILINE))
        fields = {key.strip(): value.strip().lower() for key, value in fields.items()}
        if (fields.get('Status') == 'active' and fields.get('To Be Removed') != 'true'
                and fields.get('Create Completed') != 'false'):
            active.append({'id': int(match.group(1)), 'fields': fields})
    foreground = [account for account in active if account['fields'].get('isForeground') in ('1', 'true')]
    if len(foreground) == 1:
        return foreground[0]
    # Older dumps can omit isForeground. Only an unambiguous active account is usable.
    if not foreground and len(active) == 1 and 'isForeground' not in active[0]['fields']:
        return active[0]
    raise RuntimeError('Cannot identify one foreground active OS user from AccountMgr; '
                       'inspect its output and, if necessary, specify --user-id explicitly')


def literal(value):
    return 'NULL' if value is None else "'" + value.replace("'", "''") + "'"


def table_for(user_id):
    if not isinstance(user_id, int) or user_id < 0:
        raise ValueError('user-id must be a nonnegative integer')
    return f'USER_SETTINGSDATA_SECURE_{user_id}'


def names_query(user_id):
    return (f"SELECT 'global' AS scope, KEYWORD, VALUE FROM SETTINGSDATA "
            f'WHERE KEYWORD={literal(GLOBAL_KEY)} UNION ALL '
            f"SELECT 'secure', KEYWORD, VALUE FROM {table_for(user_id)} "
            f"WHERE KEYWORD IN ({','.join(map(literal, NAME_KEYS))}) "
            'ORDER BY scope, KEYWORD;')


def secure_values(rows):
    values = {}
    for row in rows:
        if row['scope'] != 'secure':
            continue
        key = row['KEYWORD']
        if key in values:
            raise RuntimeError(f'Duplicate secure key: {key}; inspect before changing it.')
        values[key] = row['VALUE']
    return values


def mutation_sql(user_id, values, restore=False):
    """Change only custom name, or restore the three saved secure name fields."""
    table = table_for(user_id)
    keys = NAME_KEYS if restore else (CUSTOM_KEY,)
    query = [
        'BEGIN IMMEDIATE;',
        # Check inside the write transaction too. With sqlite3 -bail, a failed
        # CHECK closes the connection and rolls back without modifying names.
        'CREATE TEMP TABLE name_guard (ok INTEGER CHECK (ok=1));',
        'INSERT INTO name_guard SELECT CASE WHEN EXISTS ('
        f"SELECT 1 FROM {table} WHERE KEYWORD IN ({','.join(map(literal, NAME_KEYS))}) "
        'GROUP BY KEYWORD HAVING COUNT(*)>1) THEN 0 ELSE 1 END;',
    ]
    for key in keys:
        if key not in values:
            if not restore:
                raise ValueError('Missing custom name')
            query.append(f'DELETE FROM {table} WHERE KEYWORD={literal(key)};')
            continue
        value = literal(values[key])
        query.extend([
            f'UPDATE {table} SET VALUE={value} WHERE KEYWORD={literal(key)};',
            f'INSERT INTO {table}(KEYWORD, VALUE) SELECT {literal(key)}, {value} '
            f'WHERE NOT EXISTS (SELECT 1 FROM {table} WHERE KEYWORD={literal(key)});',
        ])
    return '\n'.join(query + ['DROP TABLE name_guard;', 'COMMIT;']) + '\n'


def read_backup(path, user_id):
    # A standalone SQLite .backup can retain the WAL header. immutable=1
    # permits reading it without creating a WAL/SHM beside the saved snapshot.
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    try:
        if connection.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('Backup integrity check failed')
        connection.row_factory = sqlite3.Row
        rows = [dict(row) for row in connection.execute(names_query(user_id))]
        secure_values(rows)
        return rows
    finally:
        connection.close()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def validate_backup_context(metadata, target, user_id, db):
    if metadata.get('format') != 1:
        raise RuntimeError('Unsupported backup metadata format')
    for key, expected in [('target', target), ('user_id', user_id), ('db', db)]:
        if metadata.get(key) != expected:
            raise RuntimeError(f'Backup {key} mismatch; refusing to restore to another board/user/database')


class Board:
    def __init__(self, args):
        self.args = args
        self._user_id = args.user_id
        self._deadline = None

    @property
    def user_id(self):
        if self._user_id is None:
            self._user_id = active_account(self.hdc('shell', ACCOUNT_COMMAND))['id']
            print(f'Auto-detected OS user: {self._user_id}', file=sys.stderr)
        return self._user_id

    def hdc(self, *command, timeout=45):
        if self._deadline is not None:
            timeout = min(timeout, max(0.01, self._deadline - time.monotonic()))
        target = ['-t', self.args.target] if self.args.target else []
        result = subprocess.run([self.args.hdc, *target, *command],
                                capture_output=True, text=True, encoding='utf-8',
                                errors='replace', timeout=timeout)
        combined = result.stdout + result.stderr
        if result.returncode or '[Fail]' in combined or 'Connect server failed' in combined:
            raise RuntimeError(combined.strip())
        return result.stdout.strip()

    def sql(self, query, readonly=True):
        command = ['sqlite3', '-batch', '-bail', '-cmd', '.timeout 5000']
        if readonly:
            command.append('-readonly')
        command += ['-json', self.args.db, query]
        output = self.hdc('shell', shlex.join(command))
        # Any SQL error text also fails JSON parsing; do not report it as success.
        return json.loads(output) if output else []

    def inspect(self):
        return {
            'target': self.args.target,
            'user_id': self.user_id,
            'user_id_source': 'explicit' if self.args.user_id is not None else 'AccountMgr',
            'db': self.args.db,
            'identity': self.hdc('shell', 'id'),
            'firmware': self.hdc('shell', 'param get const.ohos.fullname'),
            'names': self.sql(names_query(self.user_id)),
            'softbus_local': self.hdc('shell', SOFTBUS_COMMAND),
        }

    def require_root(self):
        if 'uid=0(' not in self.hdc('shell', 'id'):
            raise RuntimeError('This development-board recipe requires root HDC shell access')

    def backup(self, purpose, desired_name=None):
        root = self.args.backup_root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        prefix = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-')
        directory = Path(tempfile.mkdtemp(prefix=prefix, dir=root))
        print(f'Backup directory: {directory}', flush=True)
        remote = f'/data/local/tmp/distributed-name-{uuid.uuid4().hex}.db'
        destination = directory / 'settingsdata-before.db'
        command = shlex.join(['sqlite3', '-batch', '-bail', '-readonly', '-cmd',
                              '.timeout 5000', self.args.db, '.backup ' + remote])
        output = self.hdc('shell', command)
        if output:
            raise RuntimeError(output)
        self.hdc('file', 'recv', remote, str(destination), timeout=120)
        rows = read_backup(destination, self.user_id)
        metadata = {
            'format': 1, 'target': self.args.target, 'user_id': self.user_id,
            'db': self.args.db, 'purpose': purpose, 'desired_name': desired_name,
            'created_at': datetime.datetime.now().astimezone().isoformat(),
            'sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
        }
        save_json(directory / 'metadata.json', metadata)
        save_json(directory / 'before-names.json', rows)
        (directory / 'rollback-name-fields.sql').write_text(
            mutation_sql(self.user_id, secure_values(rows), restore=True), encoding='utf-8')
        self.hdc('shell', shlex.join(['rm', '-f', remote]))
        return directory

    def apply(self, name):
        if not name.strip() or any(ord(char) < 32 or ord(char) == 127 for char in name):
            raise ValueError('Name must be nonblank and contain no control characters')
        if len(name.encode('utf-8')) > 64:
            raise ValueError('This helper limits names to 64 UTF-8 bytes; use a short board label')
        self.require_root()
        print(f'Target: {self.args.target}; OS user: {self.user_id}', flush=True)
        secure_values(self.sql(names_query(self.user_id)))
        directory = self.backup('before-apply', name)
        self.sql(mutation_sql(self.user_id, {CUSTOM_KEY: name}), readonly=False)
        after = self.sql(names_query(self.user_id))
        save_json(directory / 'after-names.json', after)
        if secure_values(after).get(CUSTOM_KEY) != name:
            raise RuntimeError(f'Name verification failed. Backup: {directory}')
        print(f'Custom distributed name written: {name}')
        return directory

    def wait_for(self, description, operation, timeout):
        self._deadline = time.monotonic() + timeout
        last_error = 'not ready'
        next_progress = 0
        try:
            while time.monotonic() < self._deadline:
                try:
                    return operation()
                except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
                    last_error = str(error)
                remaining = self._deadline - time.monotonic()
                if remaining <= 0:
                    break
                if time.monotonic() >= next_progress:
                    print(f'Waiting for {description}: {last_error}', flush=True)
                    next_progress = time.monotonic() + 20
                time.sleep(min(3, remaining))
        finally:
            self._deadline = None
        raise RuntimeError(f'Timed out waiting for {description}: {last_error}. '
                           'The saved name and backup remain; check the board before retrying activation.')

    def boot_id(self):
        value = self.hdc('shell', 'cat /proc/sys/kernel/random/boot_id').strip()
        if not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', value):
            raise RuntimeError('Cannot read a valid Linux boot ID')
        return value

    def activate(self, timeout=300):
        """Reboot once, wait for a new fully started session, reload, then check."""
        self.require_root()
        user_id = self.user_id
        expected = secure_values(self.sql(names_query(user_id))).get(CUSTOM_KEY)
        if not expected:
            raise RuntimeError('No custom name to activate; run apply --name NAME first')
        before = self.boot_id()
        print('Rebooting the selected board. Unlock it if a lock screen appears.', flush=True)
        self.hdc('target', 'boot', timeout=30)

        def ready():
            if self.boot_id() == before:
                raise RuntimeError('the board has not entered a new boot session')
            if self.hdc('shell', 'param get bootevent.boot.completed').strip() != 'true':
                raise RuntimeError('system startup is incomplete')
            account = active_account(self.hdc('shell', ACCOUNT_COMMAND))
            if account['id'] != user_id or account['fields'].get('Verified') != 'true':
                raise RuntimeError(f'OS user {user_id} is not foreground and unlocked yet')
            self.sql(names_query(user_id))
            if not re.search(r'^DeviceName->\S', self.hdc('shell', SOFTBUS_COMMAND), re.MULTILINE):
                raise RuntimeError('SoftBus is not ready')

        self.wait_for('startup and the selected OS user', ready, timeout)
        print('Reloading DeviceManager...', flush=True)
        self.hdc('shell', 'service_control stop device_manager')
        self.hdc('shell', 'service_control start device_manager')

        def updated():
            values = secure_values(self.sql(names_query(user_id)))
            if values.get(CUSTOM_KEY) != expected or values.get(NAME_KEYS[1]) != expected:
                raise RuntimeError('DeviceManager has not updated the display name yet')
            output = self.hdc('shell', SOFTBUS_COMMAND)
            if not re.search(r'^DeviceName->\S', output, re.MULTILINE):
                raise RuntimeError('SoftBus diagnostic is not available yet')
            return output

        diagnostic = self.wait_for('the display name', updated, timeout)
        print(f'Custom name and display name verified: {expected}')
        print(diagnostic)
        print('SoftBus names can be masked. Reopen Device List on another board to verify discovery.')

    def rollback(self, directory):
        metadata = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
        # Reject a wrong board/database before querying its current user.
        backup_user = self.args.user_id if self.args.user_id is not None else metadata.get('user_id')
        validate_backup_context(metadata, self.args.target, backup_user, self.args.db)
        path = directory / 'settingsdata-before.db'
        if hashlib.sha256(path.read_bytes()).hexdigest() != metadata['sha256']:
            raise RuntimeError('Backup checksum mismatch')
        validate_backup_context(metadata, self.args.target, self.user_id, self.args.db)
        original = secure_values(read_backup(path, self.user_id))
        self.require_root()
        safety = self.backup('before-rollback')
        self.sql(mutation_sql(self.user_id, original, restore=True), readonly=False)
        after = self.sql(names_query(self.user_id))
        save_json(safety / 'after-rollback-names.json', after)
        if secure_values(after) != original:
            raise RuntimeError(f'Rollback verification failed. Safety backup: {safety}')
        print('Saved secure name fields restored. Other settings were not restored from the backup.')
        print('Next: reboot, wait for full startup, then stop/start device_manager and inspect.')


def cli_arguments(argv):
    # Windows PowerShell 5.1 can alter embedded quotes when calling native
    # programs. The PS1 entry point uses a UTF-8 JSON file to preserve each arg.
    if len(argv) == 2 and argv[0] == '--arguments-file':
        argv = json.loads(Path(argv[1]).read_text(encoding='utf-8-sig'))
        if not isinstance(argv, list) or any(not isinstance(arg, str) for arg in argv):
            raise ValueError('The arguments file must contain a JSON array of strings')
    return argv


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hdc', help='HDC executable; otherwise use PATH or the local OpenHarmony SDK')
    parser.add_argument('--target', help='One explicit HDC target ID; required except for targets')
    parser.add_argument('--user-id', type=int, help='Override automatic foreground-user detection')
    parser.add_argument('--db', default=DEFAULT_DB)
    parser.add_argument('--backup-root', type=Path,
                        default=Path(__file__).resolve().parents[1] / '.device-name-backups')
    parser.add_argument('--wait-timeout', type=int, default=300,
                        help='Seconds to wait for each activation stage (default: 300)')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('targets', help='List connected HDC targets')
    commands.add_parser('inspect', help='Read current names, firmware and shell identity')
    commands.add_parser('activate', help='Reboot, wait, reload DeviceManager and inspect the saved name')
    apply_parser = commands.add_parser('apply', help='Back up, then set the explicit custom name')
    apply_parser.add_argument('--name', required=True)
    apply_parser.add_argument('--activate', action='store_true',
                              help='Also reboot, wait, reload DeviceManager and check the display name')
    rollback_parser = commands.add_parser('rollback', help='Restore only saved secure name fields')
    rollback_parser.add_argument('--backup', required=True, type=Path)
    args = parser.parse_args(cli_arguments(sys.argv[1:] if argv is None else argv))
    if args.user_id is not None:
        table_for(args.user_id)
    if args.wait_timeout <= 0:
        parser.error('--wait-timeout must be positive')
    if args.action != 'targets' and (not args.target or not args.target.strip() or args.target.startswith('-')):
        parser.error('Provide one nonempty target ID from hdc list targets')
    args.hdc = find_hdc(args.hdc)
    board = Board(args)
    if args.action == 'targets':
        print(board.hdc('list', 'targets'))
    elif args.action == 'inspect':
        print(json.dumps(board.inspect(), ensure_ascii=False, indent=2))
    elif args.action == 'activate':
        board.activate(args.wait_timeout)
    elif args.action == 'apply':
        board.apply(args.name)
        if args.activate:
            board.activate(args.wait_timeout)
        else:
            print('Next: run activate for this target, or reboot and reload DeviceManager manually.')
    else:
        board.rollback(args.backup.resolve())


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
