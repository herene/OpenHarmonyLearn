"""笔记本自检。--save 会收紧课堂密钥权限，全部通过后记录工具位置。无需连接设备。"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from key_permissions import check_group_key
from laptop_tools import ROOT, hdc_command, local_tools, update_local

CLIENTS = ('enable_tcp', 'runtime', 'verify_access', 'upload', 'download', 'ssh',
           'sync', 'stage0', 'stage1', 'stage1_sync', 'stage1_tune', 'stage1-flight',
           'stage1-workspace', 'stage1-cleanup', 'stage2', 'stage3_sync', 'build', 'board', 'agent', 'dino')


def check_clients():
    directory = ROOT / 'remote-helper'
    # 只加载模块，不触发 main、USB 操作或远程连接。
    load = 'import runpy, sys; sys.path.insert(0, sys.argv[1]); runpy.run_path(sys.argv[2])'
    for name in CLIENTS:
        subprocess.run([sys.executable, '-ESB', '-c', load, str(directory), name + '.py'],
                       cwd=directory, check=True, timeout=15)


def check_python(tools=None):
    if tools is None:
        tools = local_tools()
    path = tools.get('python')
    if 'python' in tools and not (isinstance(path, str) and Path(path).is_absolute()
                                  and os.path.samefile(path, sys.executable)):
        raise ValueError('当前解释器与 config/local.json 中的 python 不一致')
    print('Python', sys.version.split()[0], sys.executable)
    check_clients()
    print('课程客户端入口加载通过')


def check_tool(name, *args, hdc=None):
    exe = (hdc or hdc_command()) if name == 'hdc' else shutil.which(name)
    if not exe:
        raise ValueError('未在 PATH 找到 ' + name)
    if args:
        result = subprocess.run([exe, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=10, check=True)
        version = result.stdout.decode(errors='replace').strip()
        if name == 'hdc' and not re.search(r'\b\d+\.\d+', version):
            raise ValueError('HDC 未返回有效版本')
        print(name, version, exe)
    else:
        print(name, exe)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save', action='store_true', help='修复课堂密钥权限，全部通过后保存解释器及 HDC 路径')
    parser.add_argument('--hdc', type=Path, help='老师发放的 HDC 可执行文件路径')
    args = parser.parse_args(argv)
    if args.hdc and not args.save:
        parser.error('--hdc 与 --save 一起使用')
    errors = []
    hdc = None
    try:
        if args.save:
            tools = local_tools()
            hdc = str(args.hdc.resolve(strict=True)) if args.hdc else hdc_command()
            tools.update(python=sys.executable, hdc=hdc)
            check_python(tools)
        else:
            check_python()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        errors.append('Python: ' + str(exc))
    for cmd in [('git', '--version'), ('ssh', '-V'), ('scp',), ('ssh-keygen',), ('hdc', '-v')]:
        try:
            if cmd[0] == 'hdc' and errors and args.save:
                continue
            check_tool(*cmd, hdc=hdc)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            errors.append(cmd[0] + ': ' + str(exc))
    try:
        check_group_key(ROOT, repair=args.save)
        print('课堂密钥权限检查通过 · config/group.key')
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        errors.append('config/group.key: ' + str(exc))
    for error in errors:
        print(error, file=sys.stderr)
    if args.save and not errors:
        update_local(python=sys.executable, hdc=hdc)
        print('笔记本工具就绪 · config/local.json')
    return int(bool(errors))


if __name__ == '__main__':
    sys.exit(main())
