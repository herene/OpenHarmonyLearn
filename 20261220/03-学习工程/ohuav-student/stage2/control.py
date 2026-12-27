"""Stage 2.2 · 固定 A → B。先在 drone_sdk.py 中阅读 DroneBase，再看 Super 和 PX4。"""
from stage2.drone_sdk import DroneBase, enu_to_ned

# A 为本轮仿真出生点。B 相对 A，单位为米，依次为东、北、上。
B = (-37.57, 231.76, 6.0)


def fly(drone):
    # TODO 1 · 在进入循环前，依次完成以下三步。
    # 1. 获取配准点云和里程计的话题名，让 SUPER 分别订阅这两路传感器输入。
    # 2. 单独写一行请求起飞。框架会暂停执行，等待起飞授权和悬停稳定。
    # 3. 恢复执行后，将 B 设为 SUPER 的终点，只设置一次。
    # BEGIN ANSWER sensors
    lidar, odom = drone.get_sensor(["lidar", "odom"])
    drone.super.subscribe(lidar)
    drone.super.subscribe(odom)
    drone.takeoff()
    drone.super.set_goal(B)
    # END ANSWER

    while drone.running():
        # TODO 2 · 每轮先判断是否到达，再处理新采样。
        # 1. 如果已到达 B，请求降落并立即退出 fly。
        # 2. 如果还没到达，从 SUPER 读取一次轨迹采样，把结果保存到 cmd。
        # 3. 有新采样就交给下方的 execute 处理。若结果为 None，等下一轮再判断。
        # BEGIN ANSWER loop
        if drone.super.arrived():
            drone.land()
            return

        cmd = drone.super.get_trajectory_sample()
        if cmd is not None:
            drone.execute(cmd)
        # END ANSWER


class Drone(DroneBase):
    def execute(self, cmd):
        # TODO 3 · 把同一帧的三个目标向量从 ENU 转为 NED，提交给 PX4。
        # 1. 转换位置时，传入 PX4 提供的任务原点偏移。
        # 2. 转换速度和加速度时，只换轴和方向，不加原点偏移。
        # 3. 将转换后的位置、速度和加速度分别暂存到 PX4 接口，填齐后只发布一次。
        # BEGIN ANSWER execute
        px4 = self.px4
        px4.set_position(enu_to_ned(cmd.position, origin=px4.origin_enu))
        px4.set_velocity(enu_to_ned(cmd.velocity))
        px4.set_acceleration(enu_to_ned(cmd.acceleration))
        px4.publish()
        # END ANSWER
