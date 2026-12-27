"""固定 A → B 的必要条件独立判定。模拟回放只给建议。"""
from pathlib import Path
import subprocess
import sys

# 区别于 Python 子进程本身异常退出的 1。
REJECTED = 10


def startup(source):
    from control_program import program
    from drone_sdk import DroneBase, enu_to_ned, prepare_flight
    try:
        prepare_flight(program(source, DroneBase, enu_to_ned, cooperative=True))
    except (ValueError, TypeError, NameError, AttributeError, IndexError, KeyError) as error:
        print(f'必要条件未通过，课堂程序无法启动。{error}')
        return REJECTED
    return 0


def replay(source):
    from mock_drone import diagnose
    try:
        results = diagnose(source)
    except Exception as exc:
        print(f'无法完成模拟场景，{exc}')
        return 2
    for label, problems in results:
        print(('风险提示' if problems else '回放正常'), label)
        for problem in problems:
            print('  ', problem)


def run_worker(mode, source):
    try:
        result = subprocess.run([sys.executable, '-ESB', str(Path(__file__).resolve()), mode],
                                input=source, timeout=4)
        return result.returncode
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f'检查工具未完成，{exc}', flush=True)
        return None


def main():
    print('MockDrone 离线检查，不连接设备。', flush=True)
    try:
        source = Path(__file__).with_name('control.py').read_bytes()
    except OSError as exc:
        print(f'未能读取练习，无法判定。{exc}')
        return 2

    # 两个子进程使用同一份源码。只有真实启动路径的明确拒绝才算失败。
    status = run_worker('--startup', source)
    if status not in (0, REJECTED):
        print('必要条件检查未完成，无法判定。')
        return 2
    if status == 0:
        print('必要条件通过，实际飞行仍需验证。', flush=True)
    print('以下模拟场景只提供建议，不影响判定。', flush=True)
    if run_worker('--replay', source) != 0:
        print('模拟回放未完成，必要条件判定不变。')
    return 1 if status == REJECTED else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--startup']:
        raise SystemExit(startup(sys.stdin.buffer.read()))
    if sys.argv[1:] == ['--replay']:
        raise SystemExit(replay(sys.stdin.buffer.read()))
    else:
        raise SystemExit(main())
