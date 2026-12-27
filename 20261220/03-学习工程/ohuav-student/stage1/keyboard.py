#!/usr/bin/env python3
"""个人工作台：W 和 L 是示例，补全其他按键后通过 RoboPi 操纵 PX4。

重点：创建发布器/订阅器、组装消息、publish、订阅回调和 spin_once。
管理员提供 terminal.py，负责按键状态、超时回中和窗口显示。
"""
import math
import os
import re
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from rclpy.qos import QoSProfile, ReliabilityPolicy
from geometry_msgs.msg import Twist
from std_msgs.msg import String

# Stage 0 在个人工作台的同一目录预置 terminal.py。
from terminal import RecentKeys, Terminal

PREFIX = 'teleop'


def map_keys(keys, authority=1.0):
    """返回前、左、上、左转四轴；默认满杆，实际速度由 PX4 参数决定。"""
    if 'space' in keys:
        return (0., 0., 0., 0.)
    forward = left = up = yaw_left = 0.
    if 'w' in keys:              # 示例 W：机体前方，正值。
        forward += authority
    # TODO：S 为负向；A/D、Up/Down、Left/Right 分别控制另外三轴。
    # 用加减实现相反按键抵消，返回值应在 [-1, 1]。
    # BEGIN ANSWER map_keys
    if 's' in keys:
        forward -= authority
    if 'a' in keys:
        left += authority
    if 'd' in keys:
        left -= authority
    if 'up' in keys:
        up += authority
    if 'down' in keys:
        up -= authority
    if 'left' in keys:
        yaw_left += authority
    if 'right' in keys:
        yaw_left -= authority
    # END ANSWER
    return forward, left, up, yaw_left


def command_for(key):
    if key == 'l':               # 示例 L：发送请求，由 flight 等待 PX4 确认起飞。
        return 'takeoff'
    # TODO：K 返回 'land'。完成前可以用 Q/Ctrl+C 请求降落并退出。
    # BEGIN ANSWER command_for
    if key == 'k':
        return 'land'
    # END ANSWER
    return None


def ros_namespace(identity):
    """课堂账号直接作命名空间；旧数字账号仅兼容历史测试。"""
    return 'user'+identity if re.fullmatch(r'0[0-6]', identity) else identity


class Keyboard(Node):
    map_keys = staticmethod(map_keys)
    command_for = staticmethod(command_for)

    def __init__(self):
        identity = os.environ.get('REMOTE_ID', '')
        if not re.fullmatch(r'0[0-6]', identity) and not re.fullmatch(r'[a-z][a-z0-9_]{0,31}', identity):
            raise ValueError('请核对个人工作台的 ROS 环境和账号（例如 student08）')
        super().__init__('keyboard', namespace=f'/uav/{ros_namespace(identity)}/stage1')
        self.keys = RecentKeys()
        self.status = '等待 RoboPi flight 状态'
        self.status_at = -math.inf
        self.axes = (0.,)*4
        try:
            self.connect_ros()
        except BaseException:
            self.destroy_node()
            raise
        self.timer = self.create_timer(.05, self.publish_input, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def connect_ros(self):
        # 已提供：起降请求发布器与飞行状态订阅。
        self.command_pub = self.create_publisher(String, PREFIX+'/command', 1)
        self.create_subscription(String, PREFIX+'/status', self.on_status, 1)
        # TODO：创建 self.input_pub，类型 Twist，话题 PREFIX+'/input'。
        # QoS 使用 QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)。
        # BEGIN ANSWER connect_ros
        self.input_pub = self.create_publisher(
            Twist, PREFIX+'/input', QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT))
        # END ANSWER

    def on_status(self, msg):
        self.status = msg.data
        self.status_at = time.monotonic()

    def on_key(self, key):
        command = self.command_for(key)
        if command:
            if command == 'land':
                self.keys.press('space', time.monotonic())
            if command != 'takeoff' or time.monotonic()-self.status_at < 1:
                msg = String()
                msg.data = command
                self.command_pub.publish(msg)  # L 的请求在这里发往 RoboPi。
        elif key in ('w', 's', 'a', 'd', 'up', 'down', 'left', 'right', 'space'):
            self.keys.press(key, time.monotonic())

    def publish_input(self):
        self.axes = self.map_keys(self.keys.active(time.monotonic()))
        if len(self.axes) != 4 or not all(math.isfinite(x) and abs(x) <= 1 for x in self.axes):
            raise ValueError('映射须返回四个 [-1,1] 有限数值')
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.linear.z, msg.angular.z = map(float, self.axes)
        self.send_input(msg)

    def send_input(self, msg):
        # TODO：通过 self.input_pub 发布 msg；20 Hz，无按键时也发送零输入。
        # BEGIN ANSWER send_input
        self.input_pub.publish(msg)
        # END ANSWER


def main(node_type=Keyboard):
    if not os.environ.get('ROS_DOMAIN_ID'):
        raise RuntimeError('请先加载课程 ROS 环境（ROS_DOMAIN_ID）')
    rclpy.init()
    node = None
    try:
        node = node_type()
        with Terminal(node.keys) as terminal:
            while rclpy.ok():
                for key in terminal.read_keys():
                    if key in ('q', '\x03'):
                        return
                    node.on_key(key)
                # 处理收到的状态消息和 20 Hz 发布定时器。
                rclpy.spin_once(node, timeout_sec=.01)
                status = node.status if time.monotonic()-node.status_at < 1 else '控制端状态未到达/超时'
                terminal.draw(['W forward | L takeoff | Q/Ctrl+C land request + exit',
                               'WASD / arrows | K land | SPACE neutral.',
                               'axes: '+str(node.axes), status])
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        # 退出时回中并请求降落；仍需在 QGC 确认实际落地与 Disarmed。
        if node is not None and rclpy.ok():
            node.destroy_timer(node.timer)
            node.input_pub.publish(Twist())
            node.command_pub.publish(String(data='land'))
            end = time.monotonic()+.2
            while rclpy.ok() and time.monotonic() < end:
                rclpy.spin_once(node, timeout_sec=.02)
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
