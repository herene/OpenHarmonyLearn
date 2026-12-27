"""从 Linux 下载文件或目录。"""
import argparse
from pathlib import Path
from common import connection, entry, execute, remote_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-r', '--recursive', action='store_true', help='下载目录')
    parser.add_argument('remote', help='相对本人工作区的文件或目录；studentNN 账号默认为 ~/work/')
    parser.add_argument('local', type=Path, help='本地目标路径；父目录须已存在')
    args = parser.parse_args()
    options, target = connection(scp=True)
    return execute(['scp', *options, *(['-r'] if args.recursive else []),
                    target + ':' + remote_path(args.remote),
                    str(args.local.expanduser().resolve())])


if __name__ == '__main__':
    raise SystemExit(entry(main))
