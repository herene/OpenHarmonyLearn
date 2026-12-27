# 板端虚拟 GUI 开发总结

> 日期：2026-12-15　设备：SysLong RoboPi（OpenHarmony 6.1.0.35，aarch64，800×1280）
> 目标：在电脑上实时查看板子画面，并直接用鼠标操作板子。

## 一、成果一览

| 文件 | 位置 | 说明 |
| --- | --- | --- |
| `main.py` | `F:\work\OpenHarmony\20261215\板端虚拟GUI_开发总结\` | 板端系统监测脚本（纯 Python 标准库），生成单文件 `result.html` |
| `result.html` | `F:\work\OpenHarmony\20261215\板端虚拟GUI_开发总结\` | 从板子取回的监测报表（6 组采样，内联样式与数据） |
| `vgui_server.py` | `F:\work\OpenHarmony\20261215\板端虚拟GUI_开发总结\` | 虚拟 GUI 服务端：抓帧、动作注入、长轮询 |
| `vgui.html` | `F:\work\OpenHarmony\20261215\板端虚拟GUI_开发总结\` | 虚拟 GUI 页面：画面 + 鼠标手势 + 按键面板 |

- 访问地址：`http://127.0.0.1:8765/`
- 启动方式：`python vgui_server.py`（可选 `--port`、`--hdc <路径>`；环境变量 `VGUI_SERIAL` 固定设备）
- 板上工作目录：`/data/local/tmp/vgui_work`（运行时自动创建）
- 设备序列号：`51010144473658414bb200493bc8ac00`（USB，Connected，唯一一台；2026-12-17 换机后实测，服务启动时自动探测，未写死）
- hdc 路径：`D:\OH61\ohos-toolchains-6.1.0.31\windows\toolchains\hdc.exe`（版本 3.2.0c）

## 二、硬件/系统能力摸底（关键前提）

通过 `hdc shell` 逐项确认，决定了技术路线：

| 能力 | 结果 |
| --- | --- |
| `snapshot_display` | 可用，`-f x.jpeg` 截屏，800×1280，JPEG 约 44KB，单次约 0.6s；只允许写到 `/data/local/tmp` 下 |
| `uitest uiInput` | 可用：`click / doubleClick / longClick / swipe / keyEvent / text`，返回 `No Error` |
| `uitest dumpLayout` | 可用，可导出界面树（本次未用到） |
| `screencap`、`input`、`wm` | 不存在（不是 Android 那套） |
| python3 | 3.12.12，位于 `/sys_prod/robot/out/bin/python3` |
| `hdc shell` 单次开销 | 空闲后首次约 1.5s（与 hdc 服务端握手）；之后约 0.15~0.19s |
| `hdc file recv` 44KB | 约 0.15s |
| 设备状态 | 锁屏 / 桌面 / 计算器（`ohos.samples.distributedcalc`）均可正常截图与注入 |
| `/data/local/tmp` | `drwxrwx--x`，当前 shell 为 root，可写 |

结论：**截图靠 `snapshot_display` + `hdc recv`，输入靠 `uitest uiInput`**，两者都不需要安装任何东西到板子。

## 三、阶段一：系统监测脚本（main.py）

- 仅用 Python 标准库（`os / json / re / time / socket / platform`），纯 Linux 实现，读：
  - `/proc/stat`（CPU，含每核）、`/proc/meminfo`、`/proc/loadavg`、`/proc/uptime`
  - `/proc/<pid>/status`（内存 Top 8 进程）
  - `/sys/class/thermal/thermal_zone*`（温度传感器，如 `soc-thermal` 38.8°C）
  - `/sys/class/net/wlan0/statistics`、`os.statvfs("/data")`
- 采样 6 次、间隔 0.5s；全部数据与样式内联写进同目录 `result.html`，页面离线可用：
  4 张指标卡 + 4 张小卡 + 6 个面板（CPU/内存趋势 SVG 折线、温度趋势、设备信息、温度传感器、Top 进程、逻辑核计数）。
