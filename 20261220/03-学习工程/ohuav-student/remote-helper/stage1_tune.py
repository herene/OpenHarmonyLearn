"""通过本组 SSH 连接查询、对比或恢复工作站仿真参数。"""
import argparse
import json
import shlex
import subprocess

from common import connection, entry, read_env

# SSH 后在个人工作台只发一次请求。使用系统登录账号，不采用笔记本传入的用户名。
PROXY = """
import http.client, json, os, pwd, sys
body = json.load(sys.stdin.buffer)
body['user'] = pwd.getpwuid(os.getuid()).pw_name
conn = http.client.HTTPConnection('127.0.0.1', 8090, timeout=60)
try:
    conn.request('POST', '/api/v1/tune', json.dumps(body), {'Content-Type': 'application/json'})
    response = conn.getresponse()
    reply = json.load(response)
    if response.status != 200:
        reply = dict(ok=False, error=reply.get('detail', '请核对本组计分程序版本'))
    print(json.dumps(reply))
finally:
    conn.close()
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest='action')
    sub.add_parser('show')
    sub.add_parser('restore')
    change = sub.add_parser('set')
    change.add_argument('name')
    change.add_argument('value')
    args = parser.parse_args()
    env = read_env()
    options, target = connection(env=env, require_ready=True)
    command = [args.action]
    if args.action == 'set':
        command.extend([args.name, args.value])
    payload = dict(group=env['GROUP_ID'], args=command)
    remote = shlex.join(['python3', '-I', '-c', PROXY])
    try:
        result = subprocess.run(['ssh', *options, target, remote], input=json.dumps(payload).encode()+b'\n',
                                stdout=subprocess.PIPE, timeout=75)
        if result.returncode:
            raise ValueError
        reply = json.loads(result.stdout)
    except (ValueError, subprocess.TimeoutExpired) as exc:
        raise ValueError('未收到确认，请检查 SSH 和工作站本组计分程序，先用 show 核对当前值') from exc
    if not reply['ok']:
        raise ValueError(reply['error'])
    print(json.dumps(reply['result'], ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(entry(main))
