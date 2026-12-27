"""确定性的本地回放。无需 ROS、设备、网络或真实时钟。"""
import math
import traceback

if __package__:
    from .drone_sdk import DroneBase, PX4, SOURCES, Sample, Super, enu_to_ned
    from .control_program import program
else:
    from drone_sdk import DroneBase, PX4, SOURCES, Sample, Super, enu_to_ned
    from control_program import program

B = (-37.57, 231.76, 6.)
FIRST = Sample((1., 2., 3.), (4., 5., 6.), (7., 8., 9.))
SECOND = Sample((-4., 7., 2.), (1., -2., 0.), (-3., 0., 2.))
ARRIVED = object()


class MockSuper(Super):
    def __init__(self, actions):
        super().__init__()
        self.actions = actions

    def subscribe(self, source):
        super().subscribe(source)
        self.actions.append(('订阅', source))

    def set_goal(self, goal):
        super().set_goal(goal)
        self.actions.append(('目标', tuple(goal)))


class MockDrone(DroneBase):
    """单独观察 fly 的行为，即使 execute 还没写完也能测前三步。"""
    def __init__(self, frames):
        super().__init__()
        self.actions = []
        self.super = MockSuper(self.actions)
        self.frames = frames
        self.index = -1
        self.executed = []
        self.before_loop = []

    def takeoff(self):
        super().takeoff()
        self.actions.append(('起飞', None))

    def running(self):
        if self.index == -1:
            self.before_loop = self.actions.copy()
        self.index += 1
        if self.index >= len(self.frames) or self.request == 'land':
            return False
        frame = self.frames[self.index]
        self.super.reached = frame is ARRIVED
        self.super.sample = None if self.super.reached else frame
        return True

    def execute(self, cmd):
        self.executed.append((self.index, cmd))

    def land(self):
        super().land()
        self.actions.append(('降落', self.index))


class MockPX4(PX4):
    def __init__(self, origin):
        super().__init__()
        self.origin_enu = origin
        self.sent = []

    def publish(self):
        super().publish()
        self.sent.append(self.reference)


def explain(error):
    frames = [f for f in traceback.extract_tb(error.__traceback__) if f.filename == 'control.py']
    line = f'第 {frames[-1].lineno} 行，' if frames else ''
    return f'{line}{type(error).__name__} {error}'


def replay(fly, frames):
    drone = MockDrone(frames)
    try:
        fly(drone)
    except Exception as exc:
        return [explain(exc)]
    problems = []
    actions = drone.actions
    if len(drone.super.inputs) != 2 or set(drone.super.inputs) != set(SOURCES.values()):
        problems.append('第 1 步，检查 lidar、odom 是否各订阅一次')
    elif any(name != '订阅' for name, _ in actions[:2]):
        problems.append('第 1 步，起飞前应完成两个订阅')
    if ([a for a in drone.before_loop if a[0] in ('起飞', '目标')] != [('起飞', None), ('目标', B)]
            or any(a[0] in ('起飞', '目标') for a in actions[len(drone.before_loop):])):
        problems.append('第 2 步，检查是否起飞后提交了一次目标 B')
    expected = [(i, cmd) for i, cmd in enumerate(frames) if isinstance(cmd, Sample)]
    if any(cmd is None for _, cmd in drone.executed):
        problems.append('第 3 步，暂无采样时调用了 execute(None)，请先判断空值')
    elif drone.executed != expected:
        problems.append(f'第 3 步，期望执行 {len(expected)} 次，实际 {len(drone.executed)} 次，检查遗漏、重复或旧样本')
    lands = [index for name, index in actions if name == '降落']
    if ARRIVED in frames:
        if lands != [frames.index(ARRIVED)]:
            problems.append('第 3 步，到达后应降落一次并退出')
    elif lands or drone.index < len(frames):
        problems.append('第 3 步，任务中止应退出循环，不能提前判定到达')
    return problems


def check_output(drone_type, cmd, origin, expected):
    drone = drone_type()
    drone.px4 = MockPX4(origin)
    try:
        drone.execute(cmd)
    except Exception as exc:
        return [explain(exc)]
    if len(drone.px4.sent) != 1:
        return [f'第 4 步，每个样本应发布一次，实际发布 {len(drone.px4.sent)} 次']
    problems = []
    for name, actual, wanted in zip(('位置', '速度', '加速度'), drone.px4.sent[0], expected):
        try:
            correct = isinstance(actual, (tuple, list)) and len(actual) == 3 and all(
                type(x) in (float, int) and math.isclose(x, y, abs_tol=1e-6) for x, y in zip(actual, wanted))
        except (TypeError, ValueError, OverflowError):
            correct = False
        if not correct:
            hint = '位置需加 origin_enu 再换轴' if name == '位置' else '只换轴，不加原点偏移'
            problems.append(f'第 4 步，{name}期望 {wanted}，实际 {actual}。{hint}')
    return problems


def diagnose(source):
    drone_type, fly = program(source, DroneBase, enu_to_ned)
    # 独立给出期望值，避免用待检转换函数计算答案。
    return [
        ('等待、连续采样、重规划和到达', replay(fly, [None, FIRST, SECOND, None, FIRST, ARRIVED])),
        ('任务中止', replay(fly, [SECOND, None])),
        ('PX4 非零原点', check_output(drone_type, FIRST, (10.,20.,30.),
                                 ((22,11,-33), (5,4,-6), (8,7,-9)))),
        ('PX4 零原点和负方向', check_output(drone_type, SECOND, (0.,0.,0.),
                                    ((7,-4,-2), (-2,1,0), (0,-3,-2)))),
    ]
