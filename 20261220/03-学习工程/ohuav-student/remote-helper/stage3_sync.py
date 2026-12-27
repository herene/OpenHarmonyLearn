"""个人笔记本 · 只检查和同步本人 stage3/control.py，不执行学员代码。"""
import argparse
import ast
import shlex
import subprocess
import sys

from common import ROOT, connection, entry, workspace_command
from stage3.framework.exercise import check_source, selected_policy
from stage3.framework.navigation import prompt_from_tree
from src.uav_identity import STUDENT_ID_PATTERN


RECEIVE = """
import os, pwd, sys, tempfile
from pathlib import Path
user = pwd.getpwuid(os.getuid()).pw_name
if user != sys.argv[1] or Path.cwd() != Path.home().resolve() / 'work':
    sys.exit('登录账号或个人工作区不匹配')
folder = Path('stage3')
dest = folder/'control.py'
if folder.is_symlink() or not (folder/'deploy.py').is_file():
    sys.exit('请先按第 0.3 节最后一步检查工作区')
if dest.is_symlink() or (dest.exists() and not dest.is_file()):
    sys.exit('拒绝覆盖异常的 control.py 路径')
data = sys.stdin.buffer.read()
compile(data.decode('utf-8'), str(dest), 'exec')
with tempfile.TemporaryDirectory(dir=folder) as tmp:
    source = Path(tmp)/'control.py'
    source.write_bytes(data)
    source.replace(dest)
print(f'同步完成 · {user} · ~/work/stage3/control.py')
"""


def checked_source(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('请核对本地 stage3/control.py')
    source = path.read_text(encoding='utf-8-sig')
    try:
        tree = check_source(source, path)
        compile(tree, str(path), 'exec')
    except SyntaxError as error:
        raise ValueError(f'control.py 第 {error.lineno} 行：{error.msg}') from error
    selected = selected_policy(tree)
    if selected is None:
        raise ValueError('请在 main 中保留 flight_policy 的策略选择')
    name = selected.name
    calls = {n.func.attr for n in ast.walk(selected)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    missing = {'observe', 'infer_async', 'result', 'action_to_goal', 'execute'} - calls
    if missing:
        raise ValueError(f'{name} 缺少接口调用：' + '、'.join(sorted(missing)))
    prompt = prompt_from_tree(tree)
    return name, source.encode('utf-8'), prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='仅本地检查')
    args = parser.parse_args()
    name, data, prompt = checked_source(ROOT/'stage3/control.py')
    print(f'作业静态检查通过 · {name} · 尚未验证执行时机和飞行效果', flush=True)
    print('自定义提示词 · ' + prompt if prompt else '固定提示词 · Task 48', flush=True)
    if args.check:
        return 0
    options, host = connection(require_ready=True)
    user = host.partition('@')[0]
    if not STUDENT_ID_PATTERN.fullmatch(user):
        raise ValueError('请核对 Stage 0 账号')
    command = workspace_command(shlex.join(['python3', '-I', '-c', RECEIVE, user]))
    return subprocess.run(['ssh', *options, host, command], input=data).returncode


if __name__ == '__main__':
    raise SystemExit(entry(main))
