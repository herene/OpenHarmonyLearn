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
设备控制面板
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Dict, Callable, Optional


class ControlPanel:
    """设备控制面板"""
    
    def __init__(self, parent: tk.Widget, callbacks: Dict[str, Callable[[], None]]) -> None:
        self.parent: tk.Widget = parent
        self.callbacks: Dict[str, Callable[[], None]] = callbacks
        
        self.frame: Optional[tk.LabelFrame] = None
        
        self._create_panel()
    
    def _create_panel(self) -> None:
        frame = tk.LabelFrame(self.parent, text="设备控制", font=("Microsoft YaHei", 10))
        frame.pack(fill=tk.X, padx=5, pady=(0, 5))
        
        controls = [
            ("电源", self.callbacks.get('power', lambda: None)),
            ("主页", self.callbacks.get('home', lambda: None)),
            ("返回", self.callbacks.get('back', lambda: None)),
            ("解锁", self.callbacks.get('unlock', lambda: None)),
            ("音量+", self.callbacks.get('volume_up', lambda: None)),
            ("音量-", self.callbacks.get('volume_down', lambda: None)),
        ]
        
        for i, (text, command) in enumerate(controls):
            btn = ttk.Button(frame, text=text, command=command, padding=(8, 12), width=8)
            row, col = divmod(i, 2)
            btn.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
        
        for i in range(2):
            frame.grid_columnconfigure(i, weight=1)
        ttk.Button(frame, text='发送文本…', command=self._open_text).grid(
            row=3, column=0, columnspan=2, padx=5, pady=5, sticky='ew')
        
        self.frame = frame

    def _open_text(self):
        dialog = tk.Toplevel(self.parent)
        dialog.title('发送文本到设备')
        dialog.transient(self.parent.winfo_toplevel())
        ttk.Label(dialog, text='先在设备上选中文本框，再输入或粘贴要发送的内容。').pack(padx=12, pady=8)
        text = tk.Text(dialog, width=48, height=8, undo=True)
        text.pack(padx=12, pady=8)
        ttk.Label(dialog, text='发送时会将这段文本放入设备剪贴板并粘贴。').pack(padx=12, pady=4)
        def send():
            value = text.get('1.0', 'end-1c')
            callback = self.callbacks.get('text')
            if not value:
                return
            if len(value.encode('utf-8')) > 4096:
                messagebox.showinfo('文本过长', '请将文本分段发送。', parent=dialog)
                return
            if callback and callback(value):
                dialog.destroy()
            else:
                messagebox.showinfo('暂时无法发送', '请先连接支持文本输入的新版服务端。', parent=dialog)
        ttk.Button(dialog, text='发送', command=send).pack(pady=10)
        text.focus_set()
    
    def get_frame(self) -> tk.LabelFrame:
        """获取面板frame"""
        return self.frame


class InfoPanel:
    """信息面板"""
    
    def __init__(self, parent: tk.Widget) -> None:
        self.parent: tk.Widget = parent
        self.frame: Optional[tk.LabelFrame] = None
        
        self._create_panel()
    
    def _create_panel(self) -> None:
        frame = tk.LabelFrame(self.parent, text="操作说明", font=("Microsoft YaHei", 10))
        frame.pack(fill=tk.X, padx=5, pady=(0, 5))
        
        instructions = """
            在视频区域：
            • 点击 → 设备点击
            • 拖动 → 设备滑动
            • 点击画面后可用电脑键盘
            • Ctrl+V：粘贴文本到设备
            • 发送文本：支持电脑中文输入法

            快捷键：
            • F5：刷新设备列表
            • F6：截图
            • F8：显示调试信息
            • F9：强制垃圾回收

            注意：
            1. 确保设备已连接并启用USB调试
            2. 首次连接可能需要授权
            3. 确保HDC工具可用"""
        
        tk.Label(
            frame, 
            text=instructions, 
            justify=tk.LEFT, 
            padx=10,
            pady=10, 
            font=("Microsoft YaHei", 9)
        ).pack()
        
        self.frame = frame
    
    def get_frame(self) -> tk.LabelFrame:
        """获取面板frame"""
        return self.frame


__all__ = ["ControlPanel", "InfoPanel"]
