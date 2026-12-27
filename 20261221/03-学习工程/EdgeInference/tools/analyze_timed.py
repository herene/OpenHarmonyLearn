#!/usr/bin/env python3
"""Print one summary row per single-request (timed) log."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_logs as al  # noqa: E402

for path in sys.argv[1:]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    d = al.parse_block(text)
    ans = d.get("answer", "").replace("\n", " / ")
    print(
        f"{Path(path).name}\tthreads={d.get('threads')}/{d.get('batch_threads')}\tn={d.get('n_predict')}"
        f"\tin={d.get('input_tokens')}\tpre={d.get('prefill_ms')}\truns={d.get('runs')}"
        f"\tdec={d.get('decode_ms')}\tload={d.get('load_ms')}\ttotal={d.get('total_ms')}\tans={ans}"
    )
