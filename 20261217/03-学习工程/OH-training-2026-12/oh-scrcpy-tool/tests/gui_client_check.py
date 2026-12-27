"""Real Tk/HEVC replay: responsive input, idle rendering, resize, and reconnect.

The input executor deliberately blocks on an Event; it never invokes HDC.
"""
import contextlib
import json
from pathlib import Path
import sys
import threading
import time
import traceback
from types import SimpleNamespace
from unittest.mock import patch
from tkinter import ttk

from PIL import ImageGrab
from test_stream_lifecycle import server
from test_client_updates import BlockingHdc
from gui.main_window import MainWindow
from gui.connection_manager import ConnectionManager
from gui.device_controller import DeviceController
from gui.video_display import VideoDisplay

output = Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=True)
with patch.object(MainWindow, '_init_components_async', lambda self: None):
    app = MainWindow()
hidden = '--hidden' in sys.argv[2:]
if hidden:
    app.root.attributes('-alpha', 0.0)
hdc = BlockingHdc()
app.device_controller = DeviceController(hdc)
app.device_controller.bind_video_canvas(app.video_canvas)
app.video_display = VideoDisplay(app.root, app.video_canvas, app.device_controller, app.performance_label)
app.connection_manager = ConnectionManager(None, None, app.video_display.on_frame_decoded,
                                           app._on_connection_state_changed)
app.video_display.connection_manager = app.connection_manager
app.video_client = app.connection_manager.video_client
display = app.video_display
result = {'scope': f'{sys.platform} Tk {app.root.tk.call("info", "patchlevel")} GUI and localhost HEVC; event-blocked fake HDC, no board'}
failures = []
def callback_error(*error):
    traceback.print_exception(*error)
    failures.append(str(error))
    app.root.destroy()
app.root.report_callback_exception = callback_error
deadline = time.monotonic() + 12
phase = 'connecting'
phase_time = 0
pulses = 0


def pulse():
    global pulses
    pulses += 1
    app.root.after(15, pulse)


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def capture(name):
    if hidden:
        return
    app.root.update_idletasks()
    x, y = app.root.winfo_rootx(), app.root.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + app.root.winfo_width(), y + app.root.winfo_height())).save(output / name)


def connect(port):
    def work():
        if app.connection_manager.connect(port):
            app.root.after(0, app._show_connected_video, SimpleNamespace(sn='LOCAL_REPLAY_NO_BOARD'))
    threading.Thread(target=work, daemon=True).start()


with contextlib.ExitStack() as stack:
    port, finish = stack.enter_context(server('video', 'h265'))
    connect(port)

    def check():
        global phase, phase_time, finish, start_pulses, image_id, drawn, photos
        assert time.monotonic() < deadline, f'GUI timeout: {phase}'
        now = time.monotonic()
        if phase == 'connecting' and display.displayed_frames and app.is_connected:
            buttons = [w for w in widgets(app.root) if isinstance(w, ttk.Button)]
            assert len(buttons) == 10
            assert any(w.cget('text') == '发送文本…' for w in buttons)
            assert all(w.winfo_class() != 'Button' for w in widgets(app.root))
            result['button_texts'] = [w.cget('text') for w in buttons]
            for button in buttons:
                assert button.winfo_rooty() >= button.master.winfo_rooty()
                assert button.winfo_rooty() + button.winfo_height() <= button.master.winfo_rooty() + button.master.winfo_height(), button.cget('text')
            assert app.device_panel.connect_btn.cget('text') == '断开'
            timer = display._render_after_id
            for _ in range(3):
                app._update_video_display()
            assert display._render_after_id == timer
            phase, phase_time = 'settling', now
        elif phase == 'settling' and now - phase_time > .45:
            start_pulses = pulses
            image_id = display._image_id
            app._home_key()
            phase, phase_time = 'input', now
        elif phase == 'input' and now - phase_time > .3:
            assert hdc.started.is_set() and not hdc.release.is_set()
            assert pulses - start_pulses >= 8, 'Tk stopped responding during input'
            assert hdc.threads[0] != threading.get_ident()
            result['tk_ticks_while_hdc_blocked'] = pulses - start_pulses
            hdc.release.set()
            drawn = display.displayed_frames
            photos = [str(image) for image in display.image_refs]
            phase, phase_time = 'idle', now
        elif phase == 'idle' and now - phase_time > .25:
            assert display.displayed_frames == drawn, 'idle image was rendered again'
            assert [str(image) for image in display.image_refs] == photos
            assert display._image_id == image_id
            result['idle_redraws'] = display.displayed_frames - drawn
            app.root.geometry('1000x700')
            phase, phase_time = 'resize', now
        elif phase == 'resize' and now - phase_time > .2:
            assert display._image_id == image_id
            assert display.displayed_frames == drawn
            width, height = app.video_canvas.winfo_width(), app.video_canvas.winfo_height()
            assert display._layout[2:] == (width, height)
            x, y = map(int, app.video_canvas.coords(image_id))
            controller = app.device_controller
            assert (controller.left, controller.top) == (x, y)
            mapped = controller._window_to_device_coords(x + display.display_width // 2,
                                                         y + display.display_height // 2)
            assert abs(mapped[0] - 360) <= 2 and abs(mapped[1] - 640) <= 2, mapped
            result['resized_canvas'] = [width, height]
            result['display_size'] = [display.display_width, display.display_height]
            result['mapped_center'] = list(mapped)
            result['stable_canvas_item'] = True
            capture('client-ui-connected.png')
            finish.set()
            phase = 'disconnecting'
        elif phase == 'disconnecting' and not app.is_connected and app.connection_status_label.cget('text') == '视频流中断':
            assert app.connection_status_label.cget('text') == '视频流中断'
            assert display._render_after_id is None
            assert not any(app.video_canvas.type(i) == 'image' for i in app.video_canvas.find_all())
            assert not app.device_controller.home_key()
            app.device_panel.set_connect_button_state('连接中')
            assert app.device_panel.connect_btn.instate(['disabled'])
            assert app.device_panel.device_combo.instate(['disabled'])
            app.device_panel.set_connect_button_state('连接')
            capture('client-ui-disconnected.png')
            port, finish = stack.enter_context(server('video', 'h265'))
            connect(port)
            phase = 'reconnecting'
        elif phase == 'reconnecting' and app.is_connected and display.displayed_frames:
            assert len(display.image_refs) == 2
            assert display._render_after_id is not None
            result['reconnect'] = 'passed'
            finish.set()
            phase = 'closing'
        elif phase == 'closing' and not app.is_connected and display._render_after_id is None:
            assert not display._running and display._render_after_id is None
            result['cancelled_render_timer'] = True
            app._close_window()
            return
        app.root.after(25, check)

    app.root.after(15, pulse)
    app.root.after(25, check)
    app.run()
hdc.release.set()
app.device_controller.close()
if app.device_controller.input_dispatcher.worker:
    app.device_controller.input_dispatcher.worker.join(1)
app.video_client.disconnect()
assert app.video_client._cleanup_complete.wait(3)
assert not failures, failures
(output / 'gui-client-check.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False))
