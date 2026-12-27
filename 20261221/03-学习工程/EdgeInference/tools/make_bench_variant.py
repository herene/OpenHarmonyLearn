#!/usr/bin/env python3
"""Create a bench.sh variant with a different `writing` prompt.

Usage: python tools/make_bench_variant.py SRC DST WRITING_FILE
The writing text is single-quoted for /bin/sh (embedded single quotes are escaped).
"""
import re
import sys
from pathlib import Path


def main() -> None:
    src, dst, writing_file = sys.argv[1:4]
    text = Path(src).read_text(encoding="utf-8")
    writing = Path(writing_file).read_text(encoding="utf-8").strip()
    if "\n" in writing:
        raise SystemExit("writing must be a single line")
    quoted = writing.replace("'", "'\\''")
    new_text, n = re.subn(
        r"^writing='[^\n]*'\n",
        lambda m: "writing='" + quoted + "'\n",
        text,
        count=1,
        flags=re.M,
    )
    if n != 1:
        raise SystemExit("writing= line not found exactly once")
    Path(dst).write_text(new_text, encoding="utf-8", newline="\n")
    print(f"wrote {dst} with writing={writing}")


if __name__ == "__main__":
    main()
