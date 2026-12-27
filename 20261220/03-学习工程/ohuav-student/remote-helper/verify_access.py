#!/usr/bin/env python3
"""Run the complete Stage 0 acceptance check from one student laptop."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
from enable_tcp import board_serial

from common import ACCOUNT_CHECK, ROOT, checked_connection, entry, read_env, student_id, validate_account


REMOTE = ACCOUNT_CHECK + r'''
tools={name:shutil.which(name) for name in ('python3','git','hdc')}
if not all(tools.values()):raise RuntimeError('required tool is missing')
def command(*args):
 result=subprocess.run(args,capture_output=True,text=True,timeout=20)
 output=(result.stdout+result.stderr).replace('\r','').strip()
 if result.returncode:raise RuntimeError('command failed: '+args[0])
 return output
python_version=command('python3','-V')
git_version=command('git','--version')
ros_domain=command('python3','-c','import os, rclpy, px4_msgs.msg; print(os.environ["ROS_DOMAIN_ID"])')
if not ros_domain.isdigit() or not 0<=int(ros_domain)<=232:raise RuntimeError('invalid ROS domain')
import sys
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
serial,expected,domain=sys.argv[1:]
if user!=expected or int(ros_domain)!=int(domain):
 raise RuntimeError('账号或 ROS 域与笔记本配置不一致')
hdc_version=command('hdc','-v').splitlines()[0]
auth=json.loads((pathlib.Path('/run/uav/stage1/auth')/(user+'.json')).read_text())
url=auth['url'].rsplit('/',1)[0]+'/stage0/pair'
request=Request(url,data=json.dumps(dict(user=user,serial=serial)).encode(),
                headers={'Content-Type':'application/json','Authorization':'Bearer '+auth['token']})
try:
 with build_opener(ProxyHandler({})).open(request,timeout=75) as response:
  pair=json.load(response)
except HTTPError as error:
 if error.code==409: raise RuntimeError(json.load(error)['error']) from None
 raise RuntimeError('工作站配对服务不可用，请教师核对课堂版本') from None
except (URLError,TimeoutError):
 raise RuntimeError('无法连接工作站配对服务，请联系教师') from None
print(json.dumps(dict(user=user,uid=os.getuid(),home=str(home),work=str(work),
 public_share_readonly=True,cross_home_denied=True,docker_socket_absent=True,
 tools=tools,python_version=python_version,git_version=git_version,
 ros_domain_id=int(ros_domain),rclpy=True,hdc_version=hdc_version,
 hdc_shell=True,board_workspace=True,**pair)))
'''


def validate_report(report, expected, expected_domain):
    validate_account(report, expected)
    for key in ('rclpy', 'hdc_shell', 'board_workspace'):
        if report.get(key) is not True:
            raise ValueError('Remote isolation/HDC check failed: '+key)
    tools = report.get('tools')
    if not isinstance(tools, dict) or any(not tools.get(name) for name in ('python3', 'git', 'hdc')):
        raise ValueError('Remote required tools are missing')
    if (not isinstance(report.get('python_version'), str)
            or not isinstance(report.get('git_version'), str)
            or not isinstance(report.get('hdc_version'), str)
            or not isinstance(report.get('board_python'), str)):
        raise ValueError('Remote tool version report is invalid')
    if report.get('ros_domain_id') != int(expected_domain):
        raise ValueError('Remote ROS domain differs from administrator runtime')
    if not isinstance(report.get('hdc_target'), str) or not report['hdc_target']:
        raise ValueError('Remote HDC target is missing')
    return report


def write_exclusive(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main(argv=None, *, summary=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='New local evidence JSON; existing files are refused')
    args = parser.parse_args(argv)
    env = read_env()
    user = student_id(env)
    output = args.output or ROOT / 'artifacts' / f'access-acceptance-{user}-{time.time_ns()}.json'
    serial = board_serial()
    if not serial:
        raise ValueError('缺少本人板号，请按第 0.2 节通过 USB 配板')
    options, target, _, state = checked_connection(env=env, serial=serial)
    domain = state['ros_domain_id']
    try:
        result = subprocess.run(['ssh', *options, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                                 target, shlex.join(['python3', '-c', REMOTE, serial, user, str(domain)])],
                                capture_output=True, text=True, encoding='utf-8', errors='replace',
                                check=True, timeout=90)
    except subprocess.TimeoutExpired as error:
        raise ValueError('Stage 0 验收超时，请检查课程 PC 和开发板连接') from error
    except subprocess.CalledProcessError as error:
        if error.returncode == 255:
            raise ValueError('SSH 连接失败，请核对账号、端口和密钥') from error
        lines = (error.stderr or '').splitlines()
        detail = lines[-1][len('RuntimeError: '):] if lines and lines[-1].startswith('RuntimeError: ') else f'远端程序退出码 {error.returncode}'
        raise ValueError(f'SSH 已连接，Stage 0 验收失败，{detail}') from error
    try:
        remote = validate_report(json.loads(result.stdout), user, domain)
    except json.JSONDecodeError:
        raise ValueError('Remote access check returned invalid JSON') from None
    if remote.get('board_serial') != serial:
        raise ValueError('验收报告与本人开发板不符')
    port = env.get('REMOTE_PORT', '').strip()
    evidence = dict(schema_version=1, captured_at=time.time(), user=user,
                    remote_host=env.get('REMOTE_HOST'), remote_port=int(port) if port else 22,
                    report=remote)
    write_exclusive(output.expanduser().resolve(), evidence)
    print(f"验收记录已保存到 {output.expanduser().resolve()}", file=sys.stderr)
    if summary:
        print(f'配对成功 · {user} · RoboPi {serial}', flush=True)
    else:
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(entry(main))
