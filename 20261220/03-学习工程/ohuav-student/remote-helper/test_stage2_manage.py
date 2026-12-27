"""只测端口格式和图的忠实性。故意使用非课堂接线，标准解在工作站。"""
from pathlib import Path
import unittest

import common  # 学员仓根
from stage2.preview import graph, validate


class AssemblyTest(unittest.TestCase):
    def setUp(self):
        template = (common.ROOT/'stage2/manage.py').read_text(encoding='utf-8')
        self.header = template.split("    planner = Node('/planning/super/fsm_node')")[0] + \
            "    planner = Node('/planning/super/fsm_node')\n"

    def source(self, *calls):
        return (self.header + ''.join('    '+line+'\n' for line in calls)).encode()

    def test_empty_visualization_has_no_wiring(self):
        data = graph(self.source())
        self.assertEqual(len(data['nodes']), 4)
        self.assertEqual(data['links'], [])
        self.assertFalse(data['error'])

    def test_wrong_same_type_is_drawn_without_grading(self):
        source = self.source('connect(control.status_out, control.command_in)')
        validate(source)
        link, = graph(source)['links']
        self.assertEqual((link['source'],link['output'],link['target'],link['port']),
                         ('control','status_out','control','command_in'))

    def test_only_format_and_types(self):
        for line in ('connect(control.nonexistent_out, control.command_in)',
                     'connect(control.goal_in, mission.goal_out)',
                     'connect(mission.command_out, planner.goal_in)',
                     'connect(', 'raise AssertionError()'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                validate(self.source(line))

    def test_no_code_execution(self):
        data = graph(self.source() + b'\nraise AssertionError()')
        self.assertEqual(data['links'], [])
