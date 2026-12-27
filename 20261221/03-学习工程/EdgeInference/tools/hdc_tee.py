#!/usr/bin/env python3
"""Run hdc with the given arguments, teeing merged stdout/stderr bytes to a log.

Usage: python tools/hdc_tee.py <logfile> [--append] <hdc args...>
The log is written as raw bytes exactly as hdc emitted them (UTF-8 from board).
"""
import os
import subprocess
import sys

# The SDK 23 hdc client is 3.2.0c; the already-running server (screen mirror) was
# 3.2.0f.  Mixing the two versions made the USB target flap offline, so use the
# matching 3.2.0f client from DevEco Studio (override with the HDC env var).
HDC = os.environ.get(
    "HDC",
    r"D:\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe",
)


def main() -> int:
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit("usage: hdc_tee.py <logfile> [--append] <hdc args...>")
    logfile, rest = args[0], args[1:]
    mode = "wb"
    if rest and rest[0] == "--append":
        mode = "ab"
        rest = rest[1:]
    proc = subprocess.Popen([HDC, *rest], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    with open(logfile, mode) as f:
        while True:
            chunk = proc.stdout.read(8192)
            if not chunk:
                break
            f.write(chunk)
            f.flush()
            try:
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
            except Exception:
                pass
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
