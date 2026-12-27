"""Stage 2.2 的课堂接口。所有回调都在同一个飞控桥线程内运行。"""
from typing import NamedTuple

SOURCES = {'lidar': '/cloud_registered', 'odom': '/lidar_slam/odom'}


class Sample(NamedTuple):
    """同一时刻的位置、速度和加速度，单位依次为 m、m/s、m/s²。SUPER 输出 ENU，PX4 接收 NED。"""
    position: tuple
    velocity: tuple
    acceleration: tuple


def enu_to_ned(vector, *, origin=(0., 0., 0.)):
    """将三维向量从东、北、上转为北、东、下，返回三元组。

    转换位置时传入 origin=px4.origin_enu，先加上原点偏移再换轴。
    转换速度和加速度时保留默认的零偏移。
    """
    if not all(isinstance(v, (tuple, list)) and len(v) == 3
               and all(type(x) in (float, int) for x in v) for v in (vector, origin)):
        raise ValueError('向量与原点应为三个数')
    east, north, up = vector
    east0, north0, up0 = origin
    return north + north0, east + east0, -(up + up0)


class PX4:
    """三个 setter 暂存本轮目标，publish 一次提交给飞控桥。"""

    def __init__(self):
        self.begin_sample((0., 0., 0.))

    def begin_sample(self, origin):
        """每帧由框架调用，更新任务原点 origin_enu（东、北、上，米），清空上一帧的目标。"""
        self.origin_enu = tuple(origin)
        self.position = self.velocity = self.acceleration = None
        self.reference = None

    def set_position(self, position):
        """暂存本帧的 NED 位置（米）。转换位置时用 origin_enu 补上任务原点偏移。"""
        self.position = position

    def set_velocity(self, velocity):
        """暂存本帧的 NED 速度（米/秒）。只转换轴和方向，不加原点偏移。"""
        self.velocity = velocity

    def set_acceleration(self, acceleration):
        """暂存本帧的 NED 加速度（米/秒²）。只转换轴和方向，不加原点偏移。"""
        self.acceleration = acceleration

    def publish(self):
        """将同一帧的位置、速度和加速度一起交给飞控桥。每帧调用一次，缺项会报错。"""
        sample = Sample(self.position, self.velocity, self.acceleration)
        for field, value in zip(sample._fields, sample):
            if value is None:
                raise ValueError(f'本轮发布前缺少 px4.set_{field}()')
        self.reference = sample


class Super:
    """通过 drone.super 给规划器指定输入和终点，再逐帧读取规划结果。"""

    def __init__(self):
        self.inputs = []
        self.goal = self.sample = None
        self.reached = False

    def subscribe(self, source):
        """登记一个话题名。起飞前将 get_sensor 返回的两路话题各传一次，SUPER 会持续接收消息。"""
        if not isinstance(source, str) or source not in SOURCES.values():
            raise ValueError('请订阅 get_sensor 返回的雷达或里程计数据源')
        self.inputs.append(source)

    def set_goal(self, goal):
        """设置相对出生点的目标（东、北、上，米）。悬停稳定后、进入循环前传入一次 B。"""
        self.goal = goal

    def arrived(self):
        """返回是否已到达目标。每轮先检查它，返回 True 时请求降落并退出 fly。"""
        return self.reached

    def get_trajectory_sample(self):
        """取出本轮的 Sample。没有新采样或同一轮重复读取时返回 None。

        保存这一次的返回值。有采样时交给 drone.execute，没有就等下一轮。
        是否到达终点由 arrived() 判断。
        """
        cmd, self.sample = self.sample, None
        return cmd


class DroneBase:
    """control.py 中的 Drone 继承这个类，fly 收到的是一个 Drone 实例。

    先看这里的传感器和飞行请求，再看上方的 Super 和 PX4。
    在 fly 里用 drone.super 读取规划结果，在自己实现的 execute 里用
    self.px4 提交飞控目标。两处操作的是同一架无人机。
    """

    def __init__(self):
        self.super = Super()
        self.px4 = PX4()
        self.request = None

    def get_sensor(self, names):
        """按 names 的顺序返回话题名元组。传入 ["lidar", "odom"] 时，
        第一项对应配准点云，第二项对应里程计。将话题名分别交给 super.subscribe。
        """
        if not isinstance(names, (tuple, list)) or not all(isinstance(n, str) for n in names):
            raise ValueError('get_sensor 需要数据源名称列表')
        try:
            return tuple(SOURCES[name] for name in names)
        except KeyError as error:
            raise ValueError(f"未知数据源 {error.args[0]}，可选 lidar、odom") from None

    def takeoff(self):
        """记录起飞请求。请在循环前单独调用。框架在这一行后暂停 fly，获授权并稳定悬停后再继续。"""
        self.request = 'takeoff'

    def running(self):
        """返回任务是否仍请求飞行，供 while 判断。调用 land 后返回 False，不代表飞机已落地。"""
        return self.request == 'takeoff'

    def land(self):
        """请求降落。随后用 return 退出 fly，等待终端确认落地上锁。"""
        self.request = 'land'


def prepare_flight(program):
    """本地和板端共用的启动前检查。推进到第一个暂停点，不注入模拟输入。"""
    drone_type, fly = program
    drone = drone_type()
    loop = fly(drone)
    if next(loop, False) is False:
        raise ValueError('任务在请求起飞前已退出，请检查 fly 中的起飞调用')
    if drone.request != 'takeoff' or drone.super.goal is not None:
        raise ValueError('请在提交目标之前请求起飞')
    if sorted(drone.super.inputs) != sorted(SOURCES.values()):
        raise ValueError('起飞前需要配准点云与里程计各一个')
    return drone, loop
