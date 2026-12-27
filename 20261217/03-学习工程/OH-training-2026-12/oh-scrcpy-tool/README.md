# OpenHarmony_Scrcpy 使用说明

OpenHarmony_Scrcpy 用于在电脑上显示和操作 RoboPi 开发板的桌面，支持鼠标点击、滑动、设备按键和截图。开发板可以连接 HDMI 显示器，也可以仅通过 USB 连接电脑，使用虚拟屏幕投屏。

当前随包提供的设备端程序适用于 RoboPi（RK3588、OpenHarmony 6.1 root 构建）。使用时由启动器自动部署，无需手动编译或安装服务端。

低延迟版本（v2.4）使用常驻 TCP 输入通道。鼠标按下、移动和释放会实时送到设备；点击画面后可以使用电脑键盘，`Ctrl+V` 可粘贴电脑剪贴板文本。“发送文本…”窗口支持电脑中文输入法。文本发送会覆盖设备剪贴板，单次最多 4096 个 UTF-8 字节。F5/F6/F8/F9 保留为客户端快捷键。

更新后先关闭旧实例，再使用原命令启动，启动器会部署 `Client/ohscrcpy_server`：

```powershell
.venv\Scripts\python.exe launch.py --hdc ..\toolchains\hdc.exe --device 51010144473658414bb20041ee3eac00 --headless 720x1280 --port 8000
```

新版客户端连接旧服务端时保留原 HDC 点击/滑动方式；实时触摸、电脑键盘和文本发送需要新版服务端。画面以设备实际分辨率为准，已有虚拟屏幕可能复用原尺寸。

设备端对 RGBA/BGRA 到 NV12 的转换使用 ARM NEON，并以独立截图线程和单帧待处理槽减少截图与转换串行等待。客户端只替换已解码的旧画面。日志每约 5 秒汇总输入排队、输入确认、设备注入、截图、NV12 转换、Surface 提交、解码转 RGB 和 Tk 渲染耗时；输入确认时间不代表点击到画面变化的完整延迟。

修改设备端源码后，可在 Windows 上使用匹配设备的 OH 6.1.0.35 / API 23 Native SDK 重建：

```powershell
.venv\Scripts\python.exe -B tools\build_server.py --sdk ..\Sdk\23\native --hdc ..\toolchains\hdc.exe --device 51010144473658414bb20041ee3eac00
.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_*.py"
.venv\Scripts\python.exe -B tools\run_native_tests.py --sdk ..\Sdk\23\native --hdc ..\toolchains\hdc.exe --device 51010144473658414bb20041ee3eac00
Copy-Item build\device\ohscrcpy_server Client\ohscrcpy_server
Copy-Item build\device\build-manifest.json Client\ohscrcpy_server.build.json
```

首次构建需要网络下载固定提交的 OpenHarmony 内部接口头文件，并从选定设备提取平台库；缓存位于 `build/`，不修改 SDK。换系统镜像后请加 `--refresh-libs`。清单记录源码、头文件、平台库及二进制 SHA-256；内部接口仅验证了上述系统版本。实施进度和验证记录见 [低延迟改造 TODO](todo-lists/2026-12-16-low-latency.md)。

## 1. 使用前准备

- 使用 USB 数据线连接电脑与开发板。
- 在开发板上启用开发者模式和 USB 调试，按系统提示完成连接授权。
- 电脑上安装能够识别该开发板的 HDC 工具。
- 电脑上安装带 Tk 的 Python，推荐 Python 3.12 和 Tk 8.6 或更新版本。
- 关闭连接同一块开发板的其他 OpenHarmony_Scrcpy 或 xpbdp 投屏窗口。

以下终端命令以 Linux/macOS 为例，均在项目根目录执行。请保留完整项目目录，尤其是 `Client/ohscrcpy_server` 和 `scrcpyoh_headless_holder`。

## 2. 安装 Python 依赖

首次使用时创建虚拟环境并安装依赖：

```bash
cd OpenHarmony_Scrcpy-robopi-trial
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m tkinter
```

最后一条命令会打开 Tk 测试窗口。确认控件正常显示后关闭窗口，再启动投屏。后续使用可直接启动，无需重复安装依赖。

如果提示缺少 `tkinter`，Ubuntu/Debian 可安装 `python3-tk`；其他系统请使用带 Tk 的 Python。

### macOS 环境配置

如果 Tk 版本为 8.5，或测试窗口显示异常，建议使用 Homebrew 安装新版 Python/Tk，并重新创建虚拟环境：

```bash
brew install python@3.12 python-tk@3.12
"$(brew --prefix python@3.12)/bin/python3.12" -m venv .venv-modern
.venv-modern/bin/python -m pip install -r requirements.txt
.venv-modern/bin/python -m tkinter
```

