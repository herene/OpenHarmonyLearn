#!/usr/bin/env python3
"""Create rewritten-record variants of the hardened long-notice candidate."""
import re
from pathlib import Path

base = Path("timed_long_candidate_robust.sh").read_text(encoding="utf-8")
orig = re.search(r"^long_record='(.*)'$", base, re.M).group(1)
target = "The board demo is in room C305."
rest = orig.replace(target + " ", "")
v1 = "The board demo is in room B207. " + rest
v2 = orig.replace(target, "The board demo has moved. It is now in room D402.")
for name, lr in [("timed_long_robust_v1_b207.sh", v1), ("timed_long_robust_v2_d402.sh", v2)]:
    text = base.replace("long_record='" + orig + "'", "long_record='" + lr + "'")
    Path(name).write_text(text, encoding="utf-8", newline="\n")
    print("wrote", name)
