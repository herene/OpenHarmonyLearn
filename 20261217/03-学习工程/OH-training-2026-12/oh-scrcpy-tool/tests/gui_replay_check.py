"""Render a local prerecorded HEVC stream, then verify the visible disconnect state."""
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageGrab
from test_stream_lifecycle import server, ROOT
from gui.main_window import MainWindow
from gui.connection_manager import ConnectionManager
from gui.device_controller import DeviceController
from gui.video_display import VideoDisplay

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
with patch.object(MainWindow, '_init_components_async', lambda self: None):
    app = MainWindow()
app.device_controller = DeviceController(None)
app.device_controller.bind_video_canvas(app.video_canvas)
app.video_display = VideoDisplay(app.root, app.video_canvas, app.device_controller, app.performance_label)
app.connection_manager = ConnectionManager(None, None, app.video_display.on_frame_decoded,
                                           app._on_connection_state_changed)
app.video_display.connection_manager = app.connection_manager
app.video_client = app.connection_manager.video_client
result = {'scope': 'localhost HEVC replay in a real Tk GUI; no board capture or HDC'}
deadline = time.monotonic() + 12
phase = 'waiting'
failure = []
app.root.report_callback_exception = lambda *error: failure.append(str(error))

with server('video', 'h265') as (port, finish):
    def connect():
        if app.connection_manager.connect(port):
            app.root.after(0, app._show_connected_video, SimpleNamespace(sn='LOCAL_REPLAY_NO_BOARD'))
    threading.Thread(target=connect, daemon=True).start()

    def check():
        global phase
        if time.monotonic() > deadline:
            failure.append(f'GUI check timed out in phase {phase}')
            app.root.destroy()
            return
        if phase == 'waiting' and app.video_display.displayed_frames > 0 and app.is_connected:
            result['decoded_shape'] = list(app.video_display.current_frame.shape)
            result['connected_label'] = app.connection_status_label.cget('text')
            assert result['connected_label'] == '已连接'
            ImageGrab.grab().save(output / 'localhost-hevc-connected.png')
            phase = 'closing'
            finish.set()
        elif phase == 'closing' and not app.is_connected:
            result['disconnected_label'] = app.connection_status_label.cget('text')
            result['error_message'] = app.connection_manager.last_error
            assert result['disconnected_label'] == '视频流中断'
            assert result['error_message']
            assert all(app.video_canvas.type(item) != 'image' for item in app.video_canvas.find_all())
            app.root.update_idletasks()
            ImageGrab.grab().save(output / 'localhost-hevc-disconnected.png')
            app.root.destroy()
            return
        app.root.after(50, check)
    app.root.after(50, check)
    app.run()
app.video_client.disconnect()
assert app.video_client._cleanup_complete.wait(3)
assert not failure, failure
(output / 'gui-replay-check.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False))