使用此环境时，将下文命令中的 `.venv/bin/python` 替换为 `.venv-modern/bin/python`。已有虚拟环境不会自动切换到新安装的 Python/Tk。

没有 Homebrew 时，也可安装 [python.org 提供的 macOS Python](https://www.python.org/downloads/macos/)，再用新安装的解释器创建虚拟环境。

## 3. 启动投屏

### 查询设备 ID

```bash
hdc list targets
```

将下面命令中的 `DEVICE_ID` 替换为输出中的完整设备 ID。即使只连接一块开发板，也需要指定 `--device`。

如果 HDC 不在 PATH 中，查询时使用它的完整路径：

```bash
/path/to/hdc list targets
```

### 仅连接 USB，无 HDMI 显示器

竖屏布局：

```bash
.venv/bin/python launch.py --device DEVICE_ID --headless 720x1280
```

横屏布局：

```bash
.venv/bin/python launch.py --device DEVICE_ID --headless 1280x720
```

`--headless` 用于创建或重新连接默认虚拟屏幕。已有虚拟屏幕会沿用原尺寸，直到开发板重启。需要更换横竖屏或分辨率时，先关闭客户端、重启开发板，再使用新的尺寸启动。

创建或重新连接虚拟屏幕后，启动器会检查桌面、顶部状态栏和底部导航栏。如果窗口持续缺失或尺寸为零，会自动重启该设备上受影响的 SystemUI 或 Launcher，并等待三个窗口全部恢复。恢复后可能出现锁屏，按正常方式解锁即可；恢复超时会在终端列出仍异常的窗口。

### 已连接正常工作的 HDMI 显示器

省略 `--headless`：

```bash
.venv/bin/python launch.py --device DEVICE_ID
```

### 指定 HDC 路径

如果 HDC 不在 PATH 中，在启动命令后添加 `--hdc`：

```bash
.venv/bin/python launch.py --device DEVICE_ID --headless 720x1280 --hdc /path/to/hdc
```

路径包含空格时，请用引号包住完整路径。

### 在窗口中连接

1. 执行启动命令，等待客户端窗口打开。窗口中只列出命令指定的目标设备。
2. 等待状态提示“服务端已就绪”，点击“连接”。
3. 出现设备画面、状态变为“已连接”后，即可操作开发板。
4. 如果显示锁屏，在画面中向上拖动并松开；有密码时，按设备提示完成解锁。

## 4. 日常操作

| 操作 | 使用方法 |
| --- | --- |
| 点击 | 在设备画面中单击鼠标左键。 |
| 滑动 | 在画面中按住鼠标左键拖动，松开后执行滑动。 |
| 主页、返回 | 点击右侧“主页”或“返回”按钮。 |
| 电源 | 点击“电源”按钮，发送设备电源键操作。 |
| 调整音量 | 点击“音量+”或“音量-”。 |
| 解锁 | 在锁屏画面中向上拖动；也可尝试“解锁”按钮，若不适合当前屏幕尺寸，请手动拖动。 |
| 调整显示大小 | 拖动电脑窗口边缘，投屏画面会按比例缩放。 |
| 刷新设备 | 点击“刷新”或按 F5。 |
| 保存截图 | 激活客户端窗口后按 F6；macOS 可能需要 Fn+F6。 |
| 断开与重连 | 点击“断开”停止投屏，需要恢复时再次点击“连接”。 |
| 退出 | 关闭客户端窗口；如弹出退出提示，确认后退出。 |

截图保存为 PNG 文件，位于项目的 `Client/debug_frames/` 目录，保存路径也会输出到日志。截图保留设备画面的原始分辨率，不受电脑窗口缩放影响。

底部状态栏显示连接状态、显示 FPS 和解码 FPS，可用于观察画面刷新情况。FPS 不代表操作延迟。

正常关闭窗口后，启动器会停止本次使用的设备端程序。在无屏模式下，已创建的虚拟屏幕会保留到开发板重启，下次启动时可以继续使用。

## 5. 同时连接多块开发板

每块开发板使用一个客户端窗口，并指定不同端口。多个实例可以共用同一个项目目录和 Python 环境。

先通过 `hdc list targets` 查询各板的完整设备 ID，再在两个终端中分别执行：

```bash
# 终端一：将 A_DEVICE_ID 替换为开发板 A 的设备 ID
.venv/bin/python launch.py --device A_DEVICE_ID --headless 720x1280 --port 27183
```

```bash
# 终端二：将 B_DEVICE_ID 替换为开发板 B 的设备 ID
.venv/bin/python launch.py --device B_DEVICE_ID --headless 720x1280 --port 27184
```

在每个窗口中等待服务端就绪后点击“连接”。有正常 HDMI 显示器的开发板可省略 `--headless`。

断开重连会继续使用该实例指定的端口。若提示端口被占用，请更换 `--port` 后重新启动。关闭一个窗口不影响其他开发板的投屏。

## 6. 启动参数

| 参数 | 说明 |
| --- | --- |
| `--device DEVICE_ID` | 必填，指定 `hdc list targets` 中的完整设备 ID。 |
| `--headless WIDTHxHEIGHT` | 无屏模式使用，例如 `720x1280`。已有虚拟屏幕会沿用原尺寸。 |
| `--hdc PATH` | 指定 HDC 可执行文件路径；未指定时使用环境变量 `HDC` 的值，否则查找 PATH 中的 `hdc`。 |
| `--port PORT` | 指定电脑转发端口及设备端视频服务端口，范围为 1–65535。默认从 27183 起自动选择；多实例请显式指定不同端口。 |
| `--help` | 显示命令行帮助。 |

## 7. 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 找不到 HDC，提示 `HDC was not found` | 使用 `--hdc` 指定完整路径，并确认该 HDC 能通过 `list targets` 识别开发板。 |
| 设备列表为空，或提示目标设备未连接 | 检查 USB 数据线、开发者模式、USB 调试和授权状态，重新执行 `hdc list targets`，核对完整设备 ID。 |
| 提示设备上已有投屏程序运行，或旧版提示 `Close the xpbdp client or earlier trial` | 先关闭该板已有的客户端；若窗口已经关闭，按下文清理残留进程。新版提示会列出 PID。 |
| 提示 `Could not check board processes`，包含 `[Fail]` 或 `Device not found or connected` | 这是 HDC 连接失败，先恢复该板的 Connected 状态再重试；错误文本不是进程 PID。 |
| 提示端口占用或转发失败 | 使用其他 `--port` 值重新启动；可通过 `hdc fport ls` 查看已有转发。 |
| 修改 `--headless` 后屏幕尺寸未变化 | 关闭客户端并重启开发板，再使用新尺寸启动。 |
| 桌面能显示，但顶部状态栏或底部导航栏缺失 | 关闭该板客户端后，用更新后的工具重新执行原来的 `--headless` 启动命令，触发系统窗口检查和恢复；若提示恢复失败，保留终端错误及该板的 SystemUI 日志。 |
| 缺少 Tk、窗口空白或按钮显示异常 | 用当前虚拟环境运行 `python -m tkinter` 检查；macOS 请参考前面的环境配置，使用新版 Python/Tk 创建虚拟环境。 |
| 已连接但画面异常 | 按 F6 保存截图。若 PNG 正常而窗口异常，检查电脑的 Tk 环境；若 PNG 也异常，查看设备端日志。 |
| 连接中断 | 确认 `hdc list targets` 仍能找到设备，然后重新连接；若失败，关闭窗口后重新执行启动命令。 |
| 设备拒绝屏幕采集或服务端无法启动 | 确认系统为适用的 OpenHarmony 6.1 开发构建、开发者模式已开启，并查看终端错误和设备端日志。 |

### 清理已关闭客户端的残留进程

异常退出或 USB 断连可能使板端辅助进程来不及退出。先关闭该板的 xpbdp / OpenHarmony_Scrcpy 客户端，将 `DEVICE_ID` 替换为实际目标，查询残留 PID：

```bash
hdc -t DEVICE_ID shell pidof scrcpyoh_server ohscrcpy_headless_holder ohscrcpy_server
```

确认已经没有客户端使用该板，再将 `PID` 替换为查询得到的数字，停止对应进程：

```bash
hdc -t DEVICE_ID shell kill -TERM PID
hdc -t DEVICE_ID shell pidof scrcpyoh_server ohscrcpy_headless_holder ohscrcpy_server
```

最后一条命令正常执行且没有输出时，可以重新运行原来的启动命令。如果输出 `[Fail]` 等连接错误，先恢复 HDC 连接。不要把报错文字作为 PID，也不要停止其他开发板的投屏进程。

### 查看日志

- 电脑客户端日志：`Client/logs/client_<时间>_<PID>.log`
- 设备端视频服务日志：`/data/local/tmp/server_<PID>_<时间>.log`
- 设备端无屏模式日志：`/data/local/tmp/ohscrcpy_headless_holder.log`

需要查看设备端日志时，替换 `DEVICE_ID` 后执行；如果 HDC 不在 PATH 中，请使用完整路径：

```bash
hdc -t DEVICE_ID shell ls -l /data/local/tmp
hdc -t DEVICE_ID shell cat /data/local/tmp/ohscrcpy_headless_holder.log
```

第二条命令仅适用于使用过无屏模式的设备。根据文件列表找到需要的服务日志后，可将其下载到电脑当前目录。将 `LOG_FILE` 替换为实际文件名：

```bash
hdc -t DEVICE_ID file recv /data/local/tmp/LOG_FILE .
```

## 许可证

本项目使用 [Apache License 2.0](LICENSE)。
