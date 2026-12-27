"""Bounded, persistent input transport. Tk callbacks only enqueue events."""
from collections import deque
import statistics
import struct
import threading
import time

from .constants import LogLevel
from .logger import print_log

CAPABILITIES, ACK, COMMAND = 10, 11, 12
VERSION = 1
TOUCH, KEY, TEXT, RELEASE_ALL, PING = 1, 2, 3, 4, 5
DOWN, MOVE, UP, CANCEL = 1, 2, 3, 0
MAX_TEXT = 4096


class ControlChannel:
    def __init__(self, send_packet, on_error):
        self._send = send_packet
        self._on_error = on_error
        self._condition = threading.Condition()
        self._pending = deque()
        self._inflight = {}
        self._samples = deque(maxlen=300)
        self._thread = None
        self._stopped = True
        self.capabilities = 0
        self.sequence = 0
        self.coalesced_moves = 0
        self.last_error = ''
        self._last_log = 0

    @property
    def available(self):
        return not self._stopped and bool(self.capabilities & 1)

    @property
    def text_available(self):
        return self.available and bool(self.capabilities & 4)

    def start(self):
        self.close()
        with self._condition:
            self._stopped = False
            self.capabilities = 0
            self.sequence = 0
            self.coalesced_moves = 0
            self._last_log = 0
            self._samples.clear()
            self._inflight.clear()
            self.last_error = ''
            self._thread = threading.Thread(target=self._run, name='socket-input', daemon=True)
            self._thread.start()

    def configure(self, payload):
        if len(payload) != 8:
            raise ValueError('Invalid input capability message')
        version, flags = struct.unpack('!II', payload)
        if version != VERSION or flags & ~7:
            raise ValueError('Unsupported input protocol version/capabilities')
        with self._condition:
            self.capabilities = flags
        print_log(LogLevel.INFO, '设备输入', f'常驻控制通道已就绪，协议版本 {version}，能力 {flags}')

    def submit(self, operation, data=b'', move_id=None):
        if operation == TEXT and (not self.text_available or not 0 < len(data) <= MAX_TEXT or b'\0' in data):
            return False
        failure = None
        with self._condition:
            if not self.available:
                return False
            item = (operation, data, move_id, time.perf_counter())
            if move_id is not None and self._pending and self._pending[-1][2] == move_id:
                self._pending[-1] = item
                self.coalesced_moves += 1
            elif len(self._pending) >= 128:
                failure = '输入队列已满，连接已停止以释放触摸和按键'
                self._stopped = True
                self._pending.clear()
            else:
                self._pending.append(item)
            self._condition.notify()
        if failure:
            self._on_error(failure)
            return False
        return True

    def touch(self, action, x, y, finger=0):
        if action not in (CANCEL, DOWN, MOVE, UP) or not 0 <= finger < 10:
            return False
        if not 0 <= x <= 65535 or not 0 <= y <= 65535:
            return False
        return self.submit(TOUCH, struct.pack('!IIII', action, finger, x, y),
                           move_id=finger if action == MOVE else None)

    def key(self, code, pressed):
        if not self.capabilities & 2 or not 0 < code <= 3000:
            return False
        return self.submit(KEY, struct.pack('!II', 1 if pressed else 2, code))

    def text(self, text):
        try:
            data = text.encode('utf-8')
        except UnicodeError:
            return False
        return self.submit(TEXT, data)

    def release_all(self):
        with self._condition:
            self._pending.clear()
            return self.submit(RELEASE_ALL)

    def acknowledge(self, payload):
        if len(payload) != 12:
            raise ValueError('Invalid input acknowledgement')
        sequence, status, device_us = struct.unpack('!IiI', payload)
        with self._condition:
            timing = self._inflight.pop(sequence, None)
            if timing:
                queued, sent = timing
                self._samples.append(((sent - queued) * 1000, (time.perf_counter() - sent) * 1000, device_us / 1000))
            self._condition.notify()
        if status:
            self.last_error = f'设备输入失败，错误码 {status}'
            print_log(LogLevel.WARN, '设备输入', self.last_error)

    def stats(self):
        with self._condition:
            values = list(self._samples)
        if not values:
            return {}
        return {'samples': len(values), 'queue_median_ms': round(statistics.median(x[0] for x in values), 2),
                'ack_median_ms': round(statistics.median(x[1] for x in values), 2),
                'ack_p95_ms': round(sorted(x[1] for x in values)[min(len(values)-1, int(len(values)*.95))], 2),
                'inject_median_ms': round(statistics.median(x[2] for x in values), 2),
                'coalesced_moves': self.coalesced_moves}

    def _run(self):
        while True:
            error = None
            with self._condition:
                self._condition.wait_for(lambda: self._stopped or self._pending, timeout=.1)
                if self._stopped:
                    return
                now = time.perf_counter()
                if self._inflight and now - min(v[1] for v in self._inflight.values()) > 2:
                    error = '设备输入确认超时'
                if error:
                    self._stopped = True
                    self._pending.clear()
                    item = None
                elif self._pending and len(self._inflight) < 32:
                    item = self._pending.popleft()
                    self.sequence = (self.sequence + 1) & 0xffffffff or 1
                    sequence = self.sequence
                    self._inflight[sequence] = (item[3], now)
                else:
                    self._condition.wait(.01)
                    continue
            if error:
                self._on_error(error)
                return
            operation, data, _, _ = item
            try:
                self._send(COMMAND, struct.pack('!II', sequence, operation) + data)
            except (OSError, RuntimeError) as error:
                self._on_error(f'控制通道发送失败：{error}')
                return
            if now - self._last_log >= 5 and self._samples:
                self._last_log = now
                print_log(LogLevel.INFO, '设备输入', f'输入统计（确认并非画面响应）: {self.stats()}')

    def close(self):
        with self._condition:
            self._stopped = True
            self.capabilities = 0
            self._pending.clear()
            self._condition.notify_all()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(2)
        self._thread = None
