"""Per-instance ports, forwarding ownership, and two real TCP video clients.

HDC and board deployment are simulated; the video sockets and PyAV decoder are real.
"""
import contextlib
import io
import os
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_stream_lifecycle import ROOT, server
sys.path.insert(0, str(ROOT))
import launch
from core.device_manager import DeviceInfo, DeviceManager
from core.hdc_executor import HDCCommandExecutor
from core.server_manager import ServerManager
from gui.connection_manager import ConnectionManager


class ForwardingHdc:
    def __init__(self, device, rules):
        self.device_sn = device
        self.rules = rules
        self.extra_listing = ''
        self.calls = []
        self.started = []

    def execute(self, args, need_sn=True):
        self.calls.append((list(args), need_sn))
        if args == ['fport', 'ls']:
            output = ''.join(f'{device} tcp:{local} tcp:{remote} [Forward]\n'
                             for local, (device, remote) in self.rules.items())
            return {'success': True, 'stdout': output + self.extra_listing}
        if args[:2] == ['fport', 'rm']:
            local, remote = (int(value.split(':')[1]) for value in args[2:])
            assert self.rules[local] == (self.device_sn, remote)
            del self.rules[local]
        elif args[0] == 'fport':
            local, remote = (int(value.split(':')[1]) for value in args[1:])
            assert local not in self.rules
            self.rules[local] = (self.device_sn, remote)
        else:
            raise AssertionError(args)
        return {'success': True, 'stdout': 'OK'}

    def get_current_device(self):
        return self.device_sn

    def execute_async_in_process(self, args):
        self.started.append(list(args))
        return Mock()


def device_manager(device, port, rules):
    hdc = ForwardingHdc(device, rules)
    with patch.dict(os.environ, {}, clear=False):
        if port is None:
            os.environ.pop('OHSCRCPY_PORT', None)
        else:
            os.environ['OHSCRCPY_PORT'] = str(port)
        manager = DeviceManager(hdc)
    manager.current_device = DeviceInfo(device)
    return manager, hdc


