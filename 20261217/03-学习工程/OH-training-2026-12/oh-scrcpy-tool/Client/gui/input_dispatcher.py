"""Serialize HDC input outside the Tk thread; discard pending input on disconnect."""
from collections import deque
import threading

from core import LogLevel, print_log


class InputDispatcher:
    def __init__(self, executor):
        self.executor = executor
        self._pending = deque()
        self._condition = threading.Condition()
        self._enabled = False
        self._closed = False
        self.worker = None

    def set_enabled(self, enabled):
        with self._condition:
            self._enabled = enabled and self.executor is not None and not self._closed
            if not self._enabled:
                self._pending.clear()

    def submit(self, args):
        with self._condition:
            if not self._enabled:
                return False
            # Capture the target now: device selection can change before execution.
            target = self.executor.device_sn
            command = ['-t', target, *args] if target else list(args)
            self._pending.append(command)
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, name='hdc-input', daemon=True)
                self.worker.start()
            self._condition.notify()
            return True

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._pending)
                if self._closed:
                    return
                command = self._pending.popleft()
            try:
                result = self.executor.execute(command, need_sn=False)
                if not result['success']:
                    print_log(LogLevel.WARN, '设备输入',
                              f"HDC 输入失败: {result.get('error') or result.get('stderr') or command}")
            except Exception as error:
                print_log(LogLevel.ERROR, '设备输入', f'HDC 输入执行失败: {error}')

    def close(self):
        with self._condition:
            self._closed = True
            self._enabled = False
            self._pending.clear()
            self._condition.notify()
