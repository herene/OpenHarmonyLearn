"""同步本人的 control.py，由工作站组装并部署到已配对的 RoboPi。"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'remote-helper'))
import board
from common import entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='仅检查脚本加载条件与清单，不连接板卡')
    args = parser.parse_args()
    return board.main(['stage2', 'deploy', '--personal'] + (['--list'] if args.list else []))


if __name__ == '__main__':
    raise SystemExit(entry(main))
