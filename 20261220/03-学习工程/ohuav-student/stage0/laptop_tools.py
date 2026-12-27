"""本机配置只用于笔记本，不读取学员身份或工作站配置。"""
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'config/local.json'


def local_tools():
    if LOCAL.is_symlink() or LOCAL.parent.is_symlink():
        raise ValueError('请核对本机配置路径，不能使用软链接')
    try:
        tools = json.loads(LOCAL.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError('无法读取 config/local.json，请让 DSH 重新检查本机工具') from exc
    if not isinstance(tools, dict):
        raise ValueError('config/local.json 应为 JSON 对象')
    return tools


def update_local(**fields):
    settings = local_tools()
    settings.update(fields)
    LOCAL.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LOCAL.parent) as tmp:
        path = Path(tmp) / 'local.json'
        path.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        path.chmod(0o600)
        path.replace(LOCAL)


def hdc_command():
    tools = local_tools()
    if 'hdc' in tools:
        path = tools['hdc']
        if not isinstance(path, str) or not Path(path).is_absolute() or not Path(path).is_file() or not os.access(path, os.X_OK):
            raise ValueError('config/local.json 中的 HDC 路径无效，请让 DSH 重新定位')
        return path
    found = shutil.which('hdc')
    if not found:
        raise ValueError('未找到 HDC，请把此前发放的 HDC 所在目录告诉 DSH')
    return str(Path(found).absolute())