- 流程：`hdc file send` → 板上 `python3 main.py` → `hdc file recv result.html`，两端 MD5 一致（`0b38ab07e55b8d98632e243f01e6c020`）。
- 兼容性：本机 Windows 上也能跑（`os.statvfs` 缺失、`/proc` 不存在时返回空数据不崩溃）。

## 四、阶段二：虚拟 GUI

### 架构

```
浏览器 ──GET /（页面）──POST /api/action──GET /api/frame?after=seq
   ▲                                          │
   └──── JPEG 帧（响应头带 X-Frame-Seq）──────┘
                     vgui_server.py
                          │ hdc shell / hdc file
                          ▼
                    板子（snapshot_display / uitest uiInput）
```

### 关键设计（第二版，解决卡顿）

1. **单采集线程 + 长轮询**：后台线程按 1s 节拍抓帧，只保留最新一帧；页面用 `/api/frame?after=<seq>` 长轮询，有新帧立即返回（带 `X-Frame-Seq`），没有就最多等 20s 返回 204，页面保持上一帧继续等。
2. **hdc 串行化**：所有 `hdc` 子进程调用加同一把锁，避免互相踩；`list targets` 选设备时不占锁。
3. **异常静默**：客户端断连（`ConnectionAbortedError` 等）是常态，全部静默处理，日志只保留正常请求记录。
4. **请求合并**：旧方案“每个请求都抓一帧”会让慢抓帧堆积请求，新方案抓帧与请求解耦。
5. **首帧预抓**：服务启动即抓一帧，页面第一次请求不空等。

### 页面交互

- 单击 = `click`；长按（按住约 0.6s 不动）= `longClick`；快速点两下 = `doubleClick`
- 按住拖动 = `swipe`（按松手方向，速度可选 600/1200/2400/4000）
- 右侧面板：返回/主页/电源键、文本输入框（先点板上输入框再回车 → `uiInput text`）、四方向手势按钮、状态（分辨率、抓帧耗时、帧序号、最近操作）、日志
- 鼠标按下有蓝色光圈反馈与指针圆环；动作请求期间显示“处理中…”，成功后立即触发抓帧

### 接口

| 接口 | 说明 |
| --- | --- |
| `GET /` 或 `/vgui.html` | 页面 |
| `GET /api/frame?after=<seq>` | 长轮询取帧；204 = 暂无新帧 |
| `GET /api/status` | 设备、帧序号、抓帧耗时、错误信息 |
| `GET /api/shot` | 兼容接口，立刻返回当前帧 |
| `POST /api/action` | `{action: tap/double/long/swipe/key/back/home/power/text, ...}` |
| `GET /api/stream` | SSE 心跳（保留） |

## 五、踩坑与解决

| 现象 | 根因 | 处理 |
| --- | --- | --- |
| 页面一直“正在抓帧” | 页面 0.7s 一次请求而服务端 1.2s 一帧，请求堆积；且只有 `img.onload` 成功才隐藏遮罩 | 改为单线程采集 + 长轮询，帧与请求解耦 |
| 服务端日志被 `ConnectionAbortedError` 刷屏 | 客户端刷新/断连是常态，异常未静默 | `handle_one_request/handle` 捕获断连类异常 |
| 后台启动的 python 进程两句命令后消失 | DSH 的沙箱用 Job Object 结束进程树，独立进程随工具调用结束被清理 | 改用 DSH 后台作业（managed background job）长期运行 |
| `Start-Process` 重定向到同一 `NUL` 失败 | PowerShell 不允许 stdout/stderr 重定向到同一目标 | 去掉重定向或分开 |
| 依赖 `os.sysconf/statvfs` 在 Windows 报错 | 非 POSIX 平台没有这些函数 | 用 `getattr` 做兼容，缺 `/proc` 时返回空数据 |
| 设备上 `snapshot_display` 写 `/tmp` 被拒 | 工具限制只能写 `/data/local/tmp` | 统一用 `/data/local/tmp/vgui_work` |

## 六、实际页面测试截图