class InstancePortTests(unittest.TestCase):
    def test_cli_validates_range_and_preserves_auto_default(self):
        for port in (1, 27184, 65535):
            with patch.object(launch, 'run', return_value=0) as run:
                self.assertEqual(launch.main(['--device', 'board-A', '--port', str(port)]), 0)
                self.assertEqual(run.call_args.args[0].port, port)
        with patch.object(launch, 'run', return_value=0) as run:
            launch.main(['--device', 'board-A'])
            self.assertIsNone(run.call_args.args[0].port)
        for invalid in ('0', '-1', '65536', 'abc'):
            with patch.object(launch, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    launch.main(['--device', 'board-A', '--port', invalid])
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()

    def test_launcher_passes_port_to_child_and_avoids_headless_helper_collision(self):
        calls, environments = [], []

        class Board:
            def __init__(self, executable):
                pass

            def select_device(self, device):
                self.device = device

            def run(self, *args, **kwargs):
                calls.append((self.device, args))
                output = ''
                if args[:2] == ('shell', 'cat'):
                    output = 'OHS1 listening on 127.0.0.1:18184\n'
                elif len(args) == 2 and 'echo $!' in args[1]:
                    output = '12345'
                return subprocess.CompletedProcess(args, 0, output, '')

        def child(*args, **kwargs):
            environments.append(kwargs['env'])
            return 0

        with patch.object(launch, 'Hdc', Board), patch.object(launch.shutil, 'which', return_value='/mock/hdc'), \
                patch.object(launch, 'recover_headless_desktop'), patch.object(launch.subprocess, 'call', side_effect=child), \
                patch.dict(os.environ, {'OHSCRCPY_PORT': '29999'}):
            launch.run(SimpleNamespace(device='board-A', port=18183, headless=(720, 1280), hdc='hdc'))
            launch.run(SimpleNamespace(device='board-B', port=27184, headless=None, hdc='hdc'))
            launch.run(SimpleNamespace(device='board-C', port=None, headless=None, hdc='hdc'))
        self.assertEqual(environments[0]['OHSCRCPY_DEVICE'], 'board-A')
        self.assertEqual(environments[0]['OHSCRCPY_PORT'], '18183')
        self.assertEqual(environments[1]['OHSCRCPY_PORT'], '27184')
        self.assertNotIn('OHSCRCPY_PORT', environments[2])
        self.assertTrue(any('--port 18184 ' in str(args) for _, args in calls))
        self.assertTrue(any(device == 'board-A' and args == ('shell', 'kill', '-TERM', 12345)
                            for device, args in calls))

    def test_explicit_ports_keep_values_across_reset_and_own_only_their_rules(self):
        rules = {}
        first, _ = device_manager('board-A', 27183, rules)
        second, hdc = device_manager('board-B', 27184, rules)
        self.assertEqual(first.get_port_forwarding(), 27183)
        self.assertEqual(second.get_port_forwarding(), 27184)
        self.assertTrue(first.setup_port_forwarding(27183, 27183))
        self.assertTrue(second.setup_port_forwarding(27184, 27184))
        self.assertFalse(second.remove_port_forwarding(27183, 27183))
        self.assertNotIn((['fport', 'rm', 'tcp:27183', 'tcp:27183'], True), hdc.calls)
        self.assertTrue(first.remove_port_forwarding(27183, 27183))
        first.reset_port_forwarding()
        self.assertEqual(first.get_port_forwarding(), 27183)
        self.assertEqual(rules, {27184: ('board-B', 27184)})
        self.assertTrue(second.remove_port_forwarding(27184, 27184))

    def test_cached_duplicate_port_is_rejected_without_removing_first_rule(self):
        rules = {}
        first, _ = device_manager('board-A', 27183, rules)
        second, hdc = device_manager('board-B', 27183, rules)
        self.assertEqual(first.get_port_forwarding(), 27183)
        self.assertEqual(second.get_port_forwarding(), 27183)
        self.assertTrue(first.setup_port_forwarding(27183, 27183))
        self.assertFalse(second.setup_port_forwarding(27183, 27183))
        self.assertIn('--port', second.last_error)
        self.assertFalse(second.remove_port_forwarding(27183, 27183))
        self.assertEqual(rules, {27183: ('board-A', 27183)})
        self.assertFalse(any(args[:2] == ['fport', 'rm'] for args, _ in hdc.calls))
        second.reset_port_forwarding()
        self.assertEqual(second.get_port_forwarding(), -1)

    def test_default_selection_matches_local_forward_endpoints_only(self):
        rules = {27183: ('board-A', 27183), 30000: ('board-C', 27184)}
        manager, hdc = device_manager('board-B', None, rules)
        hdc.extra_listing = 'board-C tcp:27184 tcp:29999 [Reverse]\n'
        self.assertEqual(manager.get_port_forwarding(), 27184)
        self.assertEqual(hdc.calls[0], (['fport', 'ls'], False))

    def test_hdc_zero_exit_failure_is_not_a_successful_forward(self):
        with patch.object(HDCCommandExecutor, '_find_hdc_path', return_value='/mock/hdc'):
            executor = HDCCommandExecutor('board-B')
        process = Mock(returncode=0)
        process.communicate.side_effect = [('[Empty]', ''), ('[Fail] TCP Port listen failed at tcp:27184', '')]
        with patch.dict(os.environ, {'OHSCRCPY_PORT': '27184'}):
            manager = DeviceManager(executor)
        manager.current_device = DeviceInfo('board-B')
        with patch('core.hdc_executor.subprocess.Popen', return_value=process):
            self.assertFalse(manager.setup_port_forwarding(27184, 27184))
        self.assertIn('TCP Port listen failed', manager.last_error)
        self.assertFalse(manager.remove_port_forwarding(27184, 27184))

    def test_two_real_video_clients_use_separate_ports_and_disconnect_independently(self):
        rules = {}
        with server('video', 'h264') as (port_a, _), server('video', 'h265') as (port_b, _):
            first, hdc_a = device_manager('board-A', port_a, rules)
            second, hdc_b = device_manager('board-B', port_b, rules)
            connections = []
            try:
                for device, hdc, port in ((first, hdc_a, port_a), (second, hdc_b, port_b)):
                    self.assertEqual(device.get_port_forwarding(), port)
                    board_server = ServerManager('default', hdc)
                    with patch.object(board_server, 'prepare_server'), \
                            patch.object(board_server, 'check_server_running', return_value=True):
                        self.assertTrue(board_server.start_server(port))
                    self.assertIn(['shell', '/data/local/tmp/ohscrcpy_server', '-p', str(port)], hdc.started)
                    self.assertTrue(device.setup_port_forwarding(port, port))
                    connection = ConnectionManager(device, hdc, lambda frame: None)
                    connections.append(connection)
                    self.assertTrue(connection.connect(port))
                    self.assertGreater(connection.video_client.frame_count, 0)
                connections[0].disconnect()
                self.assertNotIn(port_a, rules)
                self.assertEqual(rules[port_b], ('board-B', port_b))
                self.assertTrue(connections[1].is_connected)
                self.assertGreater(connections[1].video_client.frame_count, 0)
                self.assertEqual(first.get_port_forwarding(), port_a)
            finally:
                for connection in connections:
                    connection.disconnect()
        self.assertEqual(rules, {})


if __name__ == '__main__':
    unittest.main()
