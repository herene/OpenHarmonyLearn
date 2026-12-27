#!/usr/bin/env python3
"""Combine every summarize.py CSV with a per-round quality verdict.

Output: results_summary.csv (one row per log/config/task, median metrics + good rounds).
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_logs as al  # noqa: E402

GOOD_ORIG = (
    "A USB cable that can charge a device may fail to connect a development board for debugging "
    "due to several reasons. First, the cable may not be properly inserted into the board or the port, "
    "leading to a poor signal connection. Second, the cable could be damaged or worn, preventing it from "
    "delivering the necessary power. Lastly, the board might be using a different USB port or protocol than "
    "the one the cable is designed for, resulting in a mismatch in signal transmission. [end of text]"
)
GOOD_REV = (
    "The USB cable may lack data lines, so try another data cable, plug directly into the computer "
    "instead of a hub, and check that the board is detected. [end of text]"
)

# order used in the report
CSV_ORDER = [
    "tasks.csv", "threads.csv", "budget.csv", "revised.csv",
    "filter.csv", "filter_v1.csv", "filter_v2_naive.csv", "filter_v2_context.csv",
    "decode2-prefill2.csv", "decode2-prefill4.csv", "decode4-prefill2.csv", "decode4-prefill4.csv",
    "rev-decode4-prefill4.csv", "rev-decode4-prefill2.csv", "rev-decode2-prefill4.csv", "rev-decode2-prefill2.csv",
]
EXPERIMENT = {
    "tasks.csv": "04-baseline", "threads.csv": "05-threads", "budget.csv": "06-budget-original",
    "revised.csv": "06-budget-revised", "filter.csv": "07-filter-original",
    "filter_v1.csv": "07-filter-v1-B207", "filter_v2_naive.csv": "07-filter-v2-naive",
    "filter_v2_context.csv": "07-filter-v2-context",
    "decode2-prefill2.csv": "08-pairs-first", "decode2-prefill4.csv": "08-pairs-first",
    "decode4-prefill2.csv": "08-pairs-first", "decode4-prefill4.csv": "08-pairs-first",
    "rev-decode4-prefill4.csv": "08-pairs-reverse", "rev-decode4-prefill2.csv": "08-pairs-reverse",
    "rev-decode2-prefill4.csv": "08-pairs-reverse", "rev-decode2-prefill2.csv": "08-pairs-reverse",
}


def expected_kind(log: str, label: str, task: str):
    """Return expected answer kind for this measured task label."""
    if task in ("extract-short", "extract-long"):
        if log in ("filter_v1.log",):
            return "room", "B207 [end of text]"
        if log in ("filter_v2_naive.log", "filter_v2_context.log"):
            return "room", "D402 [end of text]"
        return "room", "C305 [end of text]"
    if task == "translate":
        return "translate", None
    # generate-style rows
    if log == "revised.log" or log.startswith("filter"):
        return "revised-generate", ("n24" if label.endswith("-n24") else "n48/96")
    return "orig-generate", label


def verdict(log: str, label: str, task: str, answer: str) -> str:
    a = answer.strip()
    kind, exp = expected_kind(log, label, task)
    if kind == "room":
        return "正确" if a == exp else "错误"
    if kind == "translate":
        ok = ("六点" in a and "五点" in a and "前台" in a and a.endswith("[end of text]"))
        return "正确" if ok else "退化"
    if kind == "orig-generate":
        if a == GOOD_ORIG:
            return "完整(原答案)"
        if a and GOOD_ORIG.startswith(a.replace(" [end of text]", "").rstrip()) and len(a) < 480:
            return "截断"
        return "退化"
    if kind == "revised-generate":
        if a == GOOD_REV:
            return "4/4完整"
        if exp == "n24" and GOOD_REV.startswith(a.rstrip()):
            return "截断(缺检查3)"
        return "退化"
    return "?"


out_rows = []
for csv_name in CSV_ORDER:
    base = csv_name[:-4]
    log = base + ".log"
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    per = {}
    for rnd, task, block in al.parse_sections(text):
        if rnd == 0:
            continue
        d = al.parse_block(block)
        per.setdefault(task, []).append((rnd, d.get("answer", "")))
    with open(csv_name, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            task = r["task"]
            verdicts = [verdict(log, task, task, ans) for _, ans in per.get(task, [])]
            good = sum(v in ("正确", "完整(原答案)", "4/4完整") for v in verdicts)
            out_rows.append({
                "experiment": EXPERIMENT[csv_name],
                "config": base,
                "log": log,
                "task_or_config": task,
                "input_tokens": r["input_tokens"],
                "prefill_ms": r["prefill_ms"],
                "prefill_tps": r["prefill_tps"],
                "runs": r["runs"],
                "decode_ms": r["decode_ms"],
                "decode_tps": r["decode_tps"],
                "compute_ms": r["compute_ms"],
                "decode_min": r["decode_min"],
                "decode_max": r["decode_max"],
                "good_rounds": f"{good}/3",
                "per_round_verdict": ",".join(verdicts),
            })

cols = list(out_rows[0].keys())
with open("results_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(out_rows)
print("wrote results_summary.csv rows=", len(out_rows))
for r in out_rows:
    print(r["experiment"], r["config"], r["task_or_config"], r["input_tokens"], r["prefill_ms"], r["runs"], r["decode_ms"], r["compute_ms"], r["good_rounds"], r["per_round_verdict"])
