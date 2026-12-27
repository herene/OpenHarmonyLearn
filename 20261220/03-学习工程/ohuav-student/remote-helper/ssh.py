"""进入 Linux SSH 终端，或执行一条远端 shell 命令。"""
import argparse
from common import connection, entry, execute, workspace_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-t', '--tty', action='store_true', help='为远端命令分配终端')
    parser.add_argument('command', nargs='?', help='完整远端命令，用引号包成一个参数')
    args = parser.parse_args()
    options, target = connection(require_ready=True)
    return execute(['ssh', *options,
                    *(['-t'] if args.tty or args.command is None else []),
                    target, workspace_command(args.command)])


if __name__ == '__main__':
    raise SystemExit(entry(main))
