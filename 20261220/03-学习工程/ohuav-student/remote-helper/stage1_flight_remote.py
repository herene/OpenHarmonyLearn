"""Executed by the laptop helper in the student's container workspace."""
import fcntl
import json
import os
from pathlib import Path
import pwd
import shlex
import subprocess
import sys
from urllib.request import ProxyHandler, Request, build_opener


def require_owner(user):
    config = json.loads(Path(f'/run/uav/stage1/auth/{user}.json').read_text())
    if config['user'] != user:
        raise ValueError('代理账号不符')
    url = config['url'].rstrip('/') + '/owner'
    with build_opener(ProxyHandler({})).open(url, timeout=5) as response:
        if json.load(response)['owner'] != user:
            raise ValueError('请先用 stage1.py status 确认当前控制者是本人')


def context():
    from src.uav_hdc import owned_target
    from src.uav_identity import board_workspace

    user = pwd.getpwuid(os.getuid()).pw_name
    if user != os.environ['USER_ID']:
        raise ValueError('SSH 登录账号与学员账号不一致')
    require_owner(user)
    target = owned_target(user)
    folder = board_workspace(user, 'stage1')
    return user, target, folder


def require_disarmed(user):
    config = json.loads(Path(f'/run/uav/stage1/auth/{user}.json').read_text())
    request = Request(config['url'], data=json.dumps(dict(user=user, action='status')).encode(),
                      headers={'Content-Type': 'application/json',
                               'Authorization': 'Bearer ' + config['token']})
    with build_opener(ProxyHandler({})).open(request, timeout=20) as response:
        state = json.load(response)
    if (state.get('owner') != user or state.get('returncode') != 0 or
            'INFO  [commander] Disarmed' not in state.get('stdout', '').splitlines()):
        raise ValueError('未确认当前控制者及 Disarmed 状态，请先降落并检查 status')


def cleanup(check, process):
    from src.uav_hdc import shell

    user, target, folder = context()
    if not check:
        require_disarmed(user)
    code = process + f'\nprint(handle({os.getcwd()!r}, "./stage1/keyboard.py", {check!r}))'
    print('keyboard：', end='', flush=True)
    subprocess.run([sys.executable, '-B', '-c', code], check=True)
    if not check:
        require_disarmed(user)
        if context() != (user, target, folder):
            raise ValueError('板卡配对已变更，未停止 flight')
    code = process + f'\nprint(handle({folder!r}, "flight.py", {check!r}))'
    setup = f'cd {shlex.quote(folder)} && . ./ros_env.sh && test "$REMOTE_ID" = {shlex.quote(user)}'
    print('flight：' + shell(target, setup + ' && python3 -B -c ' + shlex.quote(code)))


def launch(check):
    from src.uav_hdc import shell

    user, target, folder = context()
    setup = (f'cd {shlex.quote(folder)} && test -r flight.py && test -r ros_env.sh'
             f' && . ./ros_env.sh && test "$REMOTE_ID" = {shlex.quote(user)}')
    probe = ('from px4_msgs.msg import ManualControlSetpoint, VehicleStatus, '
             'VehicleCommand, VehicleCommandAck')
    try:
        shell(target, setup + ' && python3 -B -c ' + shlex.quote(probe))
    except RuntimeError as exc:
        if 'px4_msgs' in str(exc):
            raise ValueError('板端 px4_msgs 导入失败，请教师检查 OpenHarmony 公共消息安装。'
                             + str(exc)) from exc
        raise
    print(f'已核对控制权、板卡、部署目录和 px4_msgs：{user} · {target} · {folder}', flush=True)
    if check:
        return 0
    # Lock the stage directory, independently of the keyboard lock on ~/work.
    fd = os.open('stage1', os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise ValueError('已有 flight 启动会话，请查看原笔记本终端') from None
    require_owner(user)
    os.set_inheritable(fd, True)
    os.execvp('hdc', ['hdc', '-t', target, 'shell', setup + ' && exec python3 -u flight.py'])


if __name__ == '__main__':
    try:
        if sys.argv[1] in ('inspect', 'cleanup'):
            cleanup(sys.argv[1] == 'inspect', sys.argv[2])
        elif sys.argv[1] in ('check', 'run'):
            raise SystemExit(launch(sys.argv[1] == 'check'))
        else:
            raise ValueError('未知操作')
    except (OSError, KeyError, ValueError, TypeError, AttributeError, RuntimeError,
            subprocess.SubprocessError) as exc:
        sys.exit(f'Stage 1 操作失败，请核对控制权、Stage 0 配对及 1.4 部署结果。{exc}')
