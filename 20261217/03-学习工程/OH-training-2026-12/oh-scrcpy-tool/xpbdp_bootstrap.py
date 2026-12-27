"""Deploy the OH 6.1 binary to one selected device and run the desktop client."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from hdc_communicator import Hdc

ROOT = Path(__file__).resolve().parents[1]
REMOTE_BINARY = "/data/local/tmp/scrcpyoh_server"
REMOTE_LOG = "/data/local/tmp/scrcpyoh_server.log"
DESKTOP_PROCESSES = (
    ("Launcher", "com.ohos.launcher", ("EntryView",)),
    ("SystemUI", "com.ohos.systemui", ("SystemUi_StatusBar", "SystemUi_NavigationB")),
)


def desktop_windows(dump, display_id):
    """Read OH 6.1 WindowManagerService rows as name -> (pid, width, height)."""
    rows = re.finditer(
        r"^(\S+)\s+(\d+)\s+([1-9]\d*)\s+(?:\S+\s+){6}"
        r"\[\s*-?\d+\s+-?\d+\s+(\d+)\s+(\d+)\s*\]\s*$", dump, re.MULTILINE)
    # OH 6.1 truncates NavigationBar in its table; accept the full name too.
    return {("SystemUi_NavigationB" if row[1] == "SystemUi_NavigationBar" else row[1]):
            (int(row[3]), int(row[4]), int(row[5]))
            for row in rows if int(row[2]) == display_id}


def recover_headless_desktop(hdc, server_log):
    # A display created after boot can leave desktop windows missing or 0x0.
    # Only recover after our helper creates or reconnects a virtual output.
    if not any(marker in server_log for marker in
               ("Headless default screen created:", "Headless output reconnected:")):
        return
    display = re.search(r"(?:Headless display ready: display=|Using existing default display=)(\d+)", server_log)
    if display is None:
        return
    display_id = int(display[1])

    def inspect():
        dump = hdc.run("shell", "hidumper", "-s", "WindowManagerService", "-a", "-a").stdout
        # An unsupported/failed dump must not look like three missing windows.
        if "WindowName" not in dump or not re.search(r"total window num:\s*\d+", dump):
            raise RuntimeError("Cannot inspect headless desktop windows: invalid WindowManagerService dump. "
                               "Inspect hidumper -s WindowManagerService -a '-a' on this target.")
        return desktop_windows(dump, display_id)

    def wait_for_windows(timeout):
        deadline = time.monotonic() + timeout
        while True:
            windows = inspect()
            problems = {name: ("missing" if name not in windows else
                               f"{windows[name][1]}x{windows[name][2]}")
                        for _, _, names in DESKTOP_PROCESSES for name in names
                        if name not in windows or min(windows[name][1:]) <= 0}
            if not problems or time.monotonic() >= deadline:
                return problems
            time.sleep(0.2)

    # Let asynchronous desktop initialization finish before restarting anything.
    problems = wait_for_windows(2)
    if not problems:
        return

    process_ids, process_names = set(), []
    for label, bundle, names in DESKTOP_PROCESSES:
        if not any(name in problems for name in names):
            continue
        # Missing windows have no owner PID in hidumper. Resolve the exact system
        # process on the selected HDC target, never guess from an unrelated window.
        result = hdc.run("shell", "pidof", bundle, check=False)
        pid = result.stdout.strip()
        if result.returncode or not re.fullmatch(r"[0-9]+", pid) or int(pid) <= 1:
            raise RuntimeError(f"Headless desktop windows unhealthy: {problems}. "
                               f"Cannot identify a single running {bundle} process on this target "
                               f"(pidof: {(result.stderr + result.stdout).strip()!r}).")
        process_ids.add(int(pid))
        process_names.append(label)
    print(f"Headless display {display_id} has unhealthy desktop windows: {problems}. "
          f"Restarting {' and '.join(process_names)} on this target.", flush=True)
    hdc.run("shell", "kill", "-TERM", *sorted(process_ids))

    problems = wait_for_windows(15)
    if not problems:
        print("Desktop, status bar and navigation bar restored. "
              "Swipe up normally if the lock screen is shown.", flush=True)
        return
    raise RuntimeError(f"Headless desktop recovery timed out; windows still unhealthy: {problems}. "
                       "Inspect hidumper -s WindowManagerService -a '-a' on this target.")


def launch(args):
    if not args.binary.is_file():
        raise FileNotFoundError(f"Build and copy the OH 6.1 server to {args.binary}")
    hdc = Hdc(args.hdc, server=args.hdc_server)
    device = hdc.select_device(args.device)
    # Check desktop dependencies before transferring or starting anything on the device.
    import PyQt6.QtWidgets  # noqa: F401
    print(f"Target: {device}; binary: {args.binary}", flush=True)
    if args.headless:
        width, height = args.headless
        print(f"Headless mode: create {width}x{height} only if no screens exist; "
              "reuse any existing default display. A created screen remains until board reboot.", flush=True)
    existing = hdc.run("shell", "pidof", "scrcpyoh_server", check=False).stdout.strip()
    if existing:
        raise RuntimeError("scrcpyoh_server is already running on this target. "
                           "Use client/main.py to connect to that instance or stop it before relaunching.")
    hdc.run("shell", "mkdir", "-p", "/data/local/tmp")
    hdc.run("file", "send", str(args.binary.resolve()), REMOTE_BINARY)
    hdc.run("shell", "chmod", "755", REMOTE_BINARY)
    process_id = None
    forwarded = False
    try:
        headless = f"--headless {args.headless[0]}x{args.headless[1]} " if args.headless else ""
        command = (f"{REMOTE_BINARY} --port {args.device_port} --max-size {args.max_size} "
                   f"--fps {args.fps} --quality {args.quality} {headless}"
                   f">{REMOTE_LOG} 2>&1 </dev/null & echo $!")
        output = hdc.run("shell", command).stdout.strip()
        process_id = int(output)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            log = hdc.run("shell", "cat", REMOTE_LOG).stdout
            if "OHS1 listening on" in log:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError(f"Server did not start; device log:\n{log}")
        recover_headless_desktop(hdc, log)
        hdc.run("fport", f"tcp:{args.port}", f"tcp:{args.device_port}")
        forwarded = True
        client = [sys.executable, str(ROOT / "client/main.py"), "--device", device,
                  "--hdc", args.hdc, "--host", args.host, "--port", str(args.port)]
        if args.hdc_server:
            client += ["--hdc-server", args.hdc_server]
        return subprocess.call(client)
    finally:
        if forwarded:
            hdc.run("fport", "rm", f"tcp:{args.port}", f"tcp:{args.device_port}", check=False)
        if process_id is not None:
            # Only stop the process started by this invocation.
            hdc.run("shell", "kill", "-TERM", process_id, check=False)
            log = hdc.run("shell", "cat", REMOTE_LOG, check=False).stdout
            print(f"Server log:\n{log}", flush=True)
        print(f"Device log retained at {REMOTE_LOG}", flush=True)


def ranged_int(minimum, maximum):
    def parse(value):
        result = int(value)
        if not minimum <= result <= maximum:
            raise argparse.ArgumentTypeError(f"Expected {minimum}..{maximum}")
        return result
    return parse


def headless_size(value):
    try:
        width, height = (int(part) for part in value.split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("Expected WIDTHxHEIGHT, for example 1280x720") from None
    if not (16 <= width <= 8192 and 16 <= height <= 8192):
        raise argparse.ArgumentTypeError("Headless width and height must be in 16..8192")
    return width, height


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="HDC device ID; required when multiple devices are connected")
    parser.add_argument("--hdc", default=os.environ.get("HDC", "hdc"))
    parser.add_argument("--hdc-server", default=os.environ.get("HDC_SERVER"))
    parser.add_argument("--host", default="127.0.0.1", help="Stream host reachable from this computer")
    parser.add_argument("--port", type=ranged_int(1, 65535), default=8000)
    parser.add_argument("--device-port", type=ranged_int(1, 65535), default=8000)
    parser.add_argument("--max-size", type=ranged_int(16, 8192), default=1280)
    parser.add_argument("--fps", type=ranged_int(1, 60), default=15)
    parser.add_argument("--quality", type=ranged_int(1, 100), default=75)
    parser.add_argument("--headless", type=headless_size, metavar="WIDTHxHEIGHT",
                        help="Create a default virtual screen if no screens exist; retained until board reboot")
    parser.add_argument("--binary", type=Path, default=ROOT / "dist/scrcpyoh_server")
    args = parser.parse_args()
    try:
        return launch(args)
    except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
