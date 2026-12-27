#!/usr/bin/env python3
"""Generate the step-09 single-request scripts used for whole-request timing."""
import re
from pathlib import Path

orig = Path("bench_original.sh").read_text(encoding="utf-8")
rev = Path("bench.sh").read_text(encoding="utf-8")

long_record = re.search(r"^long_record='(.*)'$", orig, re.M).group(1)
extract_q = re.search(r"^extract_question='(.*)'$", orig, re.M).group(1)
writing_orig = re.search(r"^writing='(.*)'$", orig, re.M).group(1)
writing_rev = re.search(r"^writing='(.*)'$", rev, re.M).group(1)

TEMPLATE = r"""#!/bin/sh
# Step 09 single-request script: __DESC__
cd /data/local/tmp/llama_model || exit 1
__SETUP__
prompt=$(printf '<|im_start|>user\n%s<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n' "$question")
./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
  -p "$prompt" -c 512 -n __LIMIT__ __THREADS__ -ngl 0 --temp 0
"""

LONG_BASE_SETUP = (
    "long_record='" + long_record + "'\n"
    "extract_question='" + extract_q + "'\n"
    'question="$extract_question Record: $long_record"'
)

LONG_FILTER_SETUP = (
    "long_record='" + long_record + "'\n"
    "extract_question='" + extract_q + "'\n"
    "selected=$(printf '%s\\n' \"$long_record\" | sed 's/\\./\\n/g' | grep -i -A1 'board demo')\n"
    'question="$extract_question Record: $selected"'
)

LONG_SIMPLE_SETUP = (
    "long_record='" + long_record + "'\n"
    "extract_question='" + extract_q + "'\n"
    "selected=$(printf '%s\\n' \"$long_record\" | sed 's/\\./\\n/g' | grep -i 'board demo')\n"
    'question="$extract_question Record: $selected"'
)

SHORT_ORIG_SETUP = "writing='" + writing_orig + "'\n" + 'question="$writing"'
SHORT_REV_SETUP = "writing='" + writing_rev + "'\n" + 'question="$writing"'


def make(dst, desc, setup, limit, t, tb, threads_override=None):
    text = (
        TEMPLATE.replace("__DESC__", desc)
        .replace("__SETUP__", setup)
        .replace("__LIMIT__", str(limit))
        .replace("__THREADS__", threads_override or f"-t {t} -tb {tb}")
    )
    Path(dst).write_text(text, encoding="utf-8", newline="\n")
    print("wrote", dst, f"n={limit} threads={threads_override or f'-t {t} -tb {tb}'}")


# Hardened final long-notice candidate: use the fast tb=4 path only when the
# filtered sentence itself contains a room code; otherwise keep the adjacent
# sentence as context and fall back to the full record on tb=2 for safety.
LONG_ROBUST_SETUP = (
    "long_record='" + long_record + "'\n"
    "extract_question='" + extract_q + "'\n"
    "selected=$(printf '%s\\n' \"$long_record\" | sed 's/\\./\\n/g' | grep -i 'board demo')\n"
    "if printf '%s\\n' \"$selected\" | grep -q 'room [A-Z][0-9][0-9][0-9]'; then\n"
    "  threads='-t 2 -tb 4'\n"
    "else\n"
    "  selected=$(printf '%s\\n' \"$long_record\" | sed 's/\\./\\n/g' | grep -i -A1 'board demo')\n"
    "  threads='-t 2 -tb 2'\n"
    "  if ! printf '%s\\n' \"$selected\" | grep -q 'room [A-Z][0-9][0-9][0-9]'; then\n"
    "    selected=$long_record\n"
    "  fi\n"
    "fi\n"
    'question="$extract_question Record: $selected"'
)
make(
    "timed_long_candidate_robust.sh",
    "hardened long-notice candidate (fast tb4 when the snippet has a room code; context/full fallback on 2/2)",
    LONG_ROBUST_SETUP,
    96,
    2,
    4,
    threads_override="$threads",
)


make("timed_long_baseline.sh", "long-notice baseline (unfiltered, 2/2, n=96)", LONG_BASE_SETUP, 96, 2, 2)
make("timed_long_candidate.sh", "long-notice candidate (context filter, 2/2, n=96)", LONG_FILTER_SETUP, 96, 2, 2)
make("timed_long_candidate_tb4.sh", "long-notice trial (context filter, 2/4, n=96)", LONG_FILTER_SETUP, 96, 2, 4)
make("timed_long_candidate_simple.sh", "long-notice candidate (README filter, 2/2, n=96)", LONG_SIMPLE_SETUP, 96, 2, 2)
make("timed_long_candidate_simple_tb4.sh", "long-notice trial (README filter, 2/4, n=96)", LONG_SIMPLE_SETUP, 96, 2, 4)

make("timed_short_baseline.sh", "short-essay baseline (original writing, 2/2, n=96)", SHORT_ORIG_SETUP, 96, 2, 2)
make("timed_short_candidate.sh", "short-essay candidate (revised writing, 2/2, n=48)", SHORT_REV_SETUP, 48, 2, 2)
make("timed_short_candidate_t4.sh", "short-essay trial (revised writing, 4/2, n=48)", SHORT_REV_SETUP, 48, 4, 2)
make("timed_short_candidate_tb4.sh", "short-essay trial (revised writing, 2/4, n=48)", SHORT_REV_SETUP, 48, 2, 4)
make("timed_short_candidate_t4tb4.sh", "short-essay trial (revised writing, 4/4, n=48)", SHORT_REV_SETUP, 48, 4, 4)
