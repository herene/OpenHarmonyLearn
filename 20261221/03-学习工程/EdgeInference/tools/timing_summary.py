#!/usr/bin/env python3
"""Summarize timing/timings.csv (three alternating measured rounds per scheme)."""
import csv
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_logs as al  # noqa: E402

rows = list(csv.DictReader(open("timing/timings.csv", encoding="utf-8-sig")))
schemes = ["long_baseline", "long_candidate", "short_baseline", "short_candidate"]
agg = {}
for scheme in schemes:
    rs = [r for r in rows if r["scheme"] == scheme and r["phase"].startswith("round")]
    ds = []
    for r in rs:
        d = al.parse_block(Path(r["log"].replace("\\", "/")).read_text(encoding="utf-8", errors="replace"))
        pre = float(d["prefill_ms"]); dec = float(d["decode_ms"]); load = float(d["load_ms"])
        ds.append({
            "el": float(r["elapsed_s"]), "pre": pre, "dec": dec, "two": pre + dec,
            "load": load, "runs": int(d["runs"]), "inp": int(d["input_tokens"]),
            "pre_tps": int(d["input_tokens"]) / (pre / 1000), "dec_tps": int(d["runs"]) / (dec / 1000),
            "residual": float(r["elapsed_s"]) - load / 1000 - (pre + dec) / 1000,
        })
    agg[scheme] = ds

out_cols = ["scheme", "n", "elapsed_s_median", "elapsed_s_min", "elapsed_s_max", "prefill_ms_median",
            "prefill_tps_median", "input_tokens", "runs", "decode_ms_median", "decode_tps_median",
            "two_stage_ms_median", "load_ms_median", "residual_s_median"]
lines = []
for scheme in schemes:
    ds = agg[scheme]
    m = lambda k: st.median(x[k] for x in ds)
    lines.append({
        "scheme": scheme, "n": len(ds), "elapsed_s_median": round(m("el"), 3),
        "elapsed_s_min": round(min(x["el"] for x in ds), 3), "elapsed_s_max": round(max(x["el"] for x in ds), 3),
        "prefill_ms_median": round(m("pre"), 2), "prefill_tps_median": round(m("pre_tps"), 2),
        "input_tokens": int(m("inp")), "runs": int(m("runs")), "decode_ms_median": round(m("dec"), 2),
        "decode_tps_median": round(m("dec_tps"), 2), "two_stage_ms_median": round(m("two"), 2),
        "load_ms_median": round(m("load"), 2), "residual_s_median": round(m("residual"), 3),
    })
with open("timing/summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=out_cols)
    w.writeheader(); w.writerows(lines)
print(open("timing/summary.csv", encoding="utf-8").read())
for base, cand in [("long_baseline", "long_candidate"), ("short_baseline", "short_candidate")]:
    for k in ("el", "two", "pre", "dec"):
        b = st.median(x[k] for x in agg[base]); c = st.median(x[k] for x in agg[cand])
        print(f"{base}->{cand} {k}: {b:.3f}->{c:.3f} speedup={b/c:.4f} change={(c/b-1)*100:+.2f}%")
