"""课程增量构建契约：公共消息只构建一次，算法引用固定公共前缀。"""
import hashlib
import json
from pathlib import Path

COMPONENTS = ('common', 'super')


def packages(root, px4_source, component):
    root = Path(root)
    super_source = root / 'stage2/super/core'
    if component == 'common':
        return [('px4_msgs', Path(px4_source)),
                ('mars_quadrotor_msgs', super_source / 'mars_uav_sim/mars_quadrotor_msgs')]
    if component == 'super':
        return [('rog_map', super_source / 'rog_map'),
                ('super_planner', super_source / 'super_planner')]
    raise ValueError('未知构建组件：' + component)


def verify_common(work, soabi):
    """核对完整开发前缀，不能仅凭存在一个 evidence 文件复用。"""
    work = Path(work)
    evidence = json.loads((work / 'build-evidence.json').read_text())
    if evidence.get('component') != 'common' or evidence.get('soabi') != soabi:
        raise RuntimeError('common 组件或目标 ABI 不匹配')
    if not evidence.get('files') or not evidence.get('fingerprint'):
        raise RuntimeError('common 构建清单不完整')
    prefix = work / 'install'
    actual = {str(p.relative_to(prefix)) for p in prefix.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
    if actual != set(evidence['files']):
        raise RuntimeError('common 文件清单变化，请重新准备教师产物')
    for name, expected in evidence['files'].items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('common 清单路径无效')
        path = prefix / relative
        if not path.resolve().is_relative_to(prefix.resolve()):
            raise ValueError('common 文件越出安装前缀')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != expected:
            raise RuntimeError('common 文件损坏：' + name)
    # Version covers the installed bytes as well as build inputs.
    version = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    return dict(version=version, fingerprint=evidence['fingerprint'], soabi=soabi)
