"""核对个人脚本并在配对的 RoboPi 前台启动 SUPER。"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'remote-helper'))
import board
from common import entry


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    return board.main(['stage2', 'start', '--personal'])


if __name__ == '__main__':
    raise SystemExit(entry(main))
