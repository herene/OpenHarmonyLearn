#!/usr/bin/env python3
"""从学员笔记本请求课程 PC 打开 Stage 1 键盘控制窗口。"""
import argparse

from common import entry
from stage1 import main as stage1_main


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    return stage1_main(['workspace'])


if __name__ == '__main__':
    raise SystemExit(entry(main))
