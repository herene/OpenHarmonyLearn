"""只读检查管理员预置的个人工作区和版本，不上传文件。"""
import argparse
import hashlib
import shlex
import subprocess
import sys

from common import ROOT, connection, entry, read_env, student_id, workspace_command

CHECK = '/workspace/classroom/env/workspace.py'
WORKSPACE_VERSION = 1


def lesson_checks(root):
    # Windows 检出可能使用 CRLF。只比较公共接口，不包含个人作业。
    paths = ('stage1/check_exercises.py', 'stage2/control_program.py',
             'stage2/drone_sdk.py', 'stage2/robopi/compile/assets.py')
    return [hashlib.sha256((root/name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for name in paths]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='通过 SSH 检查个人工作区')
    parser.parse_args(argv)
    env = read_env()
    student_id(env)
    options, target = connection(env=env)
    remote = shlex.join(['python3', '-I', CHECK, 'check', '--version', str(WORKSPACE_VERSION),
                         '--lesson-checks', *lesson_checks(ROOT)])
    code = subprocess.call(['ssh', *options, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                            target, workspace_command(remote, env=env)])
    if code:
        print('工作区检查未通过，请老师核对容器初始化和课程版本。未上传文件。', file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(entry(main))
