"""在笔记本请求工作站用公共源码交叉编译 SUPER。"""
import argparse
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'remote-helper'))
from common import connection, entry, execute, workspace_command
from stage2.robopi.compile.super_source import source_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview', action='store_true', help='只看源码摘要和远程命令，不连接工作站')
    args = parser.parse_args()
    digest = source_digest(ROOT)
    command = shlex.join(['python3', '-u', '/workspace/classroom/stage2/robopi/compile/classroom_build.py',
                          'super', '--config', 'artifacts/robopi-stage2/board-config.local.json',
                          '--voxelsky', digest])
    print('SUPER 阅读源码 SHA-256', digest, flush=True)
    if args.preview:
        print(command)
        return 0
    options, target = connection()
    code = execute(['ssh', *options, target, workspace_command(command)])
    if code == 0:
        print('构建完成。写完并保存 stage2/control.py 后，在笔记本运行 python stage2/sync.py')
    return code


if __name__ == '__main__':
    raise SystemExit(entry(main))
