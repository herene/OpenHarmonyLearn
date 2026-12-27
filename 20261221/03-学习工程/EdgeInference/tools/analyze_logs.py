#!/usr/bin/env python3
"""Parse llama-completion bench logs into per-round rows (TSV) for analysis.

Usage: python tools/analyze_logs.py log1 [log2 ...]
Prints one tab-separated row per measured round (round >= 1) with settings,
timings, and the visible answer text (newlines escaped as \\n).
"""
import re
import sys
from pathlib import Path

SECTION = re.compile(r"^=== round=(\d+) task=([\w-]+) ===\s*$", re.M)


def parse_sections(text: str):
    text = text.replace("\r\n", "\n")
    matches = list(SECTION.finditer(text))
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        yield int(m.group(1)), m.group(2), text[start:end]


def parse_block(block: str):
    out = {}
    m = re.search(r"system_info: n_threads = (\d+) \(n_threads_batch = (\d+)\) / (\d+)", block)
    if m:
        out["threads"], out["batch_threads"], out["cpu_cores"] = m.groups()
    m = re.search(r"generate: n_ctx = (\d+), n_batch = (\d+), n_predict = (\d+)", block)
    if m:
        out["n_ctx"], out["n_batch"], out["n_predict"] = m.groups()
    m = re.search(
        r"common_perf_print:\s+prompt eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens\s*\([^\n,]+,\s*([\d.]+) tokens per second",
        block,
    )
    if m:
        out["prefill_ms"], out["input_tokens"], out["prefill_tps"] = m.groups()
    m = re.search(
        r"common_perf_print:\s+eval time\s*=\s*([\d.]+) ms /\s*(\d+) runs\s*\([^\n,]+,\s*([\d.]+) tokens per second",
        block,
    )
    if m:
        out["decode_ms"], out["runs"], out["decode_tps"] = m.groups()
    m = re.search(r"^\s*[\d.]+ I common_perf_print:\s+load time\s*=\s*([\d.]+) ms", block, re.M)
    if m:
        out["load_ms"] = m.group(1)
    m = re.search(r"^\s*[\d.]+ I common_perf_print:\s+total time\s*=\s*([\d.]+) ms", block, re.M)
    if m:
        out["total_ms"] = m.group(1)
    # Visible answer: text between the timestamped blank log line after `generate:`
    # and the `common_perf_print` summary block.
    marker = "n_keep = "
    pos = block.find(marker)
    answer = ""
    if pos != -1:
        after = block[pos:].split("\n", 1)
        rest = after[1] if len(after) > 1 else ""
        # Drop the trailing timestamp line ("0.03.345.575 I ")
        rest = rest.split("\n", 1)[1] if "\n" in rest else ""
        endm = re.search(r"^\s*[\d.]+ I common_perf_print:\s+sampling time", rest, re.M)
        if endm:
            answer = rest[: endm.start()].strip()
        else:
            answer = rest.strip()
    out["answer"] = answer.replace("\n", "\\n")
    return out


def main():
    cols = [
        "log", "round", "task", "threads", "batch_threads", "n_ctx", "n_predict",
        "input_tokens", "prefill_ms", "prefill_tps", "runs", "decode_ms", "decode_tps",
        "load_ms", "total_ms", "answer",
    ]
    print("\t".join(cols))
    for path in sys.argv[1:]:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for rnd, task, block in parse_sections(text):
            if rnd == 0:
                continue
            d = parse_block(block)
            d["log"] = Path(path).name
            d["round"] = rnd
            d["task"] = task
            print("\t".join(str(d.get(c, "")) for c in cols))


if __name__ == "__main__":
    main()
