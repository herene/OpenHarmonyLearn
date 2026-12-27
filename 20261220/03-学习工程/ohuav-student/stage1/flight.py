#!/usr/bin/env python3
"""Stage 1 学员练习（板端飞控桥）：接收本机遥控 App 的 UDP 控制报文，桥接到 PX4。

只需完成文件最顶部的 3 个核心任务（TODO 1 ~ TODO 3）：
  - TODO 1：parse_teleop_packet(raw)             — 解析并校验 App 发来的摇杆四轴和按钮指令
  - TODO 2：axes_to_px4_control(axes, stamp)     — 将四轴控制量填入 PX4 控制消息
  - TODO 3：create_control_publisher / publish_control_msg — 选对飞控话题并把 TODO 2 的消息 publish 出去

分割线下方的 FlightController 为完整框架（本地 UDP 收发、连接握手、安全状态机、中文遥测回传），
一般无需修改；如有兴趣可继续阅读了解起飞/失流保护逻辑。
"""
import argparse
import json
import math
import os
import re
import socket
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.clock import Clock, ClockType
from rclpy.qos import qos_profile_sensor_data
from px4_msgs.msg import (
    ManualControlSetpoint as ControlMsg,  # PX4 的摇杆控制消息类型（含 pitch / roll / throttle / yaw）
    VehicleStatus,
    VehicleCommand,
    VehicleCommandAck,
)

TELEOP_HOST = os.environ.get('TELEOP_UDP_HOST', '127.0.0.1')
TELEOP_PORT = int(os.environ.get('TELEOP_UDP_PORT', '18765'))
MAX_UDP_PACKET = 4096
VALID_COMMANDS = ('connect', 'disconnect', 'takeoff', 'land', 'neutral')


def topic(name, message):
    """按 px4_msgs 消息版本自动拼接话题后缀（例如 _v1），直接调用即可。"""
    version = getattr(message, 'MESSAGE_VERSION', 0)
    return name + (f'_v{version}' if version else '')


# ============================================================================
# 学员编辑区（TODO 1 ~ TODO 3）：只需完成下面顶层函数，下方框架会自动调用它们
# ============================================================================

def parse_teleop_packet(raw):
    """TODO 1：解析并校验遥控 App 发来的本机 UDP JSON 字节流。

    App 会发来三类 JSON 报文（对应 controller.ets 的编码输出）：
      1. 心跳探测：{"type":"ping"}                                 （示例已写好）
      2. 按钮指令：{"type":"command","cmd":"takeoff"}              （合法指令见顶部 VALID_COMMANDS）
      3. 摇杆四轴：{"type":"input","axes":[forward,left,up,yaw_left]}（4 个 [-1, 1] 有限浮点数）

    返回值 (msg_type, payload)：
      - 合法心跳 -> ('ping', None)
      - 合法按钮 -> ('command', cmd)
      - 合法摇杆 -> ('input', (forward, left, up, yaw_left))
      - 非法内容 -> ('invalid', '中文错误提示')；无法解析或未知 type 返回 (None, None)
    """
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    msg_type = data.get('type')

    if msg_type == 'ping':  # 示例：App 探测心跳
        return 'ping', None

    if msg_type == 'command':
        # TODO 1a：从 data 取出 'cmd'，校验是否在 VALID_COMMANDS 中
        # BEGIN ANSWER parse_command
        cmd = data.get('cmd')
        if cmd in VALID_COMMANDS:
            return 'command', cmd
        return 'invalid', '已忽略未知指令'
        # END ANSWER

    if msg_type == 'input':
        # TODO 1b：从 data 取出 'axes'，校验为 4 个 [-1, 1] 有限浮点数
        # BEGIN ANSWER parse_input
        axes = data.get('axes')
        if not isinstance(axes, list) or len(axes) != 4:
            return 'invalid', '已拒绝非法摇杆输入'
        try:
            values = tuple(float(v) for v in axes)
        except (TypeError, ValueError):
            return 'invalid', '已拒绝非法摇杆输入'
        if not all(math.isfinite(v) and abs(v) <= 1.0 for v in values):
            return 'invalid', '已拒绝超范围摇杆输入'
        return 'input', values
        # END ANSWER

    return None, None


