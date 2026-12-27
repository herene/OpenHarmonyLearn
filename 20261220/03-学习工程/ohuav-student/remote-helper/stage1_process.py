"""Stop only a foreground Python process launched in the exact course directory."""
import os
from pathlib import Path
import signal
import time


def matches(proc, folder, script):
    try:
        if proc.stat().st_uid != os.getuid() or os.readlink(proc/'cwd') != folder:
            return False
        args = (proc/'cmdline').read_bytes().rstrip(b'\0').split(b'\0')
        if not args or os.path.basename(args[0]) != b'python3':
            return False
        name = os.fsencode(script)
        return args[1:] in ([name], [b'-u', name])
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return False


def handle(folder, script, check):
    def find():
        return [p for p in Path('/proc').glob('[0-9]*') if matches(p, folder, script)]

    targets = find()
    if not targets:
        return '未运行'
    if check:
        return '运行中，PID ' + ', '.join(p.name for p in targets)
    for proc in targets:
        try:
            if matches(proc, folder, script):
                os.kill(int(proc.name), signal.SIGINT)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 5
    while find():
        if time.monotonic() >= deadline:
            raise RuntimeError(f'{script} 仍在运行，请教师检查，未强制结束')
        time.sleep(.15)
    return '已退出'
