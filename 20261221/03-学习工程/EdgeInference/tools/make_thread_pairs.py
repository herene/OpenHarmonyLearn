#!/usr/bin/env python3
"""Generate the four step-08 thread-pair scripts from the archived original bench.sh."""
from pathlib import Path

BASE = Path("bench_original.sh").read_text(encoding="utf-8")
OLD = '-t "$threads" -tb "$threads"'
assert BASE.count(OLD) == 1
for t, tb in [(2, 2), (2, 4), (4, 2), (4, 4)]:
    name = f"decode{t}-prefill{tb}.sh"
    text = BASE.replace(OLD, f"-t {t} -tb {tb}")
    Path(name).write_text(text, encoding="utf-8", newline="\n")
    print("wrote", name)
