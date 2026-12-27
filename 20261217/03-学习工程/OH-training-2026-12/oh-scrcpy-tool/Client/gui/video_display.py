#!/usr/bin/env python

# Copyright (c) 2026 luodh0157.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
视频显示器 - 负责视频帧的渲染和显示管理
"""

import gc
import math
import threading
import time
import tkinter as tk
from collections import deque

from PIL import Image, ImageTk
from core import LogLevel, print_log


class VideoDisplay:
    """Render the latest decoded frame on one Tk timer, keeping canvas items alive."""

    def __init__(self, root, canvas, device_controller, performance_label, connection_manager=None):
        self.root = root
        self.canvas = canvas
        self.device_controller = device_controller
        self.performance_label = performance_label
        self.connection_manager = connection_manager
        self.log_title = "视频显示器"
        self.current_frame = None
        self.video_width = self.video_height = 0
        self.display_width = self.display_height = 0
        self.video_ratio = 0.0
        self.fps = self.decoded_fps = 0.0
        self.displayed_frames = self.frame_counter = self.last_print_frames = 0
        self.last_fps_time = time.monotonic()
        self.tk_image = None
        self.image_refs = []
        self.status_text_id = self.running_status_text_id = None
        self._status_bg_id = None
        self._image_id = None
        self._photo_index = 0
        self._photo_size = None
        self._last_frame = None
        self._layout = None
        self._resized = False
        self._running = False
        self._render_after_id = None
        self._next_render_time = 0.0
        self._interval = 1.0 / 30
        self._stats_time = 0.0
        self._stats_frames = 0
        self._stats_decoded = 0
        self._last_status_time = 0.0
        self._last_status_text = None
        self._paint_ms = deque(maxlen=300)
        self._last_paint_log = 0
        self.canvas.bind('<Configure>', self._on_resize, add='+')

    def on_frame_decoded(self, frame):
        # Called on the decoder thread: no Tk calls here.
        self.current_frame = frame
        self.frame_counter += 1

    def _on_resize(self, event):
        self._resized = True

    def start(self):
        if self._running:
            return
        self._running = True
        client = self.connection_manager.get_video_client()
        self._interval = 1.0 / max(1, client.config.fps)
        self.canvas.delete('all')
        self.canvas.configure(bg='black')
        self._image_id = self.status_text_id = self.running_status_text_id = None
        self._status_bg_id = None
        self._last_frame = None
        self._layout = None
        self._photo_size = None
        self.image_refs.clear()
        self.tk_image = None
        self.displayed_frames = self._stats_frames = 0
        self._stats_decoded = self.frame_counter
        self.fps = 0.0
        self._stats_time = self._next_render_time = time.monotonic()
        self._last_status_time = 0.0
        self._last_status_text = None
        self._do_render()

    def schedule_render(self):
        self.start()

    def _do_render(self):
        self._render_after_id = None
        if not self._running:
            return
        if not self.connection_manager or not self.connection_manager.is_connected:
            self._running = False
            return
        try:
            client = self.connection_manager.get_video_client()
            frame = client.get_current_frame(timeout=0)
            new_frame = frame is not None
            if new_frame:
                self.current_frame = frame
                self._last_frame = frame
            elif self._resized:
                frame = self._last_frame
            if frame is not None:
                paint_started = time.perf_counter()
                self._paint_frame(frame)
                self._paint_ms.append((time.perf_counter() - paint_started) * 1000)
                if new_frame:
                    self.displayed_frames += 1
                self._resized = False
            self._update_stats(client)
        except Exception as error:
            print_log(LogLevel.ERROR, self.log_title, f"显示错误: {error}")
        # Advance a monotonic deadline, skipping missed ticks rather than queuing
        # redraws or adding a fixed polling delay after the rendering work.
        if self._running:
            now = time.monotonic()
            self._next_render_time += self._interval
            if self._next_render_time <= now:
                self._next_render_time += (math.floor((now - self._next_render_time) / self._interval) + 1) * self._interval
            delay = max(1, math.ceil((self._next_render_time - now) * 1000))
            self._render_after_id = self.root.after(delay, self._do_render)

    def _paint_frame(self, frame):
        height, width = frame.shape[:2]
        canvas_width = max(1, self.canvas.winfo_width())
        canvas_height = max(1, self.canvas.winfo_height())
        layout = (width, height, canvas_width, canvas_height)
        if layout != self._layout:
            self.video_width, self.video_height = width, height
            self._layout = layout
            if self.device_controller:
                self.display_width, self.display_height, self.video_ratio = self.device_controller.set_display_resolution(
                    width, height, canvas_width, canvas_height)
            else:
                self.video_ratio = min(canvas_width / width, canvas_height / height)
                self.display_width = max(1, int(width * self.video_ratio))
                self.display_height = max(1, int(height * self.video_ratio))
            print_log(LogLevel.INFO, self.log_title,
                      f"画面 {width}x{height}，画布 {canvas_width}x{canvas_height}，显示 {self.display_width}x{self.display_height}")
        size = (self.display_width, self.display_height)
        picture = Image.fromarray(frame)
        if picture.size != size:
            picture = picture.resize(size, Image.Resampling.BILINEAR)
        # Update an off-screen PhotoImage, then switch the persistent canvas item.
        # This bounds image allocation to two per size and avoids pasting into the
        # currently displayed image (which can be slow on Tk).
        if self._photo_size != size:
            self.image_refs = [ImageTk.PhotoImage(picture, master=self.canvas),
                               ImageTk.PhotoImage(picture, master=self.canvas)]
            self._photo_size = size
            self._photo_index = 0
        else:
            self._photo_index = 1 - self._photo_index
            self.image_refs[self._photo_index].paste(picture)
        self.tk_image = self.image_refs[self._photo_index]
        x = (canvas_width - self.display_width) // 2
        y = (canvas_height - self.display_height) // 2
        if self._image_id is None:
            self._image_id = self.canvas.create_image(x, y, anchor=tk.NW, image=self.tk_image)
        else:
            self.canvas.coords(self._image_id, x, y)
            self.canvas.itemconfigure(self._image_id, image=self.tk_image)
        if self.status_text_id is not None:
            self.canvas.tag_raise(self.status_text_id)

    def _update_stats(self, client):
        now = time.monotonic()
        if now - self._last_paint_log >= 5 and self._paint_ms:
            self._last_paint_log = now
            values = sorted(self._paint_ms)
            print_log(LogLevel.INFO, self.log_title,
                      f"渲染耗时: 平均={sum(values)/len(values):.2f}ms, "
                      f"P95={values[min(len(values)-1, int(len(values)*.95))]:.2f}ms")
        elapsed = now - self._stats_time
        if elapsed >= 1.0:
            self.fps = (self.displayed_frames - self._stats_frames) / elapsed
            self.decoded_fps = (self.frame_counter - self._stats_decoded) / elapsed
            self._stats_frames = self.displayed_frames
            self._stats_decoded = self.frame_counter
            self._stats_time = now
        if now - self._last_status_time < 0.5:
            return
        self._last_status_time = now
        status = (f"显示: {self.fps:.0f} FPS | 解码: {self.decoded_fps:.0f} FPS | "
                  f"帧数: {client.frame_count}")
        if self._image_id is not None and status != self._last_status_text:
            if self.status_text_id is None:
                self.status_text_id = self.canvas.create_text(10, 10, anchor=tk.NW, text=status,
                    fill='white', font='TkDefaultFont', tags='status')
            else:
                self.canvas.itemconfigure(self.status_text_id, text=status)
            box = self.canvas.bbox(self.status_text_id)
            if self._status_bg_id is None:
                self._status_bg_id = self.canvas.create_rectangle(*box, fill='black', outline='black')
                self.canvas.tag_lower(self._status_bg_id, self.status_text_id)
            else:
                self.canvas.coords(self._status_bg_id, *box)
            if self.performance_label:
                self.performance_label.configure(text=status)
            self._last_status_text = status

    def stop(self):
        self._running = False
        if self._render_after_id is not None:
            self.root.after_cancel(self._render_after_id)
            self._render_after_id = None

    def reset(self):
        self.stop()
        self._paint_ms.clear()
        self._last_paint_log = 0
        for item in (self._image_id, self.status_text_id, self._status_bg_id):
            if item is not None:
                self.canvas.delete(item)
        self._image_id = self.status_text_id = None
        self._status_bg_id = None
        self.video_width = self.video_height = self.display_width = self.display_height = 0
        self.video_ratio = 0.0
        self.displayed_frames = self.frame_counter = self.last_print_frames = 0
        self.fps = self.decoded_fps = 0.0
        self.last_fps_time = time.monotonic()
        self.current_frame = self._last_frame = self.tk_image = None
        self.image_refs.clear()
        self._layout = self._photo_size = None
        self._last_status_text = None
        self._resized = False

    def show_waiting_screen(self, message="等待连接..."):
        self.reset()
        self.canvas.delete('all')
        self.canvas.configure(bg='#1a1a2e')
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        self.canvas.create_text(width // 2, height // 2 - 30,
            text='OHScrcpy - OpenHarmony投屏工具', fill='white', font=('TkDefaultFont', 14, 'bold'))
        self.running_status_text_id = self.canvas.create_text(width // 2, height // 2 + 10,
            text=message, fill='#3498db', font='TkDefaultFont')
        self.canvas.create_text(width // 2, height // 2 + 50,
            text='请先选择设备，然后点击[连接]按钮进行投屏', fill='#95a5a6', font='TkDefaultFont')

    def update_running_status(self, content):
        if self.running_status_text_id is not None:
            self.canvas.itemconfigure(self.running_status_text_id, text=content)

    def force_garbage_collection(self):
        def collect():
            collected = gc.collect()
            print_log(LogLevel.INFO, self.log_title, f"回收了 {collected} 个对象")
        threading.Thread(target=collect, daemon=True).start()


__all__ = ['VideoDisplay']
