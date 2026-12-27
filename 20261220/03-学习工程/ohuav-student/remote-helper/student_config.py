"""Resolve the laptop identity and classroom key."""
from ipaddress import IPv4Address
import json
import os
import re
from pathlib import Path

from src.uav_identity import GROUP_IDS


def read_student(root):
    """Only the two numeric YAML fields used in class. No PyYAML needed."""
    path = root / "config/student.yaml"
    if not path.is_file():
        raise ValueError("缺少 config/student.yaml，请恢复仓库自带的文件并填写 group 和 id")
    fields = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.partition("#")[0].strip()
        if not line:
            continue
        key, sep, value = line.partition(":")
        if not sep or key not in ("group", "id") or key in fields:
            raise ValueError(f"config/student.yaml 第 {number} 行格式有误，group 和 id 各填一行，使用英文冒号")
        fields[key] = value.strip()
    missing = [key for key in ("group", "id") if not fields.get(key)]
    if missing:
        raise ValueError(f"请在 config/student.yaml 填写 {' 和 '.join(missing)}，保存后重试")
    if fields["group"] not in GROUP_IDS or not re.fullmatch(r"0?[1-8]", fields["id"]):
        raise ValueError("config/student.yaml 的 group（组号）和 id（组内编号）应为 1–8")
    group, seat = fields["group"], fields["id"]
    checkout = root.resolve()
    try:
        rows = json.loads((checkout/"groups.json").read_text(encoding="utf-8-sig"))
        host = rows.get(group) if isinstance(rows, dict) else None
        if not isinstance(host, str):
            raise ValueError
        host = str(IPv4Address(host.strip()))
    except (OSError, ValueError):
        raise ValueError(f"请在仓库根目录 groups.json 填写第 {group} 组的 IPv4 地址") from None
    index = int(seat)
    return dict(GROUP_ID=group, USER_ID=f"student{index:02d}",
                REMOTE_PORT=str(22200 + index), REMOTE_HOST=host,
                SSH_KEY=str(checkout/"config/group.key"))


def load(root):
    values = read_student(root)
    key = Path(values["SSH_KEY"])
    if key.is_symlink() or not key.is_file() or not key.stat().st_size:
        raise ValueError("缺少本地凭据 config/group.key，请联系管理员")
    if os.name != "nt" and key.stat().st_mode & 0o077:
        raise ValueError(f"请先执行 chmod 600 config/{key.name}")
    user = values['USER_ID']
    if os.environ.get("UAV_RUNTIME_FILE"):
        raise ValueError("请先取消 UAV_RUNTIME_FILE 再使用 config/student.yaml")
    # Reject conflicting shell settings without exposing aliases to laptop commands.
    expected = dict(values, REMOTE_USER=user, REMOTE_ID=user, REMOTE_WORKSPACE_ROOT="work")
    for name, value in expected.items():
        if name in os.environ and os.environ[name] != value:
            raise ValueError(f"终端中的 {name} 与 config/student.yaml 冲突，请在干净的终端重试")
    return values
