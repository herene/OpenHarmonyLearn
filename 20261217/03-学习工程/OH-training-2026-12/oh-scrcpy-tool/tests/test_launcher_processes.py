"""Distinguish real leftover processes from HDC transport error output."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import launch


def result(stdout='', stderr='', code=0):
    return subprocess.CompletedProcess(['hdc'], code, stdout, stderr)


class ProcessCheckTests(unittest.TestCase):
    def test_empty_pidof_with_either_no_match_exit_code_is_not_a_conflict(self):
        for code in (0, 1):
            board = Mock()
            board.run.return_value = result(code=code)
            self.assertEqual(launch.running_pids(board, 'scrcpyoh_server'), [])

    def test_real_pids_are_preserved(self):
        board = Mock()
        board.run.return_value = result('2409 3001\n')
        self.assertEqual(launch.running_pids(board, 'ohscrcpy_headless_holder'), ['2409', '3001'])

    def test_transport_error_with_zero_exit_is_not_a_process(self):
        for output in ('[Fail][E001005] Device not found or connected', '[Error] connection lost'):
            board = Mock()
            board.run.return_value = result(output)
            with self.assertRaisesRegex(RuntimeError, 'Could not check board processes.*Connected'):
                launch.running_pids(board, 'scrcpyoh_server')

    def test_invalid_or_dangerous_pid_output_is_rejected(self):
        for output in ('0', '1', '-1', '2409; reboot', '１２３', 'pidof: permission denied'):
            board = Mock()
            board.run.return_value = result(output)
            with self.assertRaises(RuntimeError):
                launch.running_pids(board, 'ohscrcpy_server')

    def test_stderr_and_unexpected_exit_status_are_not_no_match(self):
        for response in (result(stderr='USB failure'), result(code=2), result('2409', code=1)):
            board = Mock()
            board.run.return_value = response
            with self.assertRaises(RuntimeError):
                launch.running_pids(board, 'ohscrcpy_server')

    def run_launcher(self, board, headless=True, child_error=None):
        args = SimpleNamespace(device='board-A', port=27183,
                               headless=(720, 1280) if headless else None, hdc='hdc')
        with patch.object(launch, 'Hdc', return_value=board), \
                patch.object(launch.shutil, 'which', return_value='/mock/hdc'), \
                patch.object(launch.subprocess, 'call', side_effect=child_error, return_value=0), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            launch.run(args)

    def test_disconnected_headless_probe_reports_connection_error_before_deploy(self):
        board = Mock(device='board-A')
        board.run.side_effect = [result(), result(), result('[Fail][E001005] Device not found or connected')]
        with self.assertRaisesRegex(RuntimeError, 'Could not check board processes'):
            self.run_launcher(board)
        self.assertFalse(any(call.args[0] == 'file' for call in board.run.call_args_list))

    def test_real_leftover_pid_is_reported_and_not_automatically_killed(self):
        board = Mock(device='board-A')
        board.run.side_effect = [result(), result(), result('2409')]
        with self.assertRaisesRegex(RuntimeError, r'headless helper.*PID: 2409'):
            self.run_launcher(board)
        self.assertFalse(any(call.args[:2] == ('shell', 'kill') for call in board.run.call_args_list))

    def test_cleanup_disconnect_never_passes_error_text_to_kill(self):
        board = Mock(device='board-A')
        board.run.side_effect = [result(), result(), result(), result(), result('server version'),
                                 result('[Fail] Device not found or connected')]
        with self.assertRaisesRegex(RuntimeError, 'original client failure'):
            self.run_launcher(board, headless=False, child_error=RuntimeError('original client failure'))
        self.assertFalse(any(call.args[:2] == ('shell', 'kill') for call in board.run.call_args_list))


if __name__ == '__main__':
    unittest.main()
