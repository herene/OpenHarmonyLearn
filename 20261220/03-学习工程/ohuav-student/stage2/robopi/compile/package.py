"""PC：装配分离式课堂组件；不含学生 manage.py、运行配置或设备身份。"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from stage2.robopi.compile.components import COMPONENTS, verify_common
from stage2.robopi.compile.assets import source_asset

COMMON_ASSETS = (
    'app/super_px4.py', 'app/airsim/lidar_bridge.py', 'app/airsim/waypoint_task.py',
    'app/airsim/cloud_wire.py', 'app/airsim/geometry.py', 'app/airsim/task_config.py',
    'app/airsim/profile_events.py', 'app/planning.py', 'ros_env.sh',
)


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def assemble(work, destination, component, common=None):
    work, destination = Path(work), Path(destination)
    evidence = json.loads((work/'build-evidence.json').read_text())
    if evidence.get('component') != component or component not in COMPONENTS:
        raise ValueError('构建证据与组件不匹配')
    if component != 'common':
        if common is None or verify_common(common, evidence['soabi']) != evidence.get('common'):
            raise ValueError('算法依赖的 common 版本不匹配')
    else:
        verify_common(work, evidence['soabi'])
    source = work/'install'
    actual = {p.relative_to(source).as_posix() for p in source.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
    if actual != set(evidence['files']):
        raise ValueError('组件安装清单变化')
    for name, expected in evidence['files'].items():
        path = source/name
        if Path(name).is_absolute() or '..' in Path(name).parts or not path.resolve().is_relative_to(source.resolve()):
            raise ValueError('组件路径越界')
        if digest(path) != expected:
            raise ValueError('组件内容与构建证据不符：'+name)
    destination.mkdir()
    for name in sorted(evidence['files']):
        relative = Path(name)
        if relative.parts[0] not in ('lib', 'share') or any(
                p in ('include', 'cmake', 'pkgconfig', '__pycache__') for p in relative.parts):
            continue
        if relative.suffix in ('.a', '.pyc'):
            continue
        target = destination/'install'/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source/name, target)
    assets = COMMON_ASSETS if component == 'common' else ()
    for name in assets:
        target = destination/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_asset(ROOT, name), target)
    for name in ('build-input.json', 'build-evidence.json', 'elf-audit.json'):
        shutil.copy2(work/name, destination/name)
    files = {p.relative_to(destination).as_posix():dict(sha256=digest(p), mode=p.stat().st_mode & 0o777)
             for p in sorted(destination.rglob('*')) if p.is_file()}
    manifest = dict(schema='stage2-component-v1', component=component, soabi=evidence['soabi'],
                    common=evidence.get('common'), files=files)
    manifest['version'] = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    (destination/'component.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


def verify_archive(path, component):
    """下载后原地验包，不解压执行；损坏包不能替换本地已有产物。"""
    with tarfile.open(path, 'r:gz') as archive:
        files = {}
        seen = set()
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts or name.parts[0] != component:
                raise ValueError('组件归档路径越界')
            if member.name in seen:
                raise ValueError('组件归档存在重复条目')
            seen.add(member.name)
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError('组件归档不允许链接或设备文件')
            files[name.relative_to(component).as_posix()] = member
        if 'component.json' not in files:
            raise ValueError('组件归档缺少清单')
        manifest = json.load(archive.extractfile(files.pop('component.json')))
        version = manifest.pop('version')
        if hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest() != version:
            raise ValueError('组件清单版本摘要错误')
        if manifest.get('schema') != 'stage2-component-v1' or manifest.get('component') != component:
            raise ValueError('下载组件身份不匹配')
        if set(files) != set(manifest['files']):
            raise ValueError('组件归档文件清单不匹配')
        for name, member in files.items():
            value = hashlib.sha256()
            with archive.extractfile(member) as stream:
                for block in iter(lambda: stream.read(1024*1024), b''):
                    value.update(block)
            expected = manifest['files'][name]
            if value.hexdigest() != expected['sha256'] or member.mode & 0o777 != expected['mode']:
                raise ValueError('组件归档文件损坏：'+name)
        return dict(manifest, version=version)


def staging_directory(root):
    """组件内的固定暂存目录：不用 tempfile，受限环境（Windows 沙箱）也能写。

    名字带进程号：Windows 上受限权限可能删不掉上一次的残留，避免正面冲突。
    """
    staging = Path(root)/('.staging-%d' % os.getpid())
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    return staging


def install_archive(archive, root, component):
    """校验后安装不可变版本，原子更新组件 current；不覆盖上次有效下载。"""
    manifest = verify_archive(archive, component)
    root = Path(root) / component
    root.mkdir(parents=True, exist_ok=True)
    version = root / manifest['version']
    if not version.exists():
        staging = staging_directory(root)
        try:
            with tarfile.open(archive, 'r:gz') as source:
                # verify_archive 已拒绝链接、重复条目与越界路径，这里只按普通文件展开。
                # 不用 extractall：它按固定 0o700 建目录，Windows 受限环境会直接拒绝。
                for member in source.getmembers():
                    target = staging.joinpath(*PurePosixPath(member.name).parts)
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    if not member.isfile():
                        raise ValueError('组件归档含非普通文件：'+member.name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.extractfile(member) as stream, target.open('wb') as output:
                        shutil.copyfileobj(stream, output)
                    if os.name != 'nt':
                        os.chmod(target, member.mode & 0o777)
            (staging/component).replace(version)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    else:
        verify_directory(version, component)
    pointer = root/'current.json'
    pending = root/'current.tmp'
    pending.write_text(json.dumps({'version': manifest['version']}))
    pending.replace(pointer)
    return version


def verify_directory(root, component):
    root = Path(root)
    manifest = json.loads((root/'component.json').read_text())
    version = manifest.pop('version')
    if hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest() != version:
        raise ValueError('组件清单摘要错误')
    if manifest.get('schema') != 'stage2-component-v1' or manifest.get('component') != component:
        raise ValueError('组件身份错误')
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} - {'component.json'}
    if actual != set(manifest['files']):
        raise ValueError('组件目录清单不匹配')
    for name, expected in manifest['files'].items():
        p = root/name
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError('组件路径越界')
        if digest(p) != expected['sha256'] or (os.name != 'nt' and p.stat().st_mode & 0o777 != expected['mode']):
            raise ValueError('组件文件损坏：'+name)
    return dict(manifest, version=version)


def installed(root, component):
    folder = Path(root)/component
    version = json.loads((folder/'current.json').read_text())['version']
    if len(version) != 64 or any(c not in '0123456789abcdef' for c in version):
        raise ValueError('组件版本无效')
    result = folder/version
    verify_directory(result, component)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=COMPONENTS)
    parser.add_argument('--common', type=Path, help='算法依赖的教师 common 构建目录')
    args = parser.parse_args()
    work = ROOT/'artifacts/robopi-stage2/components'/args.component
    # Publish only after all validation and packing succeed.
    staging = staging_directory(work)
    try:
        source = staging/'component'
        manifest = assemble(work, source, args.component, args.common)
        archive = staging/'release.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            stream.add(source, arcname=args.component)
        archive.replace(work/'release.tar.gz')
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    print(json.dumps(dict(component=args.component, version=manifest['version'], archive=str(work/'release.tar.gz'))))


if __name__ == '__main__':
    main()
