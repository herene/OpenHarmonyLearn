#!/usr/bin/env python3
"""从学员笔记本前台启动本人已部署的 Stage 1 flight，保留本终端查看日志。"""
import argparse
from pathlib import Path
import shlex

from common import connection, entry, execute, workspace_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='只核对控制权、配对、部署和 px4_msgs，不启动节点')
    args = parser.parse_args()
    options, target = connection()
    source = Path(__file__).with_name('stage1_flight_remote.py').read_text(encoding='utf-8')
    command = shlex.join(['python3', '-c', source, 'check' if args.check else 'run'])
    return execute(['ssh', *options, *([] if args.check else ['-t']),
                    target, workspace_command(command)])


if __name__ == '__main__':
    raise SystemExit(entry(main))
