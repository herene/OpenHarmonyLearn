"""非阻塞课堂工具。位姿为 PX4 local NED，米／弧度，时间为仿真秒。

每次 tick 得到一个工具视图；HTTP、Future 和持续发布由 Control 拥有。
observe 返回绑定双图、深度和采集位姿的内部观测；未就绪返回 None。
result 可查看已完成响应，execute 才单次消费；停止建议由框架立即处理。
"""

import sys as _layout_sys
from pathlib import Path as _LayoutPath
_layout_root = _LayoutPath(__file__).resolve().parents[2]
if str(_layout_root) not in _layout_sys.path:
    _layout_sys.path.insert(0, str(_layout_root))

import copy
import json
import time

from stage3.framework.execution import ActionExecution


class FlightTools:
    """框架每次调用飞行策略时传入的 tools。每次只做当前能做的事。

    先判断是否到位或停稳，再取图和提交请求。以后几次调用中检查
    结果是否就绪，选择参考位姿、算出目标，再交给框架执行。
    位姿包含 local_ned（北、东、下，米）、yaw_ned（航向，弧度）
    和 pose_time_s（仿真秒）。停止建议由框架直接处理。
    """

    def __init__(self, control, arrived, stable):
        self.control = control
        self._arrived, self._stable = arrived, stable
        if not arrived and control.future is None:
            control._lesson_observe_after = None
            control._lesson_observe_wall = None
        state = (arrived, stable)
        if getattr(control, '_lesson_state', None) != state:
            self.event('arrival_stability', arrived=arrived, stable=stable,
                       stable_since_sim_s=control.settling.since)
            control._lesson_state = state

    def event(self, event, **fields):
        c = self.control
        with (c.directory/'timing.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(event=event, sim_s=c.now(),
                wall_elapsed_s=time.monotonic()-c.started, step=c.step, **fields))+'\n')

    def arrived(self) -> bool:
        """轨迹已结束，且位置、速度和朝向都在允许范围内。刚到位时可能还在滑动。"""
        return self._arrived

    def stable(self) -> bool:
        """连续到位满 0.5 秒仿真时间才为真。中途超限会重新计时。"""
        return self._stable

    def pending(self) -> bool:
        """有尚未执行的请求。即使模型已回答，在执行前也不能再提交。"""
        return self.control.future is not None

    def ready(self) -> bool:
        """当前请求已有结果，可以调用 result()。此时 pending() 也为真。"""
        return self.pending() and self.control.future.done()

    def observe(self):
        """尝试获取同步的前视图、下视图、深度和位姿。返回 None 就等下一次调用。"""
        c = self.control
        if not self._arrived: return None
        if getattr(c, '_lesson_observe_after', None) is None:
            c._lesson_observe_after = c.now()
            c._lesson_observe_wall = time.monotonic()
            c.after_sim = c._lesson_observe_after
        observation = c.pair()
        if observation is None and time.monotonic()-c._lesson_observe_wall > c.config['observation_timeout_s']:
            def _age(q, fn):
                return round(c.now() - fn(q[-1]), 2) if q else None
            diag = (f"odom={len(c.observations)}({_age(c.observations, lambda x: x[0].header.stamp.sec + x[0].header.stamp.nanosec*1e-9)}s) "
                    f"front={len(c.images['front'])}({_age(c.images['front'], lambda m: m.header.stamp.sec + m.header.stamp.nanosec*1e-9)}s) "
                    f"down={len(c.images['down'])}({_age(c.images['down'], lambda m: m.header.stamp.sec + m.header.stamp.nanosec*1e-9)}s) "
                    f"depth={len(c.depth)}({_age(c.depth, lambda d: d['observation_time_s'])}s) "
                    f"after_sim_dt={round(c.now()-c.after_sim, 2)}s")
            raise TimeoutError('observation timeout (' + diag + ')')
        return observation

    def infer_async(self, observation):
        """提交 observe() 取得的观测，立即返回。一次只允许一个请求。"""
        if self.pending(): raise RuntimeError('only one in-flight request is allowed')
        if observation is None: raise ValueError('observation is not ready')
        self.control.inference(observation)
        if self.pending():
            self.event('request', request_id=self.control.pending_observation['request_id'],
                       observation_time_s=self.control.pending_observation['observation_time_s'],
                       observation_pose=self.observation_pose())
            request_id=self.control.pending_observation['request_id']
            def completed(future):
                self.event('response_arrived',request_id=request_id,cancelled=future.cancelled())
            self.control.future.add_done_callback(completed)

    def result(self):
        """就绪后读取回答的副本。用 result()["action"] 取动作，读取不会消耗请求。"""
        if not self.ready(): raise RuntimeError('result is not ready')
        response = self.control.future.result()
        if response['request_id'] != self.control.pending_observation['request_id']:
            raise ValueError('response belongs to another observation')
        if not getattr(self.control, '_lesson_result_logged', False):
            self.event('result', request_id=response['request_id'])
            self.control._lesson_result_logged = True
        return copy.deepcopy(response)

    def current_pose(self):
        """取执行前最新的位置和朝向。拍图之后飞机可能已经移动或转向。"""
        c = self.control
        return dict(local_ned=list(c.p), yaw_ned=c.yaw, pose_time_s=c.odom_sim)

    def observation_pose(self):
        """取当前请求所用画面对应的位置和朝向。在提交请求后、执行动作前读取。"""
        o = self.control.pending_observation
        if o is None: raise RuntimeError('no pending observation')
        return dict(local_ned=list(o['local_ned']), yaw_ned=o['yaw_ned'],
                    pose_time_s=o['observation_time_s'])

    def action_to_goal(self, action, pose):
        """用 pose 把相对动作换成目标，暂不移动飞机。

        在 contracts.py 的 action_target 中先把 yaw 加到参考航向上，
        再沿新方向前进 fwd 米、向下移动 down 米。传入拍图位姿时，
        目标仍从拍图位置算起。实际还要飞多少，见 motion.py 的 Motion.sample。
        """
        c = self.control
        execution = ActionExecution(c.p,c.yaw,action,c.now(),c.config,observation=pose)
        return dict(action=copy.deepcopy(action),pose=copy.deepcopy(pose),
                    target_ned=execution.target,target_yaw_ned=execution.target_yaw)

    def execute(self, goal):
        """停稳且结果就绪后，执行 action_to_goal 返回的目标并用完当前请求。"""
        if not self._stable: raise RuntimeError('motion requires continuous stability')
        response = self.result()
        if response['stop']: raise RuntimeError('STOP is handled by the framework')
        if goal['action'] != response['action']: raise ValueError('goal differs from pending action')
        self.event('execute', request_id=response['request_id'], observation_pose=self.observation_pose(),
                   execution_pose=self.current_pose(), goal=goal)
        self.control.lesson_goal = goal
        self.control.receive_inference()
        if not self.pending():
            self.control._lesson_observe_after = None
            self.control._lesson_result_logged = False