def axes_to_px4_control(axes, stamp):
    """TODO 2：把四轴控制量填入 PX4 控制消息并返回。

    输入的四轴 axes = (forward, left, up, yaw_left)，均在 [-1, 1]：
      - forward  ：前进为正
      - left     ：向左平移为正
      - up       ：上升为正
      - yaw_left ：向左偏航旋转为正

    需要填充的 PX4 消息字段（中位均为 0.0）：
      - msg.pitch    ：前后俯仰（向前为正）
      - msg.roll     ：左右横滚（向右为正）
      - msg.throttle ：油门升降（向上为正）
      - msg.yaw      ：偏航转向（向右转为正）

    Hint：下面已给出 msg.pitch 的写法示例，对照各轴正方向补齐其余三个字段并返回 msg。
    """
    forward, left, up, yaw_left = axes
    msg = ControlMsg()
    msg.timestamp = msg.timestamp_sample = int(stamp)
    msg.valid = True
    msg.data_source = ControlMsg.SOURCE_MAVLINK_0
    msg.source_system_id, msg.source_component_id = 246, 191
    # 不请求操纵量覆盖自动起降；只有定点飞行（flying）阶段框架才会传入非零轴。
    msg.sticks_moving = False

    msg.pitch = float(forward)  # 示例：前后俯仰，向前为正
    # BEGIN ANSWER axes_to_px4_control
    msg.roll = float(-left)
    msg.throttle = float(up)
    msg.yaw = float(-yaw_left)
    return msg
    # END ANSWER


def create_control_publisher(node):
    """TODO 3a：创建 ROS 2 发布器，用于把 TODO 2 构造的 msg 发送给 PX4。

    PX4 常见话题及含义（请根据本任务需求自行判断该选哪一个）：
      - '/fmu/in/vehicle_command'      ：一次性飞控指令（解锁、起飞、降落、切模式，框架已占用）
      - '/fmu/in/manual_control_input' ：持续发送的四轴摇杆/手动控制输入
      - '/fmu/in/trajectory_setpoint'  ：位置/速度轨迹设定点（自主规划用）
      - '/fmu/out/vehicle_status'      ：飞控向外广播的当前状态（只读订阅用）

    Hint：
      - 调用 node.create_publisher(消息类, topic(选中的话题名, 消息类), 1)
      - 消息类与 TODO 2（axes_to_px4_control）里构造的 msg 类型一致，队列深度设为 1
    """
    # BEGIN ANSWER create_control_publisher
    return node.create_publisher(
        ControlMsg,
        topic('/fmu/in/manual_control_input', ControlMsg),
        1,
    )
    # END ANSWER


def publish_control_msg(control_pub, msg):
    """TODO 3b：用 TODO 3a 创建的发布器，把 TODO 2 构造好的 msg publish 出去。"""
    # BEGIN ANSWER publish_control_msg
    control_pub.publish(msg)
    # END ANSWER


# ============================================================================
# 以下为课程框架代码（本地 UDP 服务、连接握手、安全状态机与 PX4 桥接，无需修改）
# ============================================================================

def ros_namespace(identity):
    """课堂账号直接作命名空间；旧数字账号仅兼容历史测试。"""
    return 'user'+identity if re.fullmatch(r'0[0-6]', identity) else identity


