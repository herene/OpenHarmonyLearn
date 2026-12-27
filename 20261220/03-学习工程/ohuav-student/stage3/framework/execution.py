"""Stage 3 target-pose execution, independent of ROS and the simulator.

Action endpoint: supplied board package orchestrator_board.py.
Trajectory/feedforward: stage3.framework.motion; independent wall-clock pump and expiring
authorization: stage4.framework.follow.Flight. See NOTICE.md for integration boundaries.
"""

import sys as _layout_sys
from pathlib import Path as _LayoutPath
_layout_root = _LayoutPath(__file__).resolve().parents[2]
if str(_layout_root) not in _layout_sys.path:
    _layout_sys.path.insert(0, str(_layout_root))

from dataclasses import dataclass
import math
import threading
import time

from stage3.framework.contracts import action_target

from stage3.framework.contracts import validate_action

from stage3.framework.contracts import wrap
from stage3.framework.motion import Motion


class ActionExecution:
    """Schedule an action without deleting its displacement at large yaw."""
    def __init__(self, position, yaw, action, sim_s, config, observation=None):
        self.requested_action = validate_action(action)
        self.action = dict(self.requested_action)
        self.segment_limit = config.get('action_segment_m')
        self.truncated = False
        if self.segment_limit is not None:
            if not math.isfinite(self.segment_limit) or self.segment_limit<=0:
                raise ValueError('Action segment distance must be positive and finite')
            distance=math.hypot(self.action['fwd'],self.action['down'])
            if distance>self.segment_limit:
                scale=self.segment_limit/distance
                for key in ('fwd','down'):self.action[key]*=scale
                self.truncated=True
        self.observation = observation
        origin = observation['local_ned'] if observation is not None else position
        heading = observation['yaw_ned'] if observation is not None else yaw
        self.target, self.target_yaw = action_target(origin, heading, self.action)
        # 用同一个动作再算一次，假设改用执行时的位置和机头方向。
        current_target, current_yaw = action_target(position, yaw, self.action)
        # 日志记录两个目标相差多少，实际要飞的位移另见 Motion.sample。
        self.anchor_correction = dict(
            observation_local_ned=list(origin), observation_yaw_ned=heading,
            execution_position_ned=list(position), execution_yaw_ned=yaw,
            target_correction_ned=[chosen - current for chosen, current in zip(self.target, current_target)],
            target_yaw_correction_rad=wrap(self.target_yaw-current_yaw)) if observation is not None else {}
        self.config = config
        self.turn_first = (self.action['fwd'] > 0 and
                           abs(wrap(self.target_yaw-yaw)) >= config['turn_first_threshold_rad'])
        self.phase = 'rotate' if self.turn_first else 'move'
        self.motion = Motion(position, position if self.turn_first else self.target,
                             yaw, self.target_yaw, sim_s, config)

    def advance(self, position, yaw, sim_s):
        """Called only after measured completion of the current segment."""
        if self.phase != 'rotate': return False
        self.phase = 'move'
        self.motion = Motion(position, self.target, yaw, self.target_yaw, sim_s, self.config)
        return True

    def snapshot(self):
        return dict(action=self.action, target_ned=self.target, target_yaw_ned=self.target_yaw,
                    requested_action=self.requested_action,action_segment_m=self.segment_limit,truncated=self.truncated,
                    phase=self.phase, turn_first=self.turn_first,
                    semantics=('first translation segment after turn; discard remainder and reobserve/reinfer'
                               if self.truncated else 'forward/down metres; relative yaw radians; full forward after turn'),
                    segment_duration_sim_s=self.motion.duration,
                    observation_anchored=self.observation is not None,**self.anchor_correction)


def settling_limits(config, policy):
    """Keep classroom hold criteria separate from the validated trajectory profile."""
    if policy in ('stable_fly', 'hush_fly', 'async_fly'):
        return dict(position_tolerance_m=.2, yaw_tolerance_rad=math.radians(2),
                    settle_speed_m_s=.1, stable_s=.5)
    return {key: config[key] for key in ('position_tolerance_m', 'yaw_tolerance_rad', 'stable_s')}


class Settling:
    def __init__(self):
        self.since = None

    def update(self, done, position, velocity, yaw, target, target_yaw, sim_s, config):
        valid = (done and math.dist(position, target) <= config['position_tolerance_m'] and
                 abs(wrap(yaw-target_yaw)) <= config['yaw_tolerance_rad'] and
                 math.dist(velocity, [0,0,0]) <= config.get('settle_speed_m_s', .2))
        if not valid:
            self.since = None
            return False
        if self.since is None or sim_s < self.since: self.since = sim_s
        return sim_s-self.since >= config['stable_s']


@dataclass(frozen=True)
class Reference:
    position: tuple
    velocity: tuple
    acceleration: tuple
    yaw: float
    yaw_rate: float
    sim_s: float
    stale: bool = False


class ReferenceMailbox:
    """Latest authorized trajectory; expires into a fixed pose, never old motion.

    No file/image/HTTP work runs under this lock. Disable waits for an in-flight
    publish, so after it returns no more references from the action are emitted.
    """
    def __init__(self, timeout=.3):
        self.timeout = timeout
        self.lock = threading.Lock()
        self.enabled = False
        self.last = None

    def update(self, motion, hold, yaw, wall=None):
        with self.lock:
            if not self.enabled: self.last = None
            self.motion, self.hold, self.yaw = motion, tuple(hold), yaw
            self.updated = time.monotonic() if wall is None else wall
            self.enabled = True

    def disable(self):
        with self.lock:
            self.enabled = False

    def emit(self, sim_s, publish, wall=None):
        with self.lock:
            if not self.enabled: return
            wall = time.monotonic() if wall is None else wall
            stale = wall-self.updated > self.timeout or bool(self.last and self.last.stale)
            if stale:
                position = self.last.position if self.last is not None else self.hold
                yaw = self.last.yaw if self.last is not None else self.yaw
                reference = Reference(position, (0.,)*3, (0.,)*3, yaw, 0., sim_s, True)
            elif self.motion is None:
                reference = Reference(self.hold, (0.,)*3, (0.,)*3, self.yaw, 0., sim_s)
            else:
                p,v,a,yaw,rate,_ = self.motion.sample(sim_s)
                reference = Reference(tuple(p), tuple(v), tuple(a), yaw, rate, sim_s)
            publish(reference)
            self.last = reference

    def snapshot(self):
        with self.lock:
            return self.last


class ReferenceStream:
    """Independent 50 Hz wall-clock sender; trajectory time remains simulation time."""
    def __init__(self, mailbox, clock, publish, hz=50.):
        self.mailbox, self.clock, self.publish = mailbox, clock, publish
        self.period = 1./hz
        self.stopped = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run, name='stage3-reference', daemon=True)

    def start(self):
        self.thread.start()

    def _run(self):
        try:
            while not self.stopped.is_set():
                began = time.monotonic()
                self.mailbox.emit(self.clock(), self.publish, began)
                self.stopped.wait(max(0., self.period-(time.monotonic()-began)))
        except Exception as exc:
            self.error = f'{type(exc).__name__}: {exc}'

    def close(self):
        self.stopped.set()
        self.mailbox.disable()
        self.thread.join(timeout=1.)
        if self.thread.is_alive(): raise RuntimeError('Reference publisher did not stop')
