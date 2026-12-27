#!/usr/bin/env python3
"""Time one whole `hdc ... shell 'sh script.sh'` request with a monotonic clock.

Usage: python tools/time_request.py LOGFILE [--show] -- <hdc args...>
Writes the merged output bytes to LOGFILE and prints:
    ELAPSED_SECONDS=<float>
    EXIT_CODE=<int>
This is the wall-clock equivalent of `time hdc ...` (real time), starting before
the local hdc process is spawned and stopping after it has exited, so program
startup, model load, prompt processing, decoding and the hdc round trip are all
included.  No pipeline is used.
"""
import os
import subprocess
import sys
import time

HDC = os.environ.get(
    "HDC",
    r"D:\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe",
)


def main() -> int:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    logfile = args.pop(0)
    show = False
    if args and args[0] == "--show":
        show = True
        args.pop(0)
    if args and args[0] == "--":
        args.pop(0)
    os.makedirs(os.path.dirname(logfile) or ".", exist_ok=True)
    t0 = time.perf_counter()
    proc = subprocess.Popen([HDC, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    with open(logfile, "wb") as f:
        while True:
            chunk = proc.stdout.read(8192)
            if not chunk:
                break
            f.write(chunk)
            f.flush()
            if show:
                try:
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()
                except Exception:
                    pass
    rc = proc.wait()
    elapsed = time.perf_counter() - t0
    print(f"ELAPSED_SECONDS={elapsed:.3f}")
    print(f"EXIT_CODE={rc}")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
