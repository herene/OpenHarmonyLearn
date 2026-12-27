"""Run OpenHarmony_Scrcpy on one OH 6.1 RoboPi, optionally with a headless display."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from hdc_communicator import Hdc
from xpbdp_bootstrap import headless_size, recover_headless_desktop

ROOT = Path(__file__).resolve().parent
HOLDER_PATH = '/data/local/tmp/ohscrcpy_headless_holder'
HOLDER_LOG = '/data/local/tmp/ohscrcpy_headless_holder.log'
SERVER_PATH = '/data/local/tmp/ohscrcpy_server'


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError('Port must be between 1 and 65535.')
    return port


def running_pids(hdc, *names):
    """Accept pidof's empty/no-match result, but never treat an HDC error as a PID."""
    result = hdc.run('shell', 'pidof', *names, check=False)
    output = result.stdout.strip()
    pids = output.split()
    if (result.returncode not in (0, 1) or result.stderr.strip()
            or any(not pid.isascii() or not pid.isdecimal() or int(pid) <= 1 for pid in pids)
            or (result.returncode == 1 and pids)):
        detail = (result.stderr + result.stdout).strip() or f'exit status {result.returncode}'
        raise RuntimeError(f'Could not check board processes ({", ".join(names)}): {detail}. '
                           'Check that the selected HDC target is Connected, then retry.')
    return pids


def run(args):
    # Check laptop dependencies before deploying to the board.
    import av, numpy, PIL, psutil, tkinter  # noqa: F401
    hdc_path = shutil.which(args.hdc)
    if hdc_path is None:
        raise RuntimeError('HDC was not found. Use --hdc /path/to/hdc.')
    hdc_path = str(Path(hdc_path).resolve())
    hdc = Hdc(hdc_path)
    hdc.select_device(args.device)
    print(f'Target: {hdc.device}', flush=True)
    if args.port is not None:
        print(f'Instance port: {args.port} (laptop forwarding and board server)', flush=True)
    server = ROOT / 'Client/ohscrcpy_server'
    if not server.is_file():
        raise FileNotFoundError(server)
    existing = running_pids(hdc, 'ohscrcpy_server')
    if existing:
        raise RuntimeError(f'OpenHarmony_Scrcpy is already running on this board (PID: {" ".join(existing)}). '
                           'Close that client first; if it has already closed, stop the leftover process.')
    holder_pid = None
    client_started = False
    try:
        hdc.run('shell', 'mkdir', '-p', '/data/local/tmp')
        if args.headless:
            existing = running_pids(hdc, 'scrcpyoh_server', 'ohscrcpy_headless_holder')
            if existing:
                raise RuntimeError('An xpbdp server or headless helper is still running on this board '
                                   f'(PID: {" ".join(existing)}). Close its client first; '
                                   'if the client has already closed, stop the leftover process and retry.')
            hdc.run('file', 'send', ROOT / 'scrcpyoh_headless_holder', HOLDER_PATH)
            hdc.run('shell', 'chmod', '755', HOLDER_PATH)
            width, height = args.headless
            holder_port = 18184 if args.port == 18183 else 18183
            command = (f'{HOLDER_PATH} --headless {width}x{height} --port {holder_port} '
                       f'>{HOLDER_LOG} 2>&1 </dev/null & echo $!')
            holder_pid = int(hdc.run('shell', command).stdout.strip())
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                log = hdc.run('shell', 'cat', HOLDER_LOG).stdout
                if 'OHS1 listening on' in log:
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError(f'Headless display did not become ready:\n{log}')
            print(log, flush=True)
            recover_headless_desktop(hdc, log)
            print('The helper keeps the virtual output active. No JPEG stream is connected.', flush=True)
        hdc.run('file', 'send', server, SERVER_PATH)
        hdc.run('shell', 'chmod', '755', SERVER_PATH)
        version = hdc.run('shell', SERVER_PATH, '--version').stdout
        print(version, flush=True)
        env = os.environ.copy()
        env['OHSCRCPY_HDC'] = hdc_path
        env['OHSCRCPY_DEVICE'] = hdc.device
        if args.port is not None:
            env['OHSCRCPY_PORT'] = str(args.port)
        else:
            env.pop('OHSCRCPY_PORT', None)
        print('In the window, click Connect after the server is ready. Unlock normally if prompted.', flush=True)
        client_started = True
        return subprocess.call([sys.executable, ROOT / 'Client/main.py'], cwd=ROOT / 'Client', env=env)
    finally:
        # The upstream GUI can prestart a server before connecting its video socket.
        # No server was running when this invocation began, so clean up that trial too.
        if client_started:
            try:
                pids = running_pids(hdc, 'ohscrcpy_server')
            except RuntimeError as error:
                print(f'Server cleanup could not check the board: {error}', file=sys.stderr)
                pids = []
            if pids:
                hdc.run('shell', 'kill', '-TERM', *pids, check=False)
        if holder_pid is not None:
            hdc.run('shell', 'kill', '-TERM', holder_pid, check=False)
            print(f'Headless helper stopped; its log remains at {HOLDER_LOG}.', flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True, help='Exact HDC target ID')
    parser.add_argument('--hdc', default=os.environ.get('HDC', 'hdc'))
    parser.add_argument('--port', type=port_number, metavar='PORT',
                        help='Use this exact laptop forwarding and board server port (1-65535); '
                             'choose a different port for each instance. Default: auto-select from 27183')
    parser.add_argument('--headless', type=headless_size, metavar='WIDTHxHEIGHT',
                        help='Create or reattach the default virtual display; an existing size is reused')
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
