#!/usr/bin/env python3
"""up 启动通用仿真，板端 start 匹配算法，task-start 选择航点，reset 恢复起点，down 关闭环境。"""
import argparse
import shlex
import subprocess

from common import STAGE2_CLIENT, connection, entry, read_env, student_id, workspace_command


REMOTE = STAGE2_CLIENT + r'''payload=dict(user=user,action=os.environ['UAV_STAGE2_ACTION'],
 force=os.environ.get('UAV_STAGE2_FORCE')=='1',
 dry_run=os.environ.get('UAV_STAGE2_DRY_RUN')=='1')
if payload['action']=='task-start':
 payload['waypoints']=os.environ.get('UAV_STAGE2_WAYPOINTS') or 'preset'
result=submit(payload)
event=result.get('preset_complete')
if payload['action']=='task-start' and event:
 backend=event['backend']
 print(f"{backend.upper()} 已到达管理员预设终点，已落地上锁。本轮日志编号 {event['run']}",flush=True)
 print("正在自动复位。",flush=True)
 try:
  submit(dict(user=user,action='reset',completed_run=event['run']))
 except (SystemExit,OSError,ValueError) as exc:
  raise SystemExit('本轮飞行已完成，未确认自动复位成功。请用 stage2.py status 核对环境。') from exc
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=(
        'up', 'status', 'land', 'down', 'reset', 'task-start', 'task-status'))
    parser.add_argument('--waypoints', choices=('preset', 'rviz'), help='task-start 选择预设航点（默认）或 RViz 自选终点')
    parser.add_argument('--force', action='store_true', help='down only: force recovery')
    parser.add_argument('--dry-run', action='store_true', help='up/reset only')
    args = parser.parse_args(argv)
    if args.waypoints and args.action != 'task-start':
        parser.error('--waypoints 仅用于 task-start')
    if args.force and args.action != 'down':
        parser.error('--force is only valid with down')
    if args.dry_run and args.action not in ('up', 'reset'):
        parser.error('--dry-run is only valid with up/reset')
    env = read_env()
    user = student_id(env)
    options, target = connection(env=env)
    remote_env = (
        'UAV_EXPECT_USER=' + shlex.quote(user)
        + ' UAV_STAGE2_ACTION=' + shlex.quote(args.action)
        + ' UAV_STAGE2_WAYPOINTS=' + shlex.quote(args.waypoints or '')
        + ' UAV_STAGE2_FORCE=' + ('1' if args.force else '0')
        + ' UAV_STAGE2_DRY_RUN=' + ('1' if args.dry_run else '0')
        + ' '
    )
    command = workspace_command(remote_env + 'python3 -c ' + shlex.quote(REMOTE), env=env)
    return subprocess.call(['ssh', *options, target, command])


if __name__ == '__main__':
    raise SystemExit(entry(main))
