"""Bounded smooth references and response cancellation, independent of ROS."""

import sys as _layout_sys
from pathlib import Path as _LayoutPath
_layout_root = _LayoutPath(__file__).resolve().parents[2]
if str(_layout_root) not in _layout_sys.path:
    _layout_sys.path.insert(0, str(_layout_root))

import math


class Motion:
    def __init__(self, start, target, yaw, target_yaw, started, config):
        from stage3.framework.contracts import wrap
        self.start,self.target = list(start),list(target)
        self.yaw,self.dyaw,self.started = yaw,wrap(target_yaw-yaw),started
        distance = math.dist(start,target)
        dz=target[2]-start[2]
        vertical_speed=config.get('vertical_speed_down_m_s',1.) if dz>0 else config.get('vertical_speed_up_m_s',2.)
        self.duration = max(.1, 1.875*distance/config['speed_m_s'],
                            math.sqrt(5.78*distance/config['acceleration_m_s2']),
                            1.875*abs(dz)/vertical_speed,
                            math.sqrt(5.78*abs(dz)/config.get('vertical_acceleration_m_s2',3.)),
                            1.875*abs(self.dyaw)/config['yaw_rate_rad_s'])

    def sample(self, seconds):
        u = max(0., min(1., (seconds-self.started)/self.duration))
        s = 10*u**3-15*u**4+6*u**5
        ds = (30*u*u-60*u**3+30*u**4)/self.duration
        dds = (60*u-180*u*u+120*u**3)/self.duration**2
        # 3.4 从这段轨迹的起点出发。即使用拍图位姿算目标，也从执行时的位置开始移动。
        # 朝北前进 1 米，拍图时在 0 米，执行时已滑到 0.15 米。
        # 用拍图位姿算目标还要飞 1.00 - 0.15 = 0.85 米。
        # 用执行位姿算目标还要飞 1.15 - 0.15 = 1.00 米。
        delta = [target - start for target, start in zip(self.target, self.start)]
        return ([a+s*d for a,d in zip(self.start,delta)], [ds*d for d in delta],
                [dds*d for d in delta], self.yaw+s*self.dyaw, ds*self.dyaw, u >= 1.)


class InferenceGate:
    def __init__(self):
        self.pending = None
        self.cancelled = False

    def begin(self, request_id):
        if self.cancelled or self.pending is not None:
            raise RuntimeError('Inference cancelled or already pending')
        self.pending = request_id

    def accept(self, request_id):
        if self.cancelled or self.pending != request_id: return False
        self.pending = None
        return True

    def cancel(self):
        self.cancelled = True
        self.pending = None


class RetargetMotion:
    """C2 position reference splice, C1 yaw, ending at rest at an anchored goal."""
    def __init__(self, state, target, target_yaw, started, config):
        from stage3.framework.contracts import wrap
        p,v,a,yaw,rate=state
        self.started=started;self.target=list(target)
        self.duration=Motion(p,target,yaw,target_yaw,started,config).duration
        for _ in range(45):
            t=self.duration
            def coefficients(x,vel,acc,goal):
                d=goal-x;vt=vel*t;at=acc*t*t
                return [x,vt,at/2,10*d-6*vt-1.5*at,-15*d+8*vt+1.5*at,6*d-3*vt-.5*at]
            self.coefficients=[coefficients(x,vel,acc,g) for x,vel,acc,g in zip(p,v,a,target)]
            self.yaw_coefficients=coefficients(yaw,rate,0.,yaw+wrap(target_yaw-yaw))
            samples=[self.sample(started+t*i/100) for i in range(101)]
            if all(math.dist(s[1],[0,0,0])<=config['speed_m_s']*1.001 and
                   math.dist(s[2],[0,0,0])<=config['acceleration_m_s2']*1.001 and
                   -config['vertical_speed_up_m_s']*1.001<=s[1][2]<=config['vertical_speed_down_m_s']*1.001 and
                   abs(s[2][2])<=config['vertical_acceleration_m_s2']*1.001 and
                   abs(s[4])<=config['yaw_rate_rad_s']*1.001 for s in samples):break
            self.duration*=1.15
        else:raise ValueError('Cannot fit continuous reference within configured motion limits')

    def sample(self,seconds):
        u=max(0.,min(1.,(seconds-self.started)/self.duration));t=self.duration
        def sample(c):
            return (sum(c[i]*u**i for i in range(6)),
                    sum(i*c[i]*u**(i-1) for i in range(1,6))/t,
                    sum(i*(i-1)*c[i]*u**(i-2) for i in range(2,6))/t**2)
        xyz=[sample(c) for c in self.coefficients];yaw=sample(self.yaw_coefficients)
        return ([x[0] for x in xyz],[x[1] for x in xyz],[x[2] for x in xyz],yaw[0],yaw[1],u>=1.)
