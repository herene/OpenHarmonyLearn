"""Stage 2.1 · 在四个节点下方用 connect(输出端口, 输入端口) 接线。"""
import sys
from pathlib import Path

PLANNING_BACKEND = 'super'


def assemble(Node, connect):
    mission = Node('/airsim_waypoint_task')
    control = Node('/super_px4_bridge')
    lidar = Node('/airsim_lidar')
    planner = Node('/planning/super/fsm_node')

    # 在这里接线。每行调用一次 connect，保留四个空格的缩进。
    # BEGIN ANSWER assemble
    connect(mission.goal_out, control.goal_in)
    connect(mission.command_out, control.command_in)
    connect(control.status_out, mission.status_in)
    connect(control.odom_out, mission.odom_in)
    connect(control.odom_out, lidar.odom_in)
    connect(control.odom_out, planner.odom_in)
    connect(lidar.cloud_out, control.cloud_in)
    connect(lidar.cloud_out, planner.cloud_in)
    connect(control.goal_out, planner.goal_in)
    connect(planner.pos_cmd_out, control.pos_cmd_in)
    # END ANSWER


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        from preview import validate
        try:
            validate(Path(__file__))
        except ValueError as error:
            sys.exit(str(error))
        print('声明格式通过。连接关系由工作站在打包前核对。')
    elif sys.argv[1:]:
        sys.exit('离线检查请使用 --check')
    else:
        # 仅供工作站验收通过的运行包使用，沿用课堂的 SUPER 启动和会话隔离。
        from classroom import foreground
        from process import default_nodes
        foreground(Path(__file__).resolve().parent, PLANNING_BACKEND,
                   lambda release, run: default_nodes(release, run, PLANNING_BACKEND))
