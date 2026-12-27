"""Headless recovery regression tests with simulated device commands and time."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from xpbdp_bootstrap import desktop_windows, recover_headless_desktop


RECONNECTED = ("Headless output reconnected: screen=0\n"
               "Using existing default display=0, size=720x1280\n")
CREATED = ("Headless default screen created: screen=0\n"
           "Headless display ready: display=0, size=720x1280\n")
# Actual failing board layout: only Launcher, ScreenLock and the app exist.
# The unrelated foreground application's PID must never be signalled.
MISSING_BARS = """
WindowName           DisplayId Pid     WinId Type Mode Flag ZOrd Orientation [ x    y    w    h    ]
audioplayer0         0         13860   11    1    1    0    1    0           [ 0    0    720  1280 ]
EntryView            0         3276    8     2001 1    0    0    8           [ 0    0    720  1280 ]
ScreenLockWindow     0         3291    7     2110 1    0    -1   0           [ 0    0    720  1280 ]
RecentView           0         3276    9     2115 1    0    -1   0           [ 0    0    0    0    ]
Focus window: 11
total window num: 4
"""
HEALTHY_ROWS = (
    ("EntryView", 3276, 720, 1280),
    ("SystemUi_StatusBar", 3291, 720, 72),
    ("SystemUi_NavigationB", 3291, 720, 72),
)


def window_dump(rows=HEALTHY_ROWS, display_id=0):
    return ("WindowName DisplayId Pid WinId Type Mode Flag ZOrd Orientation [ x y w h ]\n"
            + "".join(f"{name} {display_id} {pid} 1 2001 1 0 -1 0 [ 0 0 {width} {height} ]\n"
                      for name, pid, width, height in rows)
            + f"total window num: {len(rows)}\n")


class Board:
    def __init__(self, before=MISSING_BARS, after=None, pids=None):
        self.before = list(before) if isinstance(before, list) else [before]
        self.after = [window_dump()] if after is None else (
            list(after) if isinstance(after, list) else [after])
        self.pids = {"com.ohos.systemui": "3291", "com.ohos.launcher": "3276"}
        if pids:
            self.pids.update(pids)
        self.calls, self.signals = [], []
        self.post_restart_inspections = 0

    def run(self, *args, **kwargs):
        self.calls.append(args)
        if args == ("shell", "hidumper", "-s", "WindowManagerService", "-a", "-a"):
            dumps = self.after if self.signals else self.before
            output = dumps.pop(0) if len(dumps) > 1 else dumps[0]
            if self.signals:
                self.post_restart_inspections += 1
        elif args[:2] == ("shell", "pidof"):
            output = self.pids[args[2]]
        elif args[:3] == ("shell", "kill", "-TERM"):
            self.signals.append(args[3:])
            output = ""
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, 0, output, "")


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class HeadlessRecoveryTests(unittest.TestCase):
    def recover(self, board, log=RECONNECTED):
        clock = Clock()
        with patch("xpbdp_bootstrap.time.monotonic", clock.monotonic), \
                patch("xpbdp_bootstrap.time.sleep", clock.sleep), \
                contextlib.redirect_stdout(io.StringIO()):
            recover_headless_desktop(board, log)

    def test_actual_board_missing_bars_restarts_only_systemui(self):
        for log in (CREATED, RECONNECTED):
            with self.subTest(log=log):
                board = Board()
                self.recover(board, log)
                self.assertEqual(board.signals, [(3291,)])
                self.assertNotIn(("shell", "pidof", "com.ohos.launcher"), board.calls)
                self.assertGreater(board.post_restart_inspections, 0)

    def test_healthy_windows_do_not_restart_even_when_hidden(self):
        board = Board(before=window_dump())
        self.recover(board)
        self.assertEqual(len(board.calls), 1)
        self.assertFalse(board.signals)

    def test_no_headless_marker_or_display_id_does_not_touch_device(self):
        for log in ("", "Using existing default display=0, size=720x1280",
                    "Headless output reconnected: screen=0"):
            with self.subTest(log=log):
                board = Board()
                self.recover(board, log)
                self.assertFalse(board.calls)

    def test_each_missing_window_restarts_only_its_owner(self):
        for name, pid, _, _ in HEALTHY_ROWS:
            with self.subTest(window=name):
                board = Board(before=window_dump([row for row in HEALTHY_ROWS if row[0] != name]))
                self.recover(board)
                self.assertEqual(board.signals, [(pid,)])

    def test_each_zero_dimension_restarts_only_its_owner(self):
        for name, pid, _, _ in HEALTHY_ROWS:
            for size in ((0, 0), (0, 72), (720, 0)):
                with self.subTest(window=name, size=size):
                    rows = [(n, p, *size) if n == name else (n, p, w, h)
                            for n, p, w, h in HEALTHY_ROWS]
                    board = Board(before=window_dump(rows))
                    self.recover(board)
                    self.assertEqual(board.signals, [(pid,)])

    def test_all_zero_windows_restart_both_processes_once(self):
        board = Board(before=window_dump([(name, pid, 0, 0) for name, pid, _, _ in HEALTHY_ROWS]))
        self.recover(board)
        self.assertEqual(board.signals, [(3276, 3291)])

    def test_all_missing_windows_use_process_lookup(self):
        board = Board(before=window_dump([]))
        self.recover(board)
        self.assertEqual(board.signals, [(3276, 3291)])

    def test_startup_grace_period_allows_windows_to_initialize(self):
        board = Board(before=[MISSING_BARS, MISSING_BARS, window_dump()])
        self.recover(board)
        self.assertEqual(len(board.calls), 3)
        self.assertFalse(board.signals)

    def test_recovery_waits_for_navigation_bar_too(self):
        board = Board(after=[MISSING_BARS, window_dump(HEALTHY_ROWS[:2]), window_dump()])
        self.recover(board)
        self.assertEqual(board.post_restart_inspections, 3)
        self.assertEqual(board.signals, [(3291,)])

    def test_unrecovered_navigation_bar_times_out_without_repeated_restart(self):
        board = Board(after=window_dump(HEALTHY_ROWS[:2]))
        with self.assertRaisesRegex(RuntimeError, "timed out.*SystemUi_NavigationB.*missing"):
            self.recover(board)
        self.assertEqual(board.signals, [(3291,)])

    def test_invalid_dump_is_not_treated_as_missing_windows(self):
        for dump in ("", "The arguments are illegal", "[Fail] device disconnected"):
            with self.subTest(dump=dump):
                board = Board(before=dump)
                with self.assertRaisesRegex(RuntimeError, "invalid WindowManagerService dump"):
                    self.recover(board)
                self.assertEqual(len(board.calls), 1)
                self.assertFalse(board.signals)

    def test_missing_ambiguous_or_invalid_process_id_never_sends_signal(self):
        for pid in ("", "0", "1", "-1", "3291 4000", "[Fail] device disconnected"):
            with self.subTest(pid=pid):
                board = Board(pids={"com.ohos.systemui": pid})
                with self.assertRaisesRegex(RuntimeError, "Cannot identify.*com.ohos.systemui"):
                    self.recover(board)
                self.assertFalse(board.signals)

    def test_all_process_ids_are_resolved_before_any_restart(self):
        board = Board(before=window_dump([]), pids={"com.ohos.systemui": ""})
        with self.assertRaises(RuntimeError):
            self.recover(board)
        self.assertFalse(board.signals)

    def test_other_display_windows_do_not_satisfy_recovery(self):
        board = Board(before=MISSING_BARS + window_dump(display_id=1))
        self.recover(board)
        self.assertEqual(board.signals, [(3291,)])

    def test_dump_accepts_full_navigation_name_and_filters_display(self):
        full_name = window_dump().replace("SystemUi_NavigationB ", "SystemUi_NavigationBar ")
        board = Board(before=full_name)
        self.recover(board)
        self.assertFalse(board.signals)
        self.assertEqual(desktop_windows(MISSING_BARS, 0)["ScreenLockWindow"], (3291, 720, 1280))
        self.assertEqual(desktop_windows(MISSING_BARS, 1), {})


if __name__ == "__main__":
    unittest.main()
