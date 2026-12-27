"""将本地文件或目录上传到 Linux。"""
import argparse
from pathlib import Path
from common import ROOT, connection, entry, execute, remote_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local', type=Path, help='本地文件或目录')
    parser.add_argument('remote', help='相对本人 ~/work/ 的目标路径')
    args = parser.parse_args()
    source = args.local.expanduser().resolve()
    if not source.exists():
        raise ValueError(f'本地路径不存在：{source}')
    protected = [ROOT / "config" / name for name in ("ohuav_ed25519", "group.key", "student.yaml", "local.json", "ssh")]
    protected.extend(ROOT.glob(".env*"))
    for item in protected:
        local = item.resolve()
        if source == local or source in local.parents:
            raise ValueError("请只上传练习文件，勿上传个人配置、密钥或其上级目录")
    options, target = connection(scp=True)
    return execute(['scp', *options, *(['-r'] if source.is_dir() else []),
                    str(source), target + ':' + remote_path(args.remote)])


if __name__ == '__main__':
    raise SystemExit(entry(main))
