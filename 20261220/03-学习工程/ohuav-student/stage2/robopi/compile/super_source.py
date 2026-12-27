"""Shared by the laptop, classroom client and VoxelSky build service."""
import hashlib
from pathlib import Path

PACKAGES = ('rog_map', 'super_planner', 'mars_uav_sim/mars_quadrotor_msgs')


def source_digest(root):
    core = Path(root)/'stage2/super/core'
    result = hashlib.sha256()
    for package in PACKAGES:
        folder = core/package
        if not (folder/'CMakeLists.txt').is_file():
            raise ValueError(f'缺少 SUPER 源码 {folder}')
        for path in sorted(folder.rglob('*')):
            if '__pycache__' in path.parts:
                continue
            if path.is_symlink():
                raise ValueError(f'不支持源码链接 {path}')
            if path.is_file():
                result.update(path.relative_to(core).as_posix().encode() + b'\0')
                result.update(hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()
