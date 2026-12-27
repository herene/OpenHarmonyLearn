#!/usr/bin/env python3
"""Stage 3 调度 Profile CSV 导出工具：从 timing.jsonl 生成结构化 CSV，供 DSH 可视化分析。

输出（保存在日志目录，并自动刷新工作区最新副本 artifacts/stage3-profile/latest_*.csv）：
  - profile_steps.csv    每步耗时、重叠与位姿漂移汇总
  - profile_timeline.csv 机体/NPU/重叠时间轴区间明细
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STEP_FIELDS = (
    'run_id', 'policy', 'task_id', 'step',
    'move_s', 'settle_s', 'wait_s', 'npu_s',
    'overlap_s', 'settle_overlap_s', 'obs_exec_drift_m', 'anchor_pose',
)
TIMELINE_FIELDS = (
    'run_id', 'policy', 'task_id', 'lane', 'kind', 'step',
    'start_s', 'end_s', 'duration_s',
)


def _safe_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).is_file() else {}
    except (OSError, ValueError):
        return {}


def _overlap_segments(a_list, b_list, eps=0.02):
    segs = []
    for a0, a1 in a_list:
        for b0, b1 in b_list:
            lo, hi = max(a0, b0), min(a1, b1)
            if hi - lo >= eps:
                segs.append((lo, hi))
    return segs


def _overlap_total(a_list, b_list):
    return sum(hi - lo for lo, hi in _overlap_segments(a_list, b_list, eps=0.0))


def find_latest_run(root=ROOT):
    """Find the most recently modified run directory containing timing.jsonl."""
    candidates = []
    for base in (root / 'artifacts/robopi-stage3/collected', root / 'artifacts/stage3-runtime'):
        if base.is_dir():
            for timing in base.rglob('timing.jsonl'):
                if timing.is_file() and timing.stat().st_size > 0:
                    candidates.append(timing.parent)
    if not candidates:
        raise FileNotFoundError('未找到包含 timing.jsonl 的 Stage 3 日志目录；请先运行 stage3/collect.py')
    return max(candidates, key=lambda p: (p / 'timing.jsonl').stat().st_mtime)


def parse_profile(run_dir):
    """Parse timing.jsonl into step summary rows and timeline interval rows."""
    run_dir = Path(run_dir)
    timing_path = run_dir / 'timing.jsonl'
    if not timing_path.is_file():
        raise FileNotFoundError(f'缺少 timing.jsonl：{timing_path}')

    events = [json.loads(line) for line in timing_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if not events:
        raise ValueError(f'timing.jsonl 为空：{timing_path}')
    events.sort(key=lambda e: e.get('wall_elapsed_s', 0.0))

    ctrl = _safe_json(run_dir / 'control.json')
    rep = _safe_json(run_dir / 'report.json')
    task = _safe_json(run_dir / 'task.json')
    run_id = (rep.get('run_id') or ctrl.get('run_id') or
              ((run_dir / 'run-id').read_text().strip() if (run_dir / 'run-id').is_file() else run_dir.name))
    policy = ((ctrl.get('program') or {}).get('flight_policy') or ctrl.get('flight_policy') or 'unknown')
    task_id = task.get('task_index', '')

    t_start = events[0]['wall_elapsed_s']
    t_end = events[-1]['wall_elapsed_s']

    vehicle_segs = []
    cur_state = cur_t = None
    cur_step = 0
    for ev in events:
        t = ev['wall_elapsed_s']
        kind = ev['event']
        step = ev.get('step', cur_step)
        if kind == 'arrival_stability':
            if cur_state is not None and t > cur_t:
                vehicle_segs.append(dict(kind=cur_state, start=cur_t, end=t, step=cur_step))
            cur_state = 'move' if not ev.get('arrived') else ('settle' if not ev.get('stable') else 'wait')
            cur_t, cur_step = t, step
        elif kind == 'execute':
            if cur_state is not None and t > cur_t:
                vehicle_segs.append(dict(kind=cur_state, start=cur_t, end=t, step=cur_step))
            cur_state, cur_t, cur_step = 'move', t, step + 1
    if cur_state is not None and t_end > cur_t:
        vehicle_segs.append(dict(kind=cur_state, start=cur_t, end=t_end, step=cur_step))

    req_by_id = {}
    npu_segs = []
    exec_info = {}
    for ev in events:
        kind = ev['event']
        t = ev['wall_elapsed_s']
        if kind == 'request':
            req_by_id[ev['request_id']] = (t, ev.get('step', 0))
        elif kind == 'response_arrived':
            rid = ev['request_id']
            if rid in req_by_id:
                t0, step = req_by_id.pop(rid)
                if t >= t0:
                    npu_segs.append(dict(kind='infer', start=t0, end=t, step=step))
        elif kind == 'execute':
            obs_p = (ev.get('observation_pose') or {}).get('local_ned')
            exec_p = (ev.get('execution_pose') or {}).get('local_ned')
            goal_p = ((ev.get('goal') or {}).get('pose') or {}).get('local_ned')
            drift_m = math.dist(obs_p, exec_p) if (obs_p and exec_p) else 0.0
            if goal_p and obs_p and exec_p:
                if math.dist(goal_p, obs_p) <= 1e-6 and math.dist(goal_p, exec_p) > 1e-6:
                    anchor = 'observation_pose'
                elif math.dist(goal_p, exec_p) <= 1e-6 and math.dist(goal_p, obs_p) > 1e-6:
                    anchor = 'current_pose'
                else:
                    anchor = 'observation_pose' if policy == 'async_fly' else 'current_pose'
            else:
                anchor = 'observation_pose' if policy == 'async_fly' else 'current_pose'
            exec_info[ev.get('step', 0)] = (drift_m, anchor)

    for seg in vehicle_segs:
        seg['start'] -= t_start
        seg['end'] -= t_start
    for seg in npu_segs:
        seg['start'] -= t_start
        seg['end'] -= t_start

    move_settle = [(s['start'], s['end']) for s in vehicle_segs if s['kind'] in ('move', 'settle')]
    npu_intervals = [(s['start'], s['end']) for s in npu_segs]
    overlap_segs = _overlap_segments(move_settle, npu_intervals)

    timeline_rows = []
    for seg in vehicle_segs:
        timeline_rows.append(dict(
            run_id=run_id, policy=policy, task_id=task_id, lane='vehicle', kind=seg['kind'],
            step=seg['step'], start_s=round(seg['start'], 4), end_s=round(seg['end'], 4),
            duration_s=round(seg['end'] - seg['start'], 4),
        ))
    for seg in npu_segs:
        timeline_rows.append(dict(
            run_id=run_id, policy=policy, task_id=task_id, lane='npu', kind='infer',
            step=seg['step'], start_s=round(seg['start'], 4), end_s=round(seg['end'], 4),
            duration_s=round(seg['end'] - seg['start'], 4),
        ))
    for a, b in overlap_segs:
        timeline_rows.append(dict(
            run_id=run_id, policy=policy, task_id=task_id, lane='overlap', kind='overlap',
            step='', start_s=round(a, 4), end_s=round(b, 4), duration_s=round(b - a, 4),
        ))

    all_steps = sorted({s['step'] for s in vehicle_segs} | {s['step'] for s in npu_segs} | set(exec_info))
    step_rows = []
    for st in all_steps:
        m_i = [(s['start'], s['end']) for s in vehicle_segs if s['step'] == st and s['kind'] == 'move']
        s_i = [(s['start'], s['end']) for s in vehicle_segs if s['step'] == st and s['kind'] == 'settle']
        w_i = [(s['start'], s['end']) for s in vehicle_segs if s['step'] == st and s['kind'] == 'wait']
        n_i = [(s['start'], s['end']) for s in npu_segs if s['step'] == st]
        if not (m_i or s_i or w_i or n_i):
            continue
        drift_m, anchor = exec_info.get(st, ('', ''))
        step_rows.append(dict(
            run_id=run_id, policy=policy, task_id=task_id, step=st,
            move_s=round(sum(b - a for a, b in m_i), 4),
            settle_s=round(sum(b - a for a, b in s_i), 4),
            wait_s=round(sum(b - a for a, b in w_i), 4),
            npu_s=round(sum(b - a for a, b in n_i), 4),
            overlap_s=round(_overlap_total(m_i + s_i, n_i), 4),
            settle_overlap_s=round(_overlap_total(s_i, n_i), 4),
            obs_exec_drift_m=round(drift_m, 4) if isinstance(drift_m, (int, float)) else '',
            anchor_pose=anchor,
        ))

    return step_rows, timeline_rows


def _write_csv(path, fieldnames, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_profile_csv(run_dir, update_latest=True):
    """Export profile_steps.csv & profile_timeline.csv to run_dir and optionally latest_*.csv."""
    run_dir = Path(run_dir)
    step_rows, timeline_rows = parse_profile(run_dir)
    steps_path = run_dir / 'profile_steps.csv'
    timeline_path = run_dir / 'profile_timeline.csv'
    _write_csv(steps_path, STEP_FIELDS, step_rows)
    _write_csv(timeline_path, TIMELINE_FIELDS, timeline_rows)
    latest_steps = latest_timeline = None
    if update_latest:
        latest_dir = ROOT / 'artifacts/stage3-profile'
        latest_steps = latest_dir / 'latest_steps.csv'
        latest_timeline = latest_dir / 'latest_timeline.csv'
        _write_csv(latest_steps, STEP_FIELDS, step_rows)
        _write_csv(latest_timeline, TIMELINE_FIELDS, timeline_rows)
    return dict(
        steps_csv=steps_path,
        timeline_csv=timeline_path,
        latest_steps_csv=latest_steps,
        latest_timeline_csv=latest_timeline,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', nargs='?', type=Path, help='日志目录（省略时自动取最新一次）')
    args = parser.parse_args(argv)
    target = args.run_dir or find_latest_run()
    result = export_profile_csv(target, update_latest=True)
    print(f"已导出步骤汇总 CSV：{result['steps_csv']}")
    print(f"已导出时间轴明细 CSV：{result['timeline_csv']}")
    print(f"最新工作区快捷路径：{result['latest_steps_csv']} · {result['latest_timeline_csv']}")


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f'Profile CSV 导出失败：{exc}')
