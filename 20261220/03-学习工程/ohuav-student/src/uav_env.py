"""校验工作站下发的运行参数。"""
from ipaddress import IPv4Address


def runtime_environment(state, selected):
    """Validate exchanged identity/domain before exposing a small allowlist of values."""
    if not isinstance(state, dict) or state.get('schema_version') != 1:
        raise ValueError('运行时交换文件版本不支持')
    if state.get('status') not in ('services_running', 'partial'):
        raise ValueError('课程服务未就绪，请联系管理员')
    user = selected.get('USER_ID')
    if not isinstance(state.get('students'), dict) or not isinstance(state['students'].get(user), dict):
        raise ValueError('运行时交换文件不包含当前学员账号')
    if selected.get('GROUP_ID') and str(selected['GROUP_ID']) != str(state.get('group_id')):
        raise ValueError('运行时交换文件与 GROUP_ID 不一致')
    domain = state.get('ros_domain_id')
    if type(domain) is not int or not 0 <= domain <= 232:
        raise ValueError('运行时 ROS 域无效')
    if selected.get('ROS_DOMAIN_ID') and str(selected['ROS_DOMAIN_ID']) != str(domain):
        raise ValueError('ROS_DOMAIN_ID 与管理员运行时配置不一致')
    if selected.get('REMOTE_PORT') and str(selected['REMOTE_PORT']) != str(state['students'][user].get('ssh_port')):
        raise ValueError('REMOTE_PORT 与运行时分配端口不一致')
    return {'ROS_DOMAIN_ID': str(domain), 'ROBOPI_PC_HOST': str(IPv4Address(str(state.get('board_pc_address'))))}
