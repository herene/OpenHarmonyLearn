"""暂存目录：不使用系统临时目录。

Windows 沙箱与部分受限环境下，tempfile 创建的 0o700 目录既不能写、也删不掉，
会让部署/下载在最后一步失败。这里把暂存放到仓库内（默认 artifacts/），
每次进入创建唯一目录，不删除以前操作的残留文件。
"""
import os
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Staging:
    """with Staging('名字') as directory: ..."""

    def __init__(self, name='staging', root=None):
        if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in name):
            raise ValueError('Staging name must be a simple directory label')
        self.root = Path(root or ROOT)/'artifacts'
        self.name = name
        self.path = None
        self.active = False

    def __enter__(self):
        if self.active:
            raise RuntimeError('This staging context is already active')
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / f'{self.name}-{os.getpid()}-{uuid.uuid4().hex}'
        self.path.mkdir(exist_ok=False)
        self.active = True
        return str(self.path)

    def __exit__(self, *_error):
        if self.active:
            shutil.rmtree(self.path, ignore_errors=True)
            self.active = False
        return False
