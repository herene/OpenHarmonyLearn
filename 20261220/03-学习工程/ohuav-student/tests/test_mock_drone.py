"""Behavior diagnostics must not determine whether an exercise can be sent."""
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from stage2.control_program import validate
from stage2.mock_drone import diagnose

SOURCE = (Path(__file__).resolve().parents[1]/'stage2/control.py').read_text(encoding='utf-8')


class Diagnostics(unittest.TestCase):
    def test_equivalent_python(self):
        guard = 'if cmd is not None:\n            drone.execute(cmd)'
        for source in (
            SOURCE,
            SOURCE.replace('cmd', 'point'),
            SOURCE.replace('if cmd is not None:', 'if cmd:'),
            SOURCE.replace(guard, 'if cmd is None: continue\n        drone.execute(cmd)'),
            SOURCE.replace('subscribe(lidar)', 'subscribe(tmp)').replace(
                'subscribe(odom)', 'subscribe(lidar)').replace('subscribe(tmp)', 'subscribe(odom)'),
            SOURCE.replace('drone.execute(cmd)', 'follow(drone, cmd)') +
                '\ndef follow(vehicle, point):\n    vehicle.execute(point)\n',
            SOURCE.replace('            return', '            break'),
        ):
            with self.subTest(source=source):
                results = diagnose(source.encode())
                self.assertFalse(any(errors for _,errors in results), results)

    def test_findings_do_not_fail_loader(self):
        for old, new, hint in (
            ('subscribe(odom)', 'subscribe(lidar)', '第 1 步'),
            ('drone.super.set_goal(B)', 'pass', '第 2 步'),
            ('if cmd is not None:', 'if True:', 'execute(None)'),
            ('drone.execute(cmd)', 'pass', '遗漏'),
            ('drone.land()', 'pass', '到达后'),
            ('px4.publish()', 'pass', '发布 0 次'),
            ('px4.publish()', 'px4.publish()\n        px4.publish()', '发布 2 次'),
            (', origin=px4.origin_enu', '', '位置期望 (22, 11, -33)'),
            ('cmd.velocity', 'cmd.acceleration', '速度期望'),
            ('cmd.acceleration', 'cmd.velocity', '加速度期望'),
            ('drone.execute(cmd)', 'drone.execute(undefined)', 'NameError'),
        ):
            with self.subTest(new=new, hint=hint):
                source = SOURCE.replace(old, new).encode()
                validate(source)
                results = diagnose(source)
                self.assertIn(hint, str(results))

    def test_time_limit(self):
        from stage2 import check_control
        with patch('subprocess.run', side_effect=subprocess.TimeoutExpired('worker', 4)):
            self.assertEqual(check_control.main(), 2)

    def test_advisory_worker_cannot_change_verdict(self):
        from stage2 import check_control
        for status, expected in [(0, 0), (check_control.REJECTED, 1)]:
            for failure in [subprocess.TimeoutExpired('replay', 4), subprocess.CompletedProcess([], 1)]:
                startup = subprocess.CompletedProcess([], status)
                with patch('subprocess.run', side_effect=[startup, failure]), patch('builtins.print'):
                    self.assertEqual(check_control.main(), expected)

    def test_worker_failure_is_inconclusive(self):
        from stage2 import check_control
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 1)), patch('builtins.print'):
            self.assertEqual(check_control.main(), 2)
