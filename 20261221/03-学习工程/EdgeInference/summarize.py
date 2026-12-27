"""Summarize the three measured rounds of bench.sh."""
import re
import sys
from pathlib import Path
from statistics import median

log = Path(sys.argv[1]).read_text(errors="replace")
if "BOARD_BENCH_DONE" not in log:
    sys.exit("日志未完成，请检查板端错误。")
parts = re.split(r"=== round=(\d+) task=([\w-]+) ===", log)
data = {}
for i in range(1, len(parts), 3):
    r, task, block = parts[i:i+3]
    if r == "0":
        continue
    row = []
    for label in ("prompt eval", "eval"):
        m = re.search(r"(?:^|:)\s*" + label + r" time\s*=\s*([\d.]+) ms /\s*(\d+) (?:tokens?|runs?)\s*\([^\n,]+,\s*([\d.]+) tokens per second", block, re.M)
        if not m:
            sys.exit(f"{task} 第 {r} 轮缺少 {label} 统计")
        ms, count, rate = map(float, m.groups())
        row.extend([count, ms, rate])
    row.append(row[1] + row[4])
    group = data.setdefault(task, {})
    if r in group:
        sys.exit("存在重复轮次，请每次单独保存日志。")
    group[r] = row
if set(data) not in ({"extract-short","extract-long","translate","generate"},
                     {"t1-n96","t2-n96","t4-n96"}, {"t2-n24","t2-n48","t2-n96"}):
    sys.exit("任务不完整，请检查日志。")
print("task,input_tokens,prefill_ms,prefill_tps,runs,decode_ms,decode_tps,compute_ms,decode_min,decode_max")
for task, rounds in data.items():
    if set(rounds) != {"1","2","3"}:
        sys.exit(f"{task} 缺少轮次")
    cols = list(zip(*rounds.values()))
    values = [median(c) for c in cols] + [min(cols[5]), max(cols[5])]
    print(task, *[round(v, 2) for v in values], sep=",")
