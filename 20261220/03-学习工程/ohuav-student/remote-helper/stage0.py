"""检查个人工作台 SSH，配对 RoboPi 并核对工作区。"""
import argparse
import subprocess
import time

from common import ROOT, checked_connection, connection_options, entry, read_env
from verify_access import write_exclusive


def verify():
    env = read_env()
    user = env["USER_ID"]
    _, _, report, state = checked_connection(env)
    evidence = ROOT/"artifacts"/f"stage0-{user}-{time.time_ns()}.json"
    write_exclusive(evidence, dict(scope="account", report=report, group_id=env["GROUP_ID"],
                                   ros_domain_id=state["ros_domain_id"], captured_at=time.time()))
    print(f"个人接入通过 · {user} · {report['work']} · ROS 域 {state['ros_domain_id']}")
    print(f"记录已保存到 {evidence}。请等管理员确认整机就绪后进入 Stage 1。")


def check_ssh():
    """Probe only login and work directory before a USB serial is available."""
    env = read_env()
    options, target = connection_options(False, env)
    user = env['USER_ID']
    work = f'/home/{user}/work'
    try:
        result = subprocess.run(
            ['ssh', *options, '-o', 'ConnectTimeout=10', '-o', 'PreferredAuthentications=publickey',
             target, 'cd "$HOME/work" && whoami && pwd -P'],
            stdout=subprocess.PIPE, text=True, timeout=60)
    except subprocess.TimeoutExpired as error:
        raise ValueError('SSH 超时，请核对网络和主机指纹后重试') from error
    if result.returncode or result.stdout.splitlines() != [user, work]:
        raise ValueError('SSH 未通过，请核对主机指纹、组号、编号和工作目录')
    print(f"SSH 已连接 · {user} · {work}")
    print(f"主机 {env['REMOTE_HOST']}  端口 {env['REMOTE_PORT']}  用户名 {user}")
    print(f"私钥文件 {env['SSH_KEY']}  默认远程目录 {work}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--ssh-check', action='store_true', help='接板前只核对 SSH 账号和工作目录')
    actions.add_argument('--pair', action='store_true', help='配对本人 RoboPi 并检查工作区')
    args = parser.parse_args(argv)
    if args.ssh_check:
        return check_ssh()
    if args.pair:
        import verify_access
        import sync
        return verify_access.main([], summary=True) or sync.main(['--check'])
    verify()
    return 0


if __name__ == '__main__':
    raise SystemExit(entry(main))
