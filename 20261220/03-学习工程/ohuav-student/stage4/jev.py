"""笔记本 · 通过个人工作台向共享 Jev 发送一道选择题。"""
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def validate(question, options):
    if not isinstance(question, str) or not question.strip():
        raise ValueError('请在 question 中写出你的问题')
    if not isinstance(options, list) or not 2 <= len(options) <= 16:
        raise ValueError('请在 options 列表中写 2～16 个选项')
    if any(not isinstance(item, str) or not item.strip() for item in options):
        raise ValueError('每个选项都要填写文字')
    if len({item.strip() for item in options}) != len(options):
        raise ValueError('有重复的选项，请换一个说法')


def render(options, index, probabilities):
    width = max(6, min(28, shutil.get_terminal_size().columns // 3))
    print()
    for i, (label, probability) in enumerate(zip(options, probabilities)):
        n = round(probability * width)
        bar = '█' * n + '░' * (width - n)
        marker = '▶' if i == index else ' '
        print(f'{marker} {chr(65+i)}  {probability:6.1%}  {bar}  {label}')
    print(f'\nJev 选择了 {chr(65+index)} · {options[index]}')


def ask_jev(question, options):
    """请求一次 Jev，画出所有选项的概率条，返回选中的文字。"""
    try:
        validate(question, options)
        helper = str(ROOT/'remote-helper')
        if helper not in sys.path:
            sys.path.insert(0, helper)
        from common import connection, workspace_command
        print(f'\nJev  │  {question}', flush=True)
        ssh_options, host = connection()
        process = subprocess.run(
            ['ssh', *ssh_options, host, workspace_command('python3 stage4/jev.py')],
            input=json.dumps(dict(question=question, options=options)).encode(),
            stdout=subprocess.PIPE, timeout=150)
        if process.returncode:
            raise SystemExit('请求失败，请核对个人工作台连接和共享 Jev 服务')
        try:
            result = json.loads(process.stdout)
        except json.JSONDecodeError:
            raise ValueError('未收到有效的 Jev 回答，请核对个人工作台的共享入口') from None
        render(options, **result)
        return options[result['index']]
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error)) from None
