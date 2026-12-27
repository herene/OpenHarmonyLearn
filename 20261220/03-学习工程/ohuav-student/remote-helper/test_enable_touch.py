"""Offline Stage 0 USB tests. Never connect to hardware."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enable_tcp
import robopi_touch as touch


SN = 'a' * 32


class TouchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.local = self.root/'local.json'
        self.local.write_text(json.dumps({'board_serial': 'old', 'other': 1}))
        self.board = touch.Board('course-hdc', SN)
        for target in (patch.object(touch, 'HOME', self.root),
                       patch('laptop_tools.LOCAL', self.local),
                       patch.object(enable_tcp, 'hdc_command', return_value='course-hdc'),
                       patch.object(touch.time, 'sleep')):
            target.start()
            self.addCleanup(target.stop)
        self.run = self.replace(subprocess, 'run')
        self.run.return_value = subprocess.CompletedProcess([], 0, SN + ' USB Connected\n', '')

    def replace(self, obj, name):
        target = patch.object(obj, name)
        self.addCleanup(target.stop)
        return target.start()

    def test_tcp_only_does_not_probe_boot_partition(self):
        with patch.object(touch, 'Board') as board:
            enable_tcp.main(['--tcp-only'])
            board.assert_not_called()
        self.assertEqual(self.run.call_count, 2)
        self.assertEqual(self.run.call_args.args[0], ['course-hdc', '-t', SN, 'tmode', 'port', '8710'])
        self.assertEqual(json.loads(self.local.read_text()), {'board_serial': SN, 'other': 1})

    def test_configure_selected_board_before_tmode(self):
        events = []
        def command(args, **kwargs):
            events.append(args)
            return subprocess.CompletedProcess([], 0, f'{SN} USB Connected\nother USB Connected\n', '')
        self.run.side_effect = command
        with patch.object(touch.Board, 'enable', autospec=True,
                          side_effect=lambda b: events.append((b.hdc, b.serial))):
            enable_tcp.main([SN])
        self.assertEqual(events[1], ('course-hdc', SN))
        self.assertEqual(events[-1], ['course-hdc', '-t', SN, 'tmode', 'port', '8710'])

    def test_failure_or_missing_usb_does_not_change_mode_or_serial(self):
        with patch.object(touch.Board, 'enable') as enable, patch.object(touch.Board, 'online', return_value=False):
            enable.side_effect = [RuntimeError('写入结果未确认'), None]
            for message in ['写入结果未确认', '未找到原 USB 板']:
                with self.assertRaisesRegex(ValueError, message):
                    enable_tcp.main([])
        self.assertEqual(enable_tcp.board_serial(), 'old')
        self.assertTrue(all(c.args[0][1:] == ['list', 'targets', '-v'] for c in self.run.call_args_list))

    def test_enabled_and_unknown_are_never_written(self):
        self.board.inspect = Mock(return_value=('boot', 'full'))
        self.board.shell = Mock(side_effect=[touch.ENABLED + '  -', 'unknown'])
        self.board.verify = Mock()
        self.board.update = Mock()
        self.board.enable()
        self.board.verify.assert_called_once()
        with self.assertRaisesRegex(RuntimeError, '不支持'):
            self.board.enable()
        self.board.update.assert_not_called()

    def test_stock_requires_explicit_confirmation(self):
        self.board.inspect = Mock(return_value=('boot', 'full'))
        self.board.shell = Mock(return_value=touch.BASE + '  -')
        self.board.update = Mock()
        with patch('builtins.input', side_effect=['', 'yes']):
            self.board.enable()
            self.board.update.assert_not_called()
            self.board.enable()
        self.board.update.assert_called_once_with('full')

    def test_wrong_serial_and_bad_backup_stop_before_write(self):
        self.board.shell = Mock(return_value='b'*32)
        with self.assertRaisesRegex(RuntimeError, '板号不符'):
            self.board.inspect()
        self.board.inspect = Mock(return_value=('boot', 'original'))
        self.board.call = Mock()
        with patch.object(touch, 'digest', return_value='different'), self.assertRaisesRegex(RuntimeError, '备份'):
            self.board.update('original')
        self.assertEqual(self.board.call.call_count, 1)
        self.assertEqual(self.board.call.call_args.args[:2], ('file', 'recv'))

    def test_reboot_requires_new_boot_id_matching_partition_and_registration(self):
        self.board.online = Mock(side_effect=[False, True, True])
        self.board.shell = Mock(side_effect=['old', 'new', 'true'])
        self.board.inspect = Mock(return_value=('new', 'updated'))
        self.board.verify = Mock()
        self.board.wait_boot('old', 'updated')
        self.board.verify.assert_called_once()
        self.board.online = Mock(return_value=True)
        self.board.shell = Mock(side_effect=['new', 'true'])
        with self.assertRaisesRegex(RuntimeError, '校验不一致'):
            self.board.wait_boot('old', 'wrong')
        self.board.verify.assert_called_once()

    def test_update_checks_backup_and_reboot_before_tcp(self):
        old_id, new_id = '1' * 36, '2' * 36
        original, updated = 'a' * 64, 'b' * 64
        events = []
        def command(args, **kwargs):
            self.assertEqual(args[0], 'course-hdc')
            reply = ''
            if args[1] == 'list':
                reply = SN + ' USB Connected'
            else:
                self.assertEqual(args[1:3], ['-t', SN])
                if args[3] == 'shell':
                    script = args[4]
                    if 'conv=notrunc' in script:
                        self.assertIn(SN, script)
                        self.assertIn(old_id, script)
                        self.assertIn(original, script)
                        self.assertIn(updated, script)
                        events.append('write')
                    elif 'count=64' in script:
                        reply = touch.BASE + '  -'
                    elif 'sha256sum' in script:
                        boot = new_id if 'reboot' in events else old_id
                        digest = updated if 'write' in events else original
                        reply = boot + '\n' + digest + '  ' + touch.DEVICE
                    elif 'bootevent' in script:
                        reply = 'true'
                    elif 'boot_id' in script:
                        reply = new_id
                    elif 'hidumper' in script:
                        events.append('verify')
                    elif script.startswith('set -e\nparam get ohos.boot.sn'):
                        reply = SN
                    reply += '\n' + script.split('echo ')[-1] + '\n'
                elif args[3] == 'file':
                    events.append(args[4])
                elif args[3:] == ['target', 'boot']:
                    events.append('reboot')
                elif args[3:] == ['tmode', 'port', '8710']:
                    events.append('tcp')
                else:
                    self.fail(args)
            return subprocess.CompletedProcess(args, 0, reply, '')
        self.run.side_effect = command
        with patch('builtins.input', return_value='yes'), patch.object(touch, 'digest', return_value=original), \
                patch.object(touch, 'make_image', return_value=updated), patch.object(touch, 'ranges', return_value=[[1, 2]]):
            enable_tcp.main([])
        self.assertEqual(events, ['recv', 'send', 'write', 'reboot', 'verify', 'tcp'])
        self.assertEqual(enable_tcp.board_serial(), SN)

    def test_unconfirmed_write_never_reboots(self):
        self.board.inspect = Mock(return_value=('boot', 'original'))
        self.board.call = Mock()
        self.board.shell = Mock(side_effect=['', '', RuntimeError('写入中断'), ''])
        with patch.object(touch, 'digest', return_value='original'), patch.object(touch, 'ranges', return_value=[[1, 2]]), \
                patch.object(touch, 'make_image', return_value='new'), self.assertRaisesRegex(RuntimeError, '写入中断'):
            self.board.update('original')
        self.assertEqual([c.args[0] for c in self.board.call.call_args_list], ['file', 'file'])

    def test_packaged_delta_is_intact(self):
        self.assertEqual(touch.sha(touch.PATCH.read_bytes()), touch.DELTA)


if __name__ == '__main__':
    unittest.main()
