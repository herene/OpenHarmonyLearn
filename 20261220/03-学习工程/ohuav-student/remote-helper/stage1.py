#!/usr/bin/env python3
"""Laptop Stage 1 entry: call the administrator control proxy through the student SSH account."""
import argparse
import shlex
import subprocess

from common import connection, entry, read_env, student_id, workspace_command


REMOTE = r'''import json,os,pwd,sys,urllib.error,urllib.request
user=pwd.getpwuid(os.getuid()).pw_name
if user!=os.environ.get('UAV_EXPECT_USER'):
 raise SystemExit('unexpected remote account')
auth=json.loads(open('/run/uav/stage1/auth/'+user+'.json',encoding='utf-8').read())
if auth.get('user')!=user or not auth.get('token') or not auth.get('url'):
 raise SystemExit('invalid Stage 1 credential file')
body=json.dumps(dict(user=user,action=os.environ['UAV_STAGE1_ACTION'],
 force=os.environ.get('UAV_STAGE1_FORCE')=='1',
 dry_run=os.environ.get('UAV_STAGE1_DRY_RUN')=='1')).encode()
request=urllib.request.Request(auth['url'],data=body,method='POST',
 headers={'Content-Type':'application/json','Authorization':'Bearer '+auth['token']})
try:
 with urllib.request.urlopen(request,timeout=620) as response:
  payload=json.loads(response.read().decode())
except urllib.error.HTTPError as error:
  payload=json.loads(error.read().decode() or '{}')
  print(json.dumps(payload,ensure_ascii=False,indent=2))
  raise SystemExit(int(payload['returncode']) if isinstance(payload.get('returncode'),int) else 1)
if os.environ['UAV_STAGE1_ACTION']=='workspace' and payload.get('returncode')==0:
 print('请点击课程 PC 上的 Stage 1 · '+user+' 控制窗口，使用 PC 键盘。')
 raise SystemExit(0)
print(json.dumps(payload,ensure_ascii=False,indent=2))
text=(payload.get('stdout') or '')+(payload.get('stderr') or '')
if text.strip():
 print(text,end='' if text.endswith('\n') else '\n')
raise SystemExit(int(payload.get('returncode',1)))
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=(
        'up', 'status', 'land', 'down', 'race-start', 'race-status', 'race-abandon', 'qgc', 'workspace'))
    parser.add_argument('--force', action='store_true', help='down only: force recovery')
    parser.add_argument('--dry-run', action='store_true', help='up only: validate without starting')
    args = parser.parse_args(argv)
    if args.force and args.action != 'down':
        parser.error('--force is only valid with down')
    if args.dry_run and args.action != 'up':
        parser.error('--dry-run is only valid with up')
    env = read_env()
    user = student_id(env)
    options, target = connection(env=env)
    remote_env = (
        'UAV_EXPECT_USER=' + shlex.quote(user)
        + ' UAV_STAGE1_ACTION=' + shlex.quote(args.action)
        + ' UAV_STAGE1_FORCE=' + ('1' if args.force else '0')
        + ' UAV_STAGE1_DRY_RUN=' + ('1' if args.dry_run else '0')
        + ' '
    )
    command = workspace_command(remote_env + 'python3 -c ' + shlex.quote(REMOTE), env=env)
    return subprocess.call(['ssh', *options, target, command])


if __name__ == '__main__':
    raise SystemExit(entry(main))
