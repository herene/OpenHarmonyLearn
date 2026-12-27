#!/usr/bin/env python3
"""Generate filter.sh and its variants from the archived original bench.sh."""
import re
from pathlib import Path

# Copy the current bench.sh (with the revised writing prompt from step 06),
# as the lab says to copy bench.sh for filter.sh.  The extract tasks and
# thread settings are identical to the archived original.
BASE = Path("bench.sh").read_text(encoding="utf-8")
OLD_RUN = '  run_task extract-short "$extract_question Record: $short_record"\n'
assert BASE.count(OLD_RUN) == 1

m = re.search(r"^long_record='(.*)'\n", BASE, re.M)
assert m
ORIG_LONG = m.group(1)


def write_variant(dst, rule, long_record=None):
    text = BASE
    if long_record is not None:
        assert "\n" not in long_record and "'" not in long_record
        text, n = re.subn(
            r"^long_record='[^\n]*'\n",
            lambda _m: "long_record='" + long_record + "'\n",
            text,
            count=1,
            flags=re.M,
        )
        assert n == 1
    # This board has sed and grep but no tr/awk.  The README uses `tr '.' '\n'`;
    # toybox sed's \n replacement is the equivalent sentence splitter here.
    snippet = (
        r"""  selected=$(printf '%s\n' "$long_record" | sed 's/\./\n/g' | """
        + rule
        + ")\n"
        + '  run_task extract-short "$extract_question Record: $selected"\n'
    )
    text = text.replace(OLD_RUN, snippet)
    Path(dst).write_text(text, encoding="utf-8", newline="\n")
    print("wrote", dst, "rule=", rule, "long_record_changed=", long_record is not None)


# 07 original: only the extract-short input is replaced by the filtered sentence.
write_variant("filter.sh", "grep -i 'board demo'")

# Variant 1: target sentence moved to the front, room changed to B207.
target = "The board demo is in room C305."
assert ORIG_LONG.count(target) == 1
rest = ORIG_LONG.replace(target + " ", "")
assert "A210" in rest and "B104" in rest
v1_long = "The board demo is in room B207. " + rest
write_variant("filter_v1_position_b207.sh", "grep -i 'board demo'", v1_long)

# Variant 2: the target is rewritten as two sentences; naive rule keeps only the
# sentence containing the keyword, which no longer contains the room.
old = "The board demo is in room C305."
new = "The board demo has moved. It is now in room D402."
assert ORIG_LONG.count(old) == 1
v2_long = ORIG_LONG.replace(old, new)
write_variant("filter_v2_naive.sh", "grep -i 'board demo'", v2_long)

# Variant 2 fix: keep one following sentence as context.
write_variant("filter_v2_context.sh", "grep -i -A1 'board demo'", v2_long)
