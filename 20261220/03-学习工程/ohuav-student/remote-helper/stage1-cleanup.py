#!/usr/bin/env python3
"""检查或清理本人的 Stage 1 键盘和板端 flight，不关闭共享仿真。"""
import argparse
from pathlib import Path
import shlex

from common import connection, entry, execute, workspace_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='只查看占用，不退出程序')
    args = parser.parse_args()
    options, target = connection()
    remote = Path(__file__).with_name('stage1_flight_remote.py').read_text(encoding='utf-8')
    process = Path(__file__).with_name('stage1_process.py').read_text(encoding='utf-8')
    command = shlex.join(['python3', '-c', remote,
                          'inspect' if args.check else 'cleanup', process])
    return execute(['ssh', *options, target, workspace_command(command)])


if __name__ == '__main__':
    raise SystemExit(entry(main))
