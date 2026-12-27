"""Real localhost TCP and PyAV decoding; no board or HDC commands."""
import contextlib
from pathlib import Path
import re
import socket
import struct
import sys
import threading
import time
import unittest

import av

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Client'))
from gui.connection_manager import ConnectionManager, ConnectionState
from video.stream_client import VideoStreamClient


def send_packet(peer, kind, data):
    peer.sendall(struct.pack('>II', kind, len(data)) + data)


def fixture(codec):
    suffix = 'h264' if codec == 'h264' else 'hevc'
    with av.open(str(ROOT / f'tests/fixtures/screen.{suffix}')) as container:
        packets = [(bytes(p), p.is_keyframe) for p in container.demux(video=0) if p.size]
    wanted = {7: 1, 8: 2} if codec == 'h264' else {32: 6, 33: 1, 34: 2}
    params = {}
    for data, _ in packets:
        for nal in re.split(rb'\x00\x00(?:\x00)?\x01', data):
            if nal:
                kind = nal[0] & 31 if codec == 'h264' else (nal[0] >> 1) & 63
                if kind in wanted:
                    params[wanted[kind]] = b'\x00\x00\x00\x01' + nal
    return params, packets


@contextlib.contextmanager
def server(mode, codec='h264'):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    listener.settimeout(5)
    finish = threading.Event()
    errors = []
    def work():
        try:
            with listener.accept()[0] as peer:
                peer.settimeout(2)
                peer.sendall(f'SCREEN_INFO:720:1280:30:1500000:{codec}\n'.encode())
                ack = b''
                while b'CONFIG_ACK\n' not in ack:
                    ack += peer.recv(1024)
                if mode == 'error':
                    data = b'screenshot permission denied (test)'
                    message = struct.pack('>II', 9, len(data)) + data
                    peer.sendall(message[:5])
                    time.sleep(.01)
                    peer.sendall(message[5:])
                else:
                    params, packets = fixture(codec)
                    for kind, data in params.items():
                        send_packet(peer, kind, data)
                    if mode == 'video':
                        for data, key in packets:
                            send_packet(peer, 3 if key else 4, data)
                            time.sleep(.03)
                finish.wait(3)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # The metadata-only test intentionally closes before any video.
        except BaseException as error:
            errors.append(error)
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1], finish
    finally:
        finish.set()
        thread.join(5)
        listener.close()
        assert not thread.is_alive()
        assert not errors, errors


class StreamLifecycleTests(unittest.TestCase):
    def test_capture_error_never_reports_connected(self):
        states = []
        class Forwarding:
            removed = []
            def remove_port_forwarding(self, local, remote):
                self.removed.append((local, remote))
            def reset_port_forwarding(self):
                pass
        forwarding = Forwarding()
        manager = ConnectionManager(forwarding, None, lambda frame: None, states.append)
        with server('error') as (port, _):
            self.assertFalse(manager.connect(port))
        self.assertIn('screenshot permission denied', manager.last_error)
        self.assertEqual(manager.state, ConnectionState.DISCONNECTED)
        self.assertNotIn(ConnectionState.CONNECTED, states)
        self.assertTrue(manager.video_client._cleanup_complete.wait(3))
        manager.prepare_connection()
        self.assertEqual(forwarding.removed, [(port, port)])

    def test_parameter_sets_without_video_are_not_ready(self):
        client = VideoStreamClient(None)
        with server('metadata', 'h265') as (port, _):
            self.assertFalse(client.connect('127.0.0.1', port, timeout=.4, max_retries=1))
        self.assertIn('第一帧', client.last_error)
        self.assertEqual(client.frame_count, 0)
        self.assertTrue(client._cleanup_complete.wait(3))

    def check_video_and_remote_disconnect(self, codec):
        states, frames = [], []
        manager = ConnectionManager(None, None, frames.append, states.append)
        with server('video', codec) as (port, finish):
            self.assertTrue(manager.connect(port))
            self.assertTrue(manager.is_connected)
            deadline = time.monotonic() + 2
            while not frames and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(frames[0].shape, (1280, 720, 3))
            finish.set()
            self.assertTrue(manager.video_client._cleanup_complete.wait(3))
            # The cleanup event starts set; wait for the remote close callback too.
            deadline = time.monotonic() + 3
            while manager.is_connected and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertFalse(manager.is_connected)
            self.assertEqual(states[-1], ConnectionState.DISCONNECTED)
            self.assertTrue(manager.last_error)
            self.assertTrue(manager.video_client._cleanup_complete.wait(3))
        # Reconnect with the same instance after its previous workers have exited.
        with server('video', codec) as (port, _):
            self.assertTrue(manager.connect(port))
            manager.video_client.disconnect()
            self.assertTrue(manager.video_client._cleanup_complete.wait(3))

    def test_h264_first_frame_disconnect_and_reconnect(self):
        self.check_video_and_remote_disconnect('h264')

    def test_h265_first_frame_disconnect_and_reconnect(self):
        self.check_video_and_remote_disconnect('h265')


if __name__ == '__main__':
    unittest.main()
