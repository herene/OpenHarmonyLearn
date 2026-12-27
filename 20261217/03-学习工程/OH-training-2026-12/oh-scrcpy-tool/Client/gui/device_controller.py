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
OpenHarmony_Scrcpy 设备控制器
"""

import tkinter as tk
from typing import Tuple, Optional, Any

from core.constants import LogLevel
from core.logger import print_log
from core.hdc_executor import HDCCommandExecutor
from gui.input_dispatcher import InputDispatcher
from core.control_channel import DOWN, MOVE, UP
from gui.key_mapping import key_code


class DeviceController:
    """设备控制器"""
    
    KEY_MAPPINGS: dict = {
        "home": 1,
        "back": 2,
        "volume_up": 16,
        "volume_down": 17,
        "power": 18,
        "camera": 19,
    }
    
    def __init__(self, hdc_executor: HDCCommandExecutor) -> None:
        self.hdc: HDCCommandExecutor = hdc_executor
        self.display_width: int = 0
        self.display_height: int = 0
        self.display_ratio: float = 0.0
        self.left: int = 0
        self.right: int = 0
        self.top: int = 0
        self.bottom: int = 0
        self.video_canvas: Optional[tk.Canvas] = None
        self.drag_start: Optional[Tuple[int, int]] = None
        self.log_title: str = "设备控制器"
        self.input_dispatcher = InputDispatcher(hdc_executor)
        self.control_channel = None
        self._input_enabled = False
        self._pressed_keys = {}
        self._gesture_generation = 0
        self.device_width = self.device_height = 0

    def set_control_channel(self, channel):
        if channel is not self.control_channel:
            self.release_inputs()
            self.control_channel = channel

    def release_inputs(self, event=None):
        self._gesture_generation += 1
        self.drag_start = None
        self._pressed_keys.clear()
        if self.control_channel:
            self.control_channel.release_all()

    def set_input_enabled(self, enabled: bool) -> None:
        if not enabled and self._input_enabled:
            self.release_inputs()
        self._input_enabled = enabled
        self.input_dispatcher.set_enabled(enabled and self.control_channel is None)

    def close(self) -> None:
        self.release_inputs()
        self.input_dispatcher.close()
    
    def set_display_resolution(self, video_width: int, video_height: int, canvas_width: int, canvas_height: int) -> Tuple[int, int, float]:
        """计算并设置显示分辨率"""
        canvas_width = max(1, canvas_width)
        canvas_height = max(1, canvas_height)
        if (video_width, video_height) != (self.device_width, self.device_height):
            self.release_inputs()
        self.device_width, self.device_height = video_width, video_height
        
        self.display_ratio = min(canvas_width / video_width, canvas_height / video_height)
        self.display_width = max(1, int(video_width * self.display_ratio))
        self.display_height = max(1, int(video_height * self.display_ratio))
        print_log(LogLevel.INFO, self.log_title, f"显示尺寸: {self.display_width}x{self.display_height} ratio:{self.display_ratio}")

        if self.video_canvas:
            self.left = (canvas_width - self.display_width) // 2
            self.right = self.left + self.display_width
            self.top = (canvas_height - self.display_height) // 2
            self.bottom = self.top + self.display_height
        return self.display_width, self.display_height, self.display_ratio
    
    def bind_video_canvas(self, canvas: tk.Canvas) -> None:
        """绑定视频画布"""
        self.video_canvas = canvas
        
        canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        canvas.bind("<B1-Motion>", self._on_mouse_drag)
        canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        canvas.bind('<KeyPress>', self._on_key_down)
        canvas.bind('<KeyRelease>', self._on_key_up)
        canvas.bind('<FocusOut>', self.release_inputs)
        canvas.bind('<Control-v>', self._paste)
        canvas.bind('<Control-V>', self._paste)
        canvas.configure(takefocus=True)

    def _normalized(self, x, y):
        dx, dy = self._window_to_device_coords(x, y)
        return (round(max(0, min(self.device_width - 1, dx)) * 65535 / max(1, self.device_width - 1)),
                round(max(0, min(self.device_height - 1, dy)) * 65535 / max(1, self.device_height - 1)))

    def _on_key_down(self, event):
        if not self._input_enabled or not self.control_channel:
            return
        # Keep existing application shortcuts available.
        if event.keysym in ('F5', 'F6', 'F8', 'F9'):
            return
        code = self._pressed_keys.get(event.keycode, key_code(event))
        if code is not None and self.control_channel.key(code, True):
            self._pressed_keys[event.keycode] = code
            return 'break'

    def _on_key_up(self, event):
        code = self._pressed_keys.pop(event.keycode, None)
        if code is not None and self.control_channel:
            self.control_channel.key(code, False)
            return 'break'

    def _paste(self, event=None):
        if self._input_enabled and self.video_canvas and self.control_channel:
            try:
                self.release_inputs()
                self.send_text(self.video_canvas.clipboard_get())
            except tk.TclError:
                pass
        return 'break'

    def send_text(self, text):
        return bool(self._input_enabled and self.control_channel and self.control_channel.text(text))
    
    def reset(self) -> None:
        """重置控制器状态（切换设备时调用）"""
        self.set_input_enabled(False)
        self.display_width = 0
        self.display_height = 0
        self.display_ratio = 0.0
        self.left = 0
        self.right = 0
        self.top = 0
        self.bottom = 0
        self.drag_start = None
    
    def _window_to_device_coords(self, window_x: int, window_y: int) -> Tuple[int, int]:
        """窗口坐标转设备坐标"""
        if not self.video_canvas:
            return 0, 0
        
        device_x = int((window_x - self.left) / self.display_ratio) if self.display_ratio != 0 else 0
        device_y = int((window_y - self.top) / self.display_ratio) if self.display_ratio != 0 else 0
        return device_x, device_y
    
    def _on_mouse_down(self, event: tk.Event) -> None:
        """鼠标按下"""
        if not self._input_enabled:
            return
        if self.left <= event.x < self.right and self.top <= event.y < self.bottom:
            self.video_canvas.focus_set()
            self._gesture_generation += 1
            self.drag_start = (event.x, event.y)
            if self.control_channel:
                if not self.control_channel.touch(DOWN, *self._normalized(event.x, event.y)):
                    self.drag_start = None
    
    def _on_mouse_drag(self, event: tk.Event) -> None:
        """鼠标拖动"""
        if self.drag_start is not None and self._input_enabled and self.control_channel:
            self.control_channel.touch(MOVE, *self._normalized(event.x, event.y))
    
    def _on_mouse_up(self, event: tk.Event) -> None:
        """鼠标释放"""
        if self.drag_start is None:
            return
        if self.control_channel:
            self.control_channel.touch(UP, *self._normalized(event.x, event.y))
            self.drag_start = None
            return
        
        start_x, start_y = self.drag_start
        end_x, end_y = event.x, event.y
        
        dev_start_x, dev_start_y = self._window_to_device_coords(start_x, start_y)
        dev_end_x, dev_end_y = self._window_to_device_coords(end_x, end_y)
        
        drag_distance = ((end_x - start_x)**2 + (end_y - start_y)**2)**0.5
        
        if drag_distance > 10:
            # 滑动操作
            smooth_time = 100
            self.send_swipe(dev_start_x, dev_start_y, dev_end_x, dev_end_y, smooth_time)
        else:
            # 点击操作
            self.send_tap(dev_start_x, dev_start_y)
        
        self.drag_start = None
    
    def send_key(self, key_name: str) -> bool:
        """将按键排入后台队列，返回是否接受，不等待 HDC。"""
        if key_name not in self.KEY_MAPPINGS:
            print_log(LogLevel.WARN, self.log_title, f"未知按键: {key_name}")
            return False
        
        keycode = self.KEY_MAPPINGS[key_name]
        if self.control_channel:
            return bool(self._input_enabled and self.control_channel.key(keycode, True)
                        and self.control_channel.key(keycode, False))
        args = ["shell", "uinput", "-K", "-d", str(keycode), "-u", str(keycode)]
        return self.input_dispatcher.submit(args)
    
    def send_swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 100) -> bool:
        """发送滑动"""
        if self.control_channel:
            if not self._input_enabled or not self.video_canvas:
                return False
            self.release_inputs()
            generation = self._gesture_generation
            normalize = lambda x, y: (round(max(0, min(self.device_width - 1, x)) * 65535 / max(1, self.device_width - 1)),
                                      round(max(0, min(self.device_height - 1, y)) * 65535 / max(1, self.device_height - 1)))
            if not self.control_channel.touch(DOWN, *normalize(x1, y1)):
                return False
            steps = max(1, min(60, duration_ms // 16))
            def advance(step):
                if generation != self._gesture_generation or not self._input_enabled:
                    return
                progress = step / steps
                self.control_channel.touch(UP if step == steps else MOVE,
                    *normalize(x1 + (x2-x1)*progress, y1 + (y2-y1)*progress))
                if step < steps:
                    self.video_canvas.after(max(1, duration_ms // steps), advance, step+1)
            self.video_canvas.after(max(1, duration_ms // steps), advance, 1)
            return True
        args = ["shell", "uinput", "-T", "-m", str(x1), str(y1), str(x2), str(y2), str(duration_ms)]
        return self.input_dispatcher.submit(args)
    
    def send_tap(self, x: int, y: int) -> bool:
        """发送点击"""
        if self.control_channel:
            if not self._input_enabled:
                return False
            nx = round(max(0, min(self.device_width - 1, x)) * 65535 / max(1, self.device_width - 1))
            ny = round(max(0, min(self.device_height - 1, y)) * 65535 / max(1, self.device_height - 1))
            return self.control_channel.touch(DOWN, nx, ny) and self.control_channel.touch(UP, nx, ny)
        args = ["shell", "uinput", "-T", "-d", str(x), str(y), "-u", str(x), str(y)]
        return self.input_dispatcher.submit(args)
    
    def power_key(self) -> bool:
        """电源键"""
        return self.send_key("power")
    
    def home_key(self) -> bool:
        """Home键"""
        return self.send_key("home")
    
    def back_key(self) -> bool:
        """返回键"""
        return self.send_key("back")
    
    def unlock_screen(self) -> bool:
        """解锁屏幕"""
        if self.control_channel:
            return self.send_swipe(self.device_width // 2, int(self.device_height * .85),
                                   self.device_width // 2, int(self.device_height * .35), 200)
        return self.send_swipe(350, 1100, 350, 500, 200)
    
    def volume_up(self) -> bool:
        """音量加"""
        return self.send_key("volume_up")
    
    def volume_down(self) -> bool:
        """音量减"""
        return self.send_key("volume_down")



__all__ = ["DeviceController"]