以下截图均由无头 Chrome 通过 DevTools Protocol 打开真实服务地址后采集（非示意/拼图）。

### 1. 虚拟 GUI 实时页面（http://127.0.0.1:8765/）

![虚拟 GUI 页面](<screenshot_实时页面.png>)

- 中间 800×1280 板端画面实时显示（当时板子停在桌面），缩放适配窗口
- 顶栏：`在线` 状态标、帧率、设备序列号
- 右侧：按键（返回/主页/电源/清空）、文本输入、手势（四方向 + 速度）、状态（抓帧耗时 1186 ms、帧序号 809 持续增长）、日志
- 测试时页面状态：`连接=在线`、`splash=off`、`screen` 已显示、`naturalWidth=800×1280`，帧序号 808→809，帧率 4.6 fps

### 2. 交互测试：从网页点击计算器

![交互测试](<screenshot_交互测试.png>)

- 用 `Input.dispatchMouseEvent` 在页面上模拟点击板端图标的页面坐标（换算后设备坐标 (594,240)）
- 页面「最近操作」显示 `点击 594,240`，板端画面随即切换到计算器，显示此前输入的结果 `7/8` = `0.875`
- 说明「网页鼠标 → 坐标换算 → uitest 注入 → 重新抓帧」链路在实际页面中成立

### 3. 监测报表页面（result.html）

![监测报表](<screenshot_监测报表.png>)

- 打开取回的 `result.html`，三个 SVG 折线已由内联数据绘制出来，页面无外链、离线可用
- 数据与板上实况一致：CPU 0.4%、内存 14.0%、最高温度 37.9°C、磁盘 1.9%、7 个温度传感器、Top 8 进程（appspawn 308.7 MB 等）

### 4. 截图工具与复现

- 浏览器自动化：`--headless=new --remote-debugging-port=9222` 启动无头 Chrome，用 DevTools Protocol 的 `Page.captureScreenshot` 抓图
- 采集脚本为临时文件（`_tmp_cdp.py` / `_tmp_cdp2.py` / `_tmp_cdp3.py`，已清理），先等待页面进入 `splash=off` 且 `frameSeq>0` 后再截图，确保抓到的是渲染完成后的真实画面
- 交互用例通过 CDP `Input.dispatchMouseEvent` 触发页面 `pointerdown/up`，即用户真实点击路径
- 备注：截图采集中发现右侧「分辨率」一栏显示 `-`——页面启动时图片尚未加载，`res` 只在图片 load 分辨率变化时更新，若设备分辨率恰好等于初始 800×1280 则不会刷新；不影响画面显示

## 七、验证记录

- 截图：单帧 0.6s+recv 0.15s；API 抓帧约 1s 内返回
- 注入：计算器点击 7、÷、8 → 显示 `7/8` = `0.875`；Home 键回桌面；滑动手势可解锁
- 长轮询：模拟页面循环 6s 拿到 7 帧，序号连续；动作后 ≤1s 拿到新帧
- 页面脚本：`node` 语法校验通过，并用 DOM stub 跑通“启动 → 取帧 → 更新 resolution/帧序号/状态”全流程
- 并发：两个动作请求同时到达均 `ok`
- 服务端日志：仅剩正常 `GET/POST` 记录

## 八、已知限制与后续

- 帧率受 `snapshot_display`（0.6s）和 `hdc file recv` 限制，**约 1 秒一帧**；要更流畅需在板端自建帧传输服务（如通过 TCP/Unix socket 直接吐 JPEG），属于后续优化。
- `/api/stream` SSE 目前只是心跳，尚未在旋转/关屏时主动推送事件。
- `uitest uiInput text` 对带引号/特殊字符的文本需转义（已按 shell 单引号转义处理）。

## 九、快速使用

```powershell
cd F:\work\OpenHarmony\20261215\板端虚拟GUI_开发总结
python vgui_server.py            # 启动服务
# 浏览器打开 http://127.0.0.1:8765/
```

若 `hdc.exe` 路径不同：`python vgui_server.py --hdc D:\OH61\...\hdc.exe`


