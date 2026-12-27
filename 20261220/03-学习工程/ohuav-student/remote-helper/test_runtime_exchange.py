import unittest
from unittest.mock import patch
import common
from runtime import readiness_issues
from src.uav_env import runtime_environment


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.state = {'schema_version': 1, 'group_id': '1', 'ros_domain_id': 21,
                      'board_pc_address': '192.168.100.1', 'status': 'partial',
                      'dhcp_status': 'running',
                      'students': {'student01': {'ssh_port': 22201, 'ssh_status': 'running'},
                                   'student02': {'ssh_port': 22202, 'ssh_status': 'missing_public_key'}}}
        self.env = {'GROUP_ID': '1', 'USER_ID': 'student01', 'REMOTE_PORT': '22201'}

    def test_domain_from_admin(self):
        values = runtime_environment(self.state, self.env)
        self.assertEqual(values['ROS_DOMAIN_ID'], '21')
        self.assertEqual(values['ROBOPI_PC_HOST'], '192.168.100.1')

    def test_cross_student_or_group_rejected(self):
        for key, value in [('USER_ID', 'student02'), ('GROUP_ID', '2'),
                           ('REMOTE_PORT', '22202'), ('ROS_DOMAIN_ID', '22')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                runtime_environment(self.state, {**self.env, key: value})

    def test_no_shared_private_key_fallback(self):
        with patch.object(common.Path, 'is_file', return_value=True):
            self.assertIsNone(common.key_file(self.env))

    def test_other_student_does_not_make_current_student_partial(self):
        self.assertEqual(readiness_issues(self.state, self.env), [])

    def test_current_student_and_shared_dhcp_are_checked(self):
        state = {**self.state, 'dhcp_status': 'blocked',
                 'students': {**self.state['students'],
                              'student01': {'ssh_port': 22201,
                                            'ssh_status': 'missing_public_key'}}}
        self.assertEqual(readiness_issues(state, self.env), [
            'student01 SSH 状态为 missing_public_key', 'DHCP 状态为 blocked'])


if __name__ == '__main__':
    unittest.main()
