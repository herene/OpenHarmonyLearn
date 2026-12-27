#!/usr/bin/env python3
"""核对工作站当前的运行参数。"""
from common import checked_connection, entry, read_env


def readiness_issues(state, env):
    """Return only problems that affect the selected student."""
    user = env.get('USER_ID')
    student = state.get('students', {}).get(user, {})
    issues = []
    if student.get('ssh_status') != 'running':
        issues.append(f'{user} SSH 状态为 {student.get("ssh_status", "missing")}')
    if state.get('dhcp_status') != 'running':
        issues.append(f'DHCP 状态为 {state.get("dhcp_status", "missing")}')
    return issues


def main():
    env = read_env()
    _, _, _, state = checked_connection(env, allow_partial=True)
    issues = readiness_issues(state, env)
    if issues:
        print('警告：当前学员环境未就绪：' + '；'.join(issues))
    print(f'运行时参数已核对，ROS_DOMAIN_ID={state["ros_domain_id"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(entry(main))
