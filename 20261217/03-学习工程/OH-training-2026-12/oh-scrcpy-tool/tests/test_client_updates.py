"""Input concurrency and latest decoded image behavior; no HDC or board required."""
import threading
import unittest

from test_stream_lifecycle import ROOT
from gui.device_controller import DeviceController
from video.stream_client import VideoStreamClient


class BlockingHdc:
    def __init__(self):
        self.device_sn = 'board-A'
        self.started = threading.Event()
        self.release = threading.Event()
        self.two_calls = threading.Event()
        self.calls = []
        self.threads = []

    def execute(self, args, need_sn=True):
        self.calls.append((list(args), need_sn))
        self.threads.append(threading.get_ident())
        self.started.set()
        if len(self.calls) == 1:
            assert self.release.wait(3), 'test did not release blocked HDC'
        if len(self.calls) == 2:
            self.two_calls.set()
        return {'success': True}


class ClientUpdateTests(unittest.TestCase):
    def test_input_returns_while_hdc_waits_and_keeps_order_and_target(self):
        hdc = BlockingHdc()
        controller = DeviceController(hdc)
        controller.set_input_enabled(True)
        try:
            self.assertTrue(controller.home_key())
            self.assertTrue(hdc.started.wait(1))
            self.assertFalse(hdc.release.is_set())
            self.assertNotEqual(hdc.threads[0], threading.get_ident())
            self.assertTrue(controller.send_tap(10, 20))
            hdc.device_sn = 'board-B'
            hdc.release.set()
            self.assertTrue(hdc.two_calls.wait(1))
            self.assertEqual(hdc.calls[0], (['-t', 'board-A', 'shell', 'uinput', '-K', '-d', '1', '-u', '1'], False))
            self.assertEqual(hdc.calls[1], (['-t', 'board-A', 'shell', 'uinput', '-T', '-d', '10', '20', '-u', '10', '20'], False))
            self.assertEqual(hdc.threads[0], hdc.threads[1])
        finally:
            hdc.release.set()
            controller.close()
            controller.input_dispatcher.worker.join(1)
        self.assertFalse(controller.input_dispatcher.worker.is_alive())

    def test_disconnect_cancels_pending_input_before_new_device(self):
        hdc = BlockingHdc()
        controller = DeviceController(hdc)
        controller.set_input_enabled(True)
        try:
            self.assertTrue(controller.home_key())
            self.assertTrue(hdc.started.wait(1))
            self.assertTrue(controller.back_key())
            controller.reset()
            self.assertFalse(controller.send_tap(30, 40))
            hdc.device_sn = 'board-B'
            controller.set_input_enabled(True)
            self.assertTrue(controller.volume_up())
            hdc.release.set()
            self.assertTrue(hdc.two_calls.wait(1))
            self.assertEqual(len(hdc.calls), 2)
            self.assertEqual(hdc.calls[1][0], ['-t', 'board-B', 'shell', 'uinput', '-K', '-d', '16', '-u', '16'])
        finally:
            hdc.release.set()
            controller.close()
            controller.input_dispatcher.worker.join(1)

    def test_close_discards_waiting_commands(self):
        hdc = BlockingHdc()
        controller = DeviceController(hdc)
        controller.set_input_enabled(True)
        self.assertTrue(controller.home_key())
        self.assertTrue(hdc.started.wait(1))
        self.assertTrue(controller.back_key())
        controller.close()
        self.assertFalse(controller.home_key())
        hdc.release.set()
        controller.input_dispatcher.worker.join(1)
        self.assertEqual(len(hdc.calls), 1)
        self.assertFalse(controller.input_dispatcher.worker.is_alive())

    def test_display_queue_keeps_latest_and_calls_every_decode_callback(self):
        callbacks = []
        client = VideoStreamClient(None, on_frame_decoded=callbacks.append)
        client.raw_frame_queue.put(('compressed-reference-frame', False, 1))
        for frame in range(100):
            client._publish_decoded_frame(frame)
        self.assertEqual(client.frame_queue.qsize(), 1)
        self.assertEqual(client.get_current_frame(), 99)
        self.assertIsNone(client.get_current_frame())
        self.assertEqual(callbacks, list(range(100)))
        self.assertEqual(client.dropped_display_frames, 99)
        self.assertEqual(client.raw_frame_queue.get_nowait(), ('compressed-reference-frame', False, 1))


if __name__ == '__main__':
    unittest.main()
