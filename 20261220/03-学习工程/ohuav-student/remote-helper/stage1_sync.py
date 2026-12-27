"""检查并同步 controller.ets、flight.py 和可选的 Index.ets，不部署到板端。"""
import argparse
import json
import shlex
import subprocess
import sys

from common import ROOT, connection, entry, workspace_command
from src.uav_identity import STUDENT_ID_PATTERN

# remote-helper/stage1.py 与课程目录同名，直接加载课程目录里的检查模块。
sys.path.insert(0, str(ROOT / 'stage1'))
from check_exercises import checked_files

# 在个人 ~/work 下用系统 Python 检查完整输入。先写临时文件，逐个替换，避免中断时留下截断源码。
RECEIVE = """
import json, os, pwd, sys, tempfile
from pathlib import Path

user = pwd.getpwuid(os.getuid()).pw_name
if user != sys.argv[1] or Path.cwd() != Path.home().resolve() / "work":
    sys.exit("登录账号或个人工作区不匹配")
folder = Path("stage1")
if folder.is_symlink() or not folder.is_dir():
    sys.exit("个人 stage1 目录不可用，请联系老师")
if not all((folder / name).is_file() for name in ("deploy.py", "check_exercises.py")):
    sys.exit("个人工作台缺少 Stage 1 工具，请按第 0.3 节最后一步检查工作区")
files = json.load(sys.stdin.buffer)
if not {"controller.ets", "flight.py"} <= set(files) or not set(files) <= {"controller.ets", "flight.py", "Index.ets"}:
    sys.exit("练习文件清单不匹配")
with tempfile.TemporaryDirectory(dir=folder) as tmp:
    for name, text in files.items():
        path = folder / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            sys.exit(f"拒绝覆盖 {path}")
        if name.endswith(".py"):
            compile(text, str(path), "exec")
        (Path(tmp) / name).write_bytes(text.encode("utf-8"))
    for name in files:
        os.replace(Path(tmp) / name, folder / name)
synced = "、".join(sorted(files))
print(f"同步完成 · {user} · {folder.resolve()} · {synced}")
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只在本地检查，不连接工作站")
    args = parser.parse_args()
    files = checked_files(ROOT)
    index_path = ROOT / "stage1" / "Index.ets"
    if index_path.is_symlink() or (index_path.exists() and not index_path.is_file()):
        raise ValueError("请核对 stage1/Index.ets，不能同步目录或符号链接")
    if index_path.is_file():
        files["Index.ets"] = index_path.read_bytes().decode("utf-8-sig")
    print("作业静态检查通过 · 未验证摇杆操控、HAP 编译或飞控通信", flush=True)
    if args.check:
        return 0
    options, target = connection(require_ready=True)
    user = target.partition("@")[0]
    if not STUDENT_ID_PATTERN.fullmatch(user):
        raise ValueError("请先完成 Stage 0 个人账号配置")
    command = workspace_command(shlex.join(["python3", "-I", "-c", RECEIVE, user]))
    result = subprocess.run(["ssh", *options, target, command], input=json.dumps(files).encode())
    if result.returncode:
        raise ValueError("未确认练习文件同步成功，请检查上方输出并重新同步，暂勿部署。")
    return 0


if __name__ == "__main__":
    raise SystemExit(entry(main))
