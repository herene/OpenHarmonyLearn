"""4.1 仅用临时目录和模拟响应，不访问 GPU、SSH、ROS 或板卡。"""
import base64
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from stage4 import jev


class LessonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_jev_question_from_laptop_to_terminal(self):
        self.enterContext(patch.object(sys, 'path', [str(jev.ROOT/'remote-helper'), *sys.path]))
        question = '要不要吃掉 "最后一块" 披萨？'
        options = ['吃掉', '先问问', '留到明天']

        def ssh(argv, input, **kwargs):
            self.assertEqual(argv[-1], 'python3 stage4/jev.py')
            self.assertEqual(json.loads(input), dict(question=question, options=options))
            result = dict(index=1, probabilities=[.2, .7, .1])
            return SimpleNamespace(returncode=0, stdout=json.dumps(result).encode())

        with patch('common.connection', return_value=([], 'host')), \
                patch('common.workspace_command', side_effect=lambda cmd:cmd), \
                patch.object(jev.subprocess, 'run', side_effect=ssh):
            self.assertEqual(jev.ask_jev(question, options), options[1])
            self.assertIn('▶ B   70.0%', self.output.getvalue())
            self.assertIn('Jev 选择了 B · 先问问', self.output.getvalue())

    def test_jev_incomplete_exercise_stays_on_laptop(self):
        with patch.object(jev.subprocess, 'run') as run:
            for question, options in [('', ['a','b']), ('?', ['a']), ('?', ['a', ' ']),
                                      ('?', ['a',' a']), ('?', list(map(str, range(17))))]:
                with self.assertRaises(SystemExit):
                    jev.ask_jev(question, options)
            run.assert_not_called()
        jev.validate('?', list(map(str, range(16))))

    def test_dashboard_relays_only_personal_state_and_preview(self):
        from stage4.framework.webui import make_handler
        relay = {'/api/preview': ('"abc"', b'{"preview":{},"run_id":"my-run"}')}
        for route, etag, status in [('/api/preview', '', 200), ('/api/preview', '"abc"', 304),
                                    ('/api/state', '', 503), ('/other', '', 404)]:
            handler = object.__new__(make_handler(relay))
            handler.path = route
            handler.headers = {'If-None-Match': etag}
            handler.wfile = io.BytesIO()
            handler.send_response = handler.send_error = Mock()
            handler.send_header = handler.end_headers = Mock()
            handler.do_GET()
            handler.send_response.assert_called_once_with(status)
            if status == 200:
                self.assertEqual(json.loads(handler.wfile.getvalue())['run_id'], 'my-run')
            else:
                self.assertEqual(handler.wfile.getvalue(), b'')

    def test_laptop_requests_personal_workspace_detection(self):
        self.enterContext(patch.object(sys, 'path', [str(jev.ROOT/'remote-helper'), *sys.path]))
        import importlib.util
        spec = importlib.util.spec_from_file_location('laptop_dino', jev.ROOT/'remote-helper/dino.py')
        laptop = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(laptop)
        image = jev.ROOT/'stage4/assets/pickup.png'
        user = 'student02'
        prompt = 'a truck. "test"'
        def ssh(argv, input, **kw):
            self.assertNotIn(prompt, argv[-1])
            self.assertEqual(argv[-1], 'python3 stage4/dino.py detect')
            request = json.loads(input)
            self.assertEqual(request['prompt'], prompt)
            self.assertEqual(base64.b64decode(request['image']), image.read_bytes())
            reply = dict(result=dict(width=344, height=190, detections=boxes), elapsed=.1, user=user)
            return SimpleNamespace(returncode=0, stdout=json.dumps(reply).encode())
        self.enterContext(patch.object(laptop, 'connection', return_value=([], user+'@host')))
        self.enterContext(patch.object(laptop, 'student_id', return_value=user))
        self.enterContext(patch.object(laptop, 'workspace_command', side_effect=lambda cmd:cmd))
        self.enterContext(patch.object(laptop.subprocess, 'run', side_effect=ssh))
        for boxes in ([], [dict(box_xyxy=[1, 2, 40, 50], label='truck & car', score=.92)]):
            path = self.root/f'{len(boxes)}.svg'
            with patch.object(sys, 'argv', ['dino.py','--image',str(image),'--prompt',prompt,'--output',str(path)]):
                self.assertEqual(laptop.main(), 0)
                with self.assertRaisesRegex(ValueError, '新的'):
                    laptop.main()
            svg = ET.parse(path)
            self.assertEqual(base64.b64decode(svg.find('{*}image').get('href').split(',')[1]), image.read_bytes())
            self.assertEqual(len(svg.findall('{*}rect[@fill-opacity]')), len(boxes))
            if boxes:
                self.assertEqual(svg.find('{*}text').text, 'truck & car 0.920')
