"""经 SSH 执行课程命令；独立学员账号复用已登录的 Ubuntu 容器。"""
import argparse
import os
from pathlib import Path
import re
import shlex
from common import entry, execute, connection, workspace_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local', action='store_true', help='在容器内本人的 ~/work 执行')
    parser.add_argument('stage', help='阶段名称，如 stage1、stage2')
    parser.add_argument('purpose', help='用途名称，如 keyboard、build')
    parser.add_argument('-t', '--tty', action='store_true', help='交互终端')
    # -- 后的参数原样交给容器，不开放任意 Docker 挂载／命名参数。
    import sys
    argv = sys.argv[1:]
    split = argv.index('--') if '--' in argv else len(argv)
    args = parser.parse_args(argv[:split])
    command = argv[split + 1:] or ['/bin/bash']
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', args.purpose):
        raise ValueError('用途名称仅支持小写字母、数字、下划线和短横线')
    if not re.fullmatch(r'stage[1-4]', args.stage):
        raise ValueError('阶段名称须为 stage1 至 stage4')
    if not args.local:
        options, target = connection()
        remote = shlex.join(['bash', '-c',
            'set -e; test ! -L "$1"; source ./src/ros_env.sh; cd -- "$1"; shift; exec "$@"',
            'uav-student-command', args.stage, *command])
        return execute(['ssh', *options, *(['-t'] if args.tty else []),
                        target, workspace_command(remote)])
    if os.name != 'posix':
        raise ValueError('请在 Linux 个人工作台执行 --local')
    root = Path.home()/'work'
    if not root.is_dir():
        raise ValueError(f'个人工作区尚未由教师创建：{root}')
    if root.is_symlink():
        raise ValueError('个人工作区不能是符号链接')
    workdir = args.stage
    directory = (root / workdir).resolve()
    if not directory.is_relative_to(root.resolve()) or not directory.is_dir():
        raise ValueError('容器工作目录必须是个人工作区内的已有目录')
    environment = root/'src/ros_env.sh'
    if not environment.is_file():
        raise ValueError('个人工作台缺少 src/ros_env.sh，请联系管理员')
    return execute(['bash', '-c', 'set -e; cd -- "$1"; source "$2"; shift 2; exec "$@"',
                    'uav-student-command', str(directory), str(environment), *command])


if __name__ == '__main__':
    raise SystemExit(entry(main))