class FlightController(Node):
    def __init__(self, teleop_host=None, teleop_port=None, auto_connect=False):
        identity = os.environ.get('REMOTE_ID', '')
        if not re.fullmatch(r'0[0-6]', identity) and not re.fullmatch(r'[a-z][a-z0-9_]{0,31}', identity):
            raise ValueError('请核对个人工作台的 ROS 环境和账号（例如 student08）')
        super().__init__('flight', namespace=f'/uav/{ros_namespace(identity)}/stage1')
        self.teleop_host = TELEOP_HOST if teleop_host is None else teleop_host
        self.teleop_port = TELEOP_PORT if teleop_port is None else int(teleop_port)
        self.sock = None
        self.peer = None
        self.px4_connected = False
        self.manual_pub = None
        self.command_pub = None
        self.status_sub = None
        self.ack_sub = None
        self.phase = 'disconnected'
        self.reason = '已就绪，点击「连接飞控」建立通信'
        self.vehicle = None
        self.status_at = self.input_at = -math.inf
        self.axes = (0.,)*4
        self.deadline = self.last_report = 0.
        self.last_status_key = None
        self.mode_retry_at = 0.
        self.pending = None
        self.accepted = False
        try:
            self.bind_teleop()
            if auto_connect:
                self.connect_px4()
        except BaseException:
            self.disconnect_px4()
            self.close_teleop()
            self.destroy_node()
            raise
        # 20 Hz 轮询本地 UDP 输入并转发给 PX4。
        self.create_timer(.05, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def bind_teleop(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.teleop_host, self.teleop_port))
        sock.setblocking(False)
        self.sock = sock
        self.teleop_port = sock.getsockname()[1]

    def connect_px4(self):
        if self.px4_connected:
            return
        self.phase, self.reason = 'connecting', '正在检查飞控占用并建立连接'
        self.send_status(time.monotonic())
        try:
            self.check_exist()
            self.manual_pub = create_control_publisher(self)
            self.command_pub = self.create_publisher(
                VehicleCommand, topic('/fmu/in/vehicle_command', VehicleCommand), 10)
            self.status_sub = self.create_subscription(
                VehicleStatus, topic('/fmu/out/vehicle_status', VehicleStatus),
                self.on_status, qos_profile_sensor_data)
            self.ack_sub = self.create_subscription(
                VehicleCommandAck, topic('/fmu/out/vehicle_command_ack', VehicleCommandAck),
                self.on_ack, qos_profile_sensor_data)
        except Exception as exc:
            self.disconnect_px4(reason=str(exc))
            return
        self.px4_connected = True
        self.vehicle = None
        self.status_at = -math.inf
        self.pending = None
        self.accepted = False
        self.phase, self.reason = 'idle', '飞控链路已连接，等待起飞指令'
        self.get_logger().info(self.reason)

    def disconnect_px4(self, reason='已断开飞控连接，等待重新连接'):
        for attr, destroyer in (
            ('manual_pub', 'destroy_publisher'),
            ('command_pub', 'destroy_publisher'),
            ('status_sub', 'destroy_subscription'),
            ('ack_sub', 'destroy_subscription'),
        ):
            entity = getattr(self, attr, None)
            if entity is not None:
                fn = getattr(self, destroyer, None)
                if callable(fn):
                    try:
                        fn(entity)
                    except Exception:
                        pass
                setattr(self, attr, None)
        self.px4_connected = False
        self.vehicle = None
        self.status_at = -math.inf
        self.axes = (0.,)*4
        self.pending = None
        self.accepted = False
        self.phase, self.reason = 'disconnected', reason

    def close_teleop(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def destroy_node(self):
        self.disconnect_px4()
        self.close_teleop()
        return super().destroy_node()

    def check_exist(self):
        """创建控制发布器前等待 DDS 发现；已有发布者就退出。"""
        topics = (topic('/fmu/in/manual_control_input', ControlMsg),
                  topic('/fmu/in/vehicle_command', VehicleCommand))
        self.get_logger().info('检查飞控控制话题占用，等待发现（1.2 秒）')
        deadline = time.monotonic() + 1.2
        while True:
            occupied = []
            for name in topics:
                for endpoint in self.get_publishers_info_by_topic(name):
                    owner = endpoint.node_namespace.rstrip('/') + '/' + endpoint.node_name
                    occupied.append(f'{name}：{owner}')
            if occupied:
                raise RuntimeError('飞控已被其他控制程序占用：' + '；'.join(occupied))
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            rclpy.spin_once(self, timeout_sec=min(.1, remaining))

    def on_status(self, msg):
        self.vehicle, self.status_at = msg, time.monotonic()

    def on_axes(self, values):
        if len(values) != 4 or not all(math.isfinite(v) and abs(v) <= 1 for v in values):
            self.reason = '已拒绝非法摇杆输入'
            return
        self.axes, self.input_at = tuple(float(v) for v in values), time.monotonic()

    def poll_teleop(self):
        """非阻塞排空本地 UDP 队列，保留最新摇杆值并立即响应控制指令。"""
        if self.sock is None:
            return
        for _ in range(64):
            try:
                raw, addr = self.sock.recvfrom(MAX_UDP_PACKET)
            except BlockingIOError:
                break
            except OSError:
                break
            self.peer = addr
            msg_type, payload = parse_teleop_packet(raw)
            if msg_type == 'input':
                self.on_axes(payload)
            elif msg_type == 'command':
                self.handle_command(payload)
            elif msg_type == 'invalid':
                self.reason = payload

    def send_status(self, now):
        if self.sock is None or self.peer is None:
            return
        payload = dict(
            type='status',
            connected=self.px4_connected,
            phase=self.phase,
            reason=self.reason,
            armed=self.armed(),
            nav_state=self.vehicle.nav_state if self.vehicle else None,
            telemetry_fresh=self.fresh(),
            input_age_s=round(now-self.input_at, 2) if math.isfinite(self.input_at) else None,
            axes=[round(v, 3) for v in self.axes],
        )
        try:
            self.sock.sendto(json.dumps(payload, ensure_ascii=False).encode('utf-8'), self.peer)
        except OSError:
            pass

    def fresh(self):
        return self.vehicle is not None and time.monotonic()-self.status_at < 2

    def armed(self):
        return self.vehicle is not None and self.vehicle.arming_state == VehicleStatus.ARMING_STATE_ARMED

    def send_command(self, command, *params):
        msg = VehicleCommand()
        msg.timestamp = int(self.vehicle.timestamp)
        msg.command = command
        for index, value in enumerate(params, 1):
            setattr(msg, 'param'+str(index), float(value))
        msg.target_system = msg.target_component = 1
        msg.source_system, msg.source_component = 246, 191
        msg.from_external = True
        self.pending, self.accepted = command, False
        self.command_pub.publish(msg)

    def on_ack(self, msg):
        if (msg.command != self.pending or msg.target_system != 246
                or msg.target_component not in (0, 191)):
            return
        if msg.result == VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED:
            self.accepted = True
        elif msg.result != VehicleCommandAck.VEHICLE_CMD_RESULT_IN_PROGRESS:
            if (msg.command == VehicleCommand.VEHICLE_CMD_DO_SET_MODE
                    and self.phase == 'position'):
                self.phase, self.pending, self.accepted = 'takeoff', None, False
                self.mode_retry_at = time.monotonic() + .5
                self.reason = f'飞控暂拒切换定点模式（代码 {msg.result}），稍后重试'
                self.get_logger().warning(self.reason)
                return
            self.phase, self.pending = 'released', None
            self.reason = f'飞控拒绝指令 {msg.command}（代码 {msg.result}），请检查地面站'
            self.get_logger().warning(self.reason)

    def handle_command(self, cmd):
        if cmd == 'connect':
            self.connect_px4()
            return
        if cmd == 'disconnect':
            self.disconnect_px4(reason='已强制断开飞控连接')
            return
        if cmd == 'neutral':
            self.axes, self.input_at = (0.,)*4, time.monotonic()
            return
        if not self.px4_connected:
            self.reason = '尚未连接飞控，请先点击「连接飞控」'
            return
        if cmd == 'land':
            self.axes = (0.,)*4
            if self.fresh() and self.armed():
                self.send_command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
                self.phase, self.reason, self.deadline = 'landing', '已发送降落指令，等待自动上锁', time.monotonic()+60
            else:
                self.reason = '当前未在空中，无需降落'
            return
        if cmd != 'takeoff':
            return
        blockers = []
        if self.phase not in ('idle', 'done', 'released'):
            blockers.append('当前状态不允许重复起飞')
        if not self.fresh():
            blockers.append('尚未收到飞控遥测，请检查仿真是否已启动')
        if self.armed():
            blockers.append('飞行器已解锁')
        if time.monotonic()-self.input_at > .5:
            blockers.append('控制心跳尚未到达')
        if self.manual_pub is None or self.manual_pub.get_subscription_count() == 0:
            blockers.append('飞控手动输入通道未就绪')
        if blockers:
            self.reason = '暂无法起飞：'+'；'.join(blockers)
            self.get_logger().warning(self.reason)
            return
        self.send_command(VehicleCommand.VEHICLE_CMD_NAV_TAKEOFF, 0, 0, 0,
                          math.nan, math.nan, math.nan, math.nan)
        self.phase, self.reason, self.deadline = 'request_takeoff', '已请求自动起飞，等待飞控确认', time.monotonic()+5

    def tick(self):
        self.poll_teleop()
        now = time.monotonic()
        if self.px4_connected:
            if self.phase not in ('idle', 'done', 'released', 'disconnected', 'connecting'):
                if not self.fresh():
                    self.phase, self.reason = 'released', '飞控遥测中断，已停止发送控制输入'
                elif self.phase != 'landing' and now-self.input_at >= .5:
                    self.phase, self.reason = 'released', '遥控心跳中断，已交由飞控失流保护'
                elif self.phase == 'request_takeoff' and self.accepted and self.vehicle.nav_state == VehicleStatus.NAVIGATION_STATE_AUTO_TAKEOFF:
                    self.send_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1, 0)
                    self.phase, self.reason, self.deadline = 'arming', '正在解锁飞行器', now+5
                elif self.phase == 'arming' and self.armed():
                    self.phase, self.reason, self.deadline = 'takeoff', '正在自动起飞，摇杆暂不接管', now+45
                elif (self.phase == 'takeoff' and now >= self.mode_retry_at
                      and self.vehicle.nav_state == VehicleStatus.NAVIGATION_STATE_AUTO_LOITER):
                    self.send_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1, 3, 0)
                    self.phase, self.reason, self.deadline = 'position', '起飞完成，正在切换定点模式', now+5
                elif self.phase == 'position' and self.vehicle.nav_state == VehicleStatus.NAVIGATION_STATE_POSCTL:
                    self.phase, self.reason = 'flying', '定点飞行中，双摇杆已接管控制'
                elif self.phase in ('takeoff', 'position', 'flying', 'landing') and not self.armed():
                    self.phase, self.reason = 'done', '已平稳落地并自动上锁'
                elif self.phase == 'flying' and self.vehicle.nav_state != VehicleStatus.NAVIGATION_STATE_POSCTL:
                    self.phase, self.reason = 'released', '飞控已切出定点模式，已停止手动转发'
                elif self.phase in ('arming', 'takeoff') and self.vehicle.nav_state not in (VehicleStatus.NAVIGATION_STATE_AUTO_TAKEOFF, VehicleStatus.NAVIGATION_STATE_AUTO_LOITER):
                    self.phase, self.reason = 'released', '自动起飞被外部模式切换打断'
                elif self.phase != 'flying' and now > self.deadline:
                    self.phase, self.reason = 'released', '飞控指令确认超时，请检查地面站状态'
            if self.fresh() and now-self.input_at < .5 and self.phase not in ('released', 'disconnected', 'connecting'):
                axes = self.axes if self.phase == 'flying' else (0.,)*4
                publish_control_msg(self.manual_pub, axes_to_px4_control(axes, self.vehicle.timestamp))
        status_key = (self.px4_connected, self.phase, self.reason, self.armed(), self.fresh())
        if status_key != self.last_status_key or now-self.last_report > .2:
            self.send_status(now)
            self.last_report = now
            self.last_status_key = status_key


def main(node_type=FlightController, argv=None):
    parser = argparse.ArgumentParser(description='RoboPi 飞控桥接服务')
    parser.add_argument('--auto-connect', action='store_true', help='启动时自动连接飞控，不等待遥控端点击连接')
    args = parser.parse_args(argv)
    if not os.environ.get('ROS_DOMAIN_ID'):
        raise RuntimeError('请先加载课程 ROS 环境（ROS_DOMAIN_ID）')
    rclpy.init()
    node = None
    try:
        node = node_type(auto_connect=args.auto_connect)
        node.get_logger().info(f'飞控桥接服务已就绪，监听本地端口 {node.teleop_host}:{node.teleop_port}')
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            try:
                node.destroy_node()
            except Exception:
                pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc))
