"""核对 RoboPi 原厂触屏，记录 USB 板号并开启 HDC TCP。"""
import argparse
import re
import sys
import subprocess

from common import ROOT, entry


sys.path.insert(0, str(ROOT / 'stage0'))
import robopi_touch
from laptop_tools import hdc_command, local_tools, update_local


def valid_serial(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}', value))


def board_serial():
    serial = local_tools().get('board_serial')
    if serial is not None and not valid_serial(serial):
        raise ValueError('config/local.json 中的板号无效，请按第 0.2 节重新记录')
    return serial


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', nargs='?', help='可选。连接多块 USB 板时指定序列号')
    parser.add_argument('--tcp-only', action='store_true', help='无屏配板，跳过触屏检查和启用')
    args = parser.parse_args(argv)
    hdc = hdc_command()
    try:
        result = subprocess.run([hdc, 'list', 'targets', '-v'], check=True,
                                capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('HDC 枚举失败，请保持 USB 连接并检查 HDC 安装') from error
    devices = [row.split()[0] for row in result.stdout.splitlines()
               if len(row.split()) >= 3 and row.split()[1:3] == ['USB', 'Connected']]
    if args.serial is None:
        if len(devices) != 1:
            raise ValueError(f'检测到 {len(devices)} 块在线 USB 板。请只连接本人板，或指定序列号')
        serial = devices[0]
    else:
        serial = args.serial
    if not valid_serial(serial):
        raise ValueError('请填写有效的 USB 序列号')
    if devices.count(serial) != 1:
        raise ValueError('未找到指定的在线 USB 板，请核对序列号和数据线')
    if not re.fullmatch(r'[0-9a-fA-F]{32}', serial):
        print('该板没有 32 位十六进制板号，跳过触屏操作，仅开启 TCP。')
        return enable_tcp(hdc, serial)
    try:
        with robopi_touch.update_lock():
            if not args.tcp_only:
                board = robopi_touch.Board(hdc, serial)
                board.enable()
                if not board.online():
                    raise ValueError('未找到原 USB 板，未切换 TCP，请检查数据线')
            return enable_tcp(hdc, serial)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f'触屏准备未完成，未切换 TCP。{exc}') from exc


def enable_tcp(hdc, serial):
    command = [hdc, '-t', serial]
    try:
        result = subprocess.run(command + ['tmode', 'port', '8710'], check=True,
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError('开启 HDC TCP 失败，请保持 USB 连接并核对设备') from error
    output = (result.stdout + result.stderr).strip()
    if re.search(r'fail|error|not found|\[E\d*\]', output, re.I):
        raise ValueError(output)
    update_local(board_serial=serial)
    print(output)
    print('已记录序列号。请等 HDC 重启，保持开发板独立供电，拔下 USB 数据线，再插网线。')
    return 0


if __name__ == '__main__':
    raise SystemExit(entry(main))
