"""发布资产到唯一维护源码的显式映射。"""
from pathlib import Path

# 仅在个人 SUPER 部署时加入。用本版任务和飞控桥替换旧 common 中的回调。
LESSON_ASSETS = (
    'app/lesson.py', 'app/control_program.py', 'app/drone_sdk.py',
    'app/super_px4.py', 'app/airsim/waypoint_task.py',
)

SOURCES = {
    'app/lesson.py': 'stage2/robopi/assets/lesson.py',
    'app/control_program.py': 'stage2/control_program.py',
    'app/drone_sdk.py': 'stage2/drone_sdk.py',
    'app/super_px4.py': 'stage2/super/super_px4.py',
    'app/planning.py': 'stage2/framework/planning.py',
    **{'app/airsim/' + name + '.py': 'stage2/super/' + target + '.py'
       for name, target in (
           ('lidar_bridge', 'lidar_bridge'), ('waypoint_task', 'task'),
           ('cloud_wire', 'cloud_wire'), ('geometry', 'geometry'),
           ('task_config', 'task_config'), ('profile_events', 'profile_events'))},
    **{'app/gcopter/' + name + '.py': 'stage2/gcopter/' + name + '.py'
       for name in ('adapter', 'trajectory')},
}


def source_asset(root, name):
    root = Path(root).resolve()
    relative = SOURCES.get(name, 'stage2/robopi/assets/' + name)
    source = (root / relative).resolve()
    if not source.is_relative_to(root):
        raise ValueError('资产路径越界：' + name)
    if not source.is_file():
        raise FileNotFoundError('缺少资产维护源：' + str(source))
    return source
