"""Persistent input protocol, motion ordering and focus cleanup."""
import socket
import struct
import threading
import time
import unittest
from types import SimpleNamespace

from test_stream_lifecycle import ROOT, fixture, send_packet
from core.control_channel import ControlChannel, COMMAND, TOUCH, KEY, RELEASE_ALL, DOWN, MOVE, UP
from video.stream_client import VideoStreamClient
from gui.device_controller import DeviceController


class ControlTests(unittest.TestCase):
    def test_move_coalescing_retains_edges_and_release_barrier(self):
        entered, release = threading.Event(), threading.Event()
        sent, errors = [], []
        def send(kind, payload):
            sent.append((kind, struct.unpack('!II', payload[:8]), payload[8:]))
            if len(sent) == 1:
                entered.set()
                self.assertTrue(release.wait(2))
        channel = ControlChannel(send, errors.append)
        channel.start(); channel.configure(struct.pack('!II', 1, 7))
        try:
            self.assertTrue(channel.touch(DOWN, 0, 0))
            self.assertTrue(entered.wait(1))
            for x in range(100): channel.touch(MOVE, x, x)
            channel.touch(UP, 99, 99)
            channel.key(2017, True); channel.key(2017, False)
            self.assertEqual(len(channel._pending), 4)
            release.set()
            deadline = time.monotonic()+1
            while len(sent) < 5 and time.monotonic() < deadline: time.sleep(.005)
            self.assertEqual([s[1][1] for s in sent], [TOUCH, TOUCH, TOUCH, KEY, KEY])
            self.assertEqual([struct.unpack('!IIII', s[2])[0] for s in sent[:3]], [DOWN, MOVE, UP])
            self.assertEqual(struct.unpack('!IIII', sent[1][2])[2:], (99, 99))
            self.assertEqual([s[1][0] for s in sent], [1,2,3,4,5])
            self.assertEqual(channel.coalesced_moves, 99)
            channel.acknowledge(struct.pack('!IiI', 1, 0, 250))
            self.assertEqual(channel.stats()['inject_median_ms'], .25)
            self.assertFalse(channel.text('x'*4097))
            self.assertFalse(errors)
        finally:
            release.set(); channel.close()

    def test_real_stream_negotiates_control_and_receives_ack(self):
        listener = socket.socket(); listener.bind(('127.0.0.1',0)); listener.listen(1)
        stop = threading.Event(); errors = []; commands = []
        def serve():
            try:
                with listener.accept()[0] as peer:
                    peer.settimeout(.1)
                    peer.sendall(b'SCREEN_INFO:720:1280:30:1500000:h264:control=1\n')
                    buffer = b''
                    while b'\n' not in buffer: buffer += peer.recv(4096)
                    line, buffer = buffer.split(b'\n',1)
                    self.assertEqual(line,b'CONFIG_ACK:control=1')
                    send_packet(peer,10,struct.pack('!II',1,7))
                    params, packets = fixture('h264')
                    for kind, data in params.items(): send_packet(peer,kind,data)
                    for data, key in packets[:3]: send_packet(peer,3 if key else 4,data)
                    while not stop.is_set():
                        try:
                            data = peer.recv(4096)
                            if not data: break
                            buffer += data
                        except socket.timeout: continue
                        while len(buffer) >= 8:
                            kind,size = struct.unpack('!II',buffer[:8])
                            if len(buffer) < 8+size: break
                            payload,buffer = buffer[8:8+size],buffer[8+size:]
                            if kind == COMMAND:
                                sequence,operation = struct.unpack('!II',payload[:8]); commands.append(operation)
                                message = struct.pack('!II',11,12)+struct.pack('!IiI',sequence,0,100)
                                peer.sendall(message[:5]); peer.sendall(message[5:])
            except Exception as e: errors.append(e)
        thread=threading.Thread(target=serve,daemon=True); thread.start()
        client=VideoStreamClient(None)
        try:
            self.assertTrue(client.connect('127.0.0.1',listener.getsockname()[1],max_retries=1))
            self.assertTrue(client.control.available)
            self.assertTrue(client.control.touch(DOWN,123,456))
            self.assertTrue(client.control.touch(UP,123,456))
            deadline=time.monotonic()+2
            while client.control.stats().get('samples',0)<2 and time.monotonic()<deadline: time.sleep(.01)
            self.assertEqual(commands,[TOUCH,TOUCH])
            self.assertEqual(client.control.stats()['samples'],2)
        finally:
            client.disconnect(); self.assertTrue(client._cleanup_complete.wait(3))
            stop.set(); listener.close(); thread.join(2)
        self.assertFalse(errors)
        self.assertFalse(client.control.available)

    def test_pointer_moves_before_mouse_up_and_clamps_outside_canvas(self):
        events=[]
        class Channel:
            def touch(self,*args): events.append(args); return True
            def release_all(self): events.append(('release',)); return True
        canvas=SimpleNamespace(focus_set=lambda:None)
        controller=DeviceController(None)
        controller.video_canvas=canvas
        controller.set_display_resolution(800,1280,1000,640)
        controller.set_control_channel(Channel()); controller.set_input_enabled(True)
        events.clear()
        controller._on_mouse_down(SimpleNamespace(x=500,y=320))
        self.assertEqual(events[0][0],DOWN)
        controller._on_mouse_drag(SimpleNamespace(x=9000,y=-50))
        self.assertEqual(events[-1],(MOVE,65535,0))
        controller._on_mouse_up(SimpleNamespace(x=9000,y=-50))
        self.assertEqual(events[-1],(UP,65535,0))
        controller.release_inputs()
        self.assertEqual(events[-1],('release',))
        controller.set_input_enabled(False)
        count=len(events)
        controller._on_mouse_down(SimpleNamespace(x=500,y=320))
        self.assertEqual(len(events),count)
        controller.close()

    def test_invalid_capability_and_ack_fail_explicitly(self):
        channel=ControlChannel(lambda *args: None,lambda *args: None)
        with self.assertRaises(ValueError): channel.configure(struct.pack('!II',2,7))
        with self.assertRaises(ValueError): channel.acknowledge(b'bad')
        self.assertFalse(channel.touch(DOWN,0,0))

    def test_text_limits_and_key_capabilities(self):
        channel = ControlChannel(lambda *args: None, lambda *args: None)
        channel.start()
        try:
            channel.configure(struct.pack('!II', 1, 1))
            self.assertFalse(channel.key(2017, True))
            self.assertFalse(channel.text('中文'))
            channel.configure(struct.pack('!II', 1, 7))
            self.assertTrue(channel.text('中文\nASCII 😀'))
            for value in ('', '中' * 1366, 'a\0b', '\ud800'):
                self.assertFalse(channel.text(value))
            self.assertFalse(channel.key(3001, True))
        finally:
            channel.close()

    def test_queue_overflow_fails_closed_without_blocking_producer(self):
        entered, release = threading.Event(), threading.Event()
        errors = []
        def send(*args):
            entered.set()
            release.wait(2)
        channel = ControlChannel(send, errors.append)
        channel.start(); channel.configure(struct.pack('!II', 1, 7))
        try:
            self.assertTrue(channel.key(2017, True))
            self.assertTrue(entered.wait(1))
            for _ in range(128):
                self.assertTrue(channel.key(2018, True))
            self.assertFalse(channel.key(2017, False))
            self.assertFalse(channel.available)
            self.assertEqual(len(errors), 1)
            self.assertIn('队列已满', errors[0])
            self.assertFalse(channel.key(2019, True))
        finally:
            release.set(); channel.close()

    def test_missing_ack_times_out_and_stops_further_input(self):
        failed = threading.Event()
        channel = ControlChannel(lambda *args: None, lambda error: failed.set())
        channel.start(); channel.configure(struct.pack('!II', 1, 7))
        try:
            with channel._condition:
                channel._inflight[1] = (time.perf_counter()-3, time.perf_counter()-3)
                channel._condition.notify()
            self.assertTrue(failed.wait(1))
            self.assertFalse(channel.touch(DOWN, 1, 1))
        finally:
            channel.close()

    def test_shifted_key_release_and_focus_release(self):
        events = []
        class Channel:
            def key(self, *args): events.append(args); return True
            def release_all(self): events.append(('release',)); return True
        controller = DeviceController(None)
        controller.set_control_channel(Channel()); controller.set_input_enabled(True)
        events.clear()
        try:
            controller._on_key_down(SimpleNamespace(keysym='Shift_L', keycode=16, char=''))
            controller._on_key_down(SimpleNamespace(keysym='A', keycode=65, char='A'))
            controller._on_key_up(SimpleNamespace(keysym='Shift_L', keycode=16, char=''))
            controller._on_key_up(SimpleNamespace(keysym='a', keycode=65, char='a'))
            self.assertEqual(events, [(2047, True), (2017, True), (2047, False), (2017, False)])
            controller._on_key_down(SimpleNamespace(keysym='Control_L', keycode=17, char=''))
            controller.release_inputs()
            self.assertEqual(events[-1], ('release',))
            self.assertFalse(controller._pressed_keys)
        finally:
            controller.close()


if __name__ == '__main__': unittest.main()
