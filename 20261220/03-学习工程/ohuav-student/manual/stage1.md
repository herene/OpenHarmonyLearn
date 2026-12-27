# Stage 1 · 飞手竞速

## 1.1 启动仿真环境（共享工作站）

每组一人操作。在工作站桌面打开终端 A 和 B，都先进入仓库目录：

```bash
cd ~/ohuav/ohuav-workstation
```

1. **终端 A · 启动仿真**
   ```bash
   uv run python stage1/run.py up
   ```
   出现 AirSim 赛道画面并提示「AirSim/PX4 已就绪」后，再进行下一步。

2. **终端 B · 打开竞速面板**
   ```bash
   uv run python stage1/race_panel.py
   ```
   等待面板显示「就绪 · 可直接开赛」。浏览器打开[本组竞速榜](http://127.0.0.1:8090)核对组号，先不开赛。

<a id="exercises"></a>

## 1.2 编写代码与触屏竞速

第 1–3 步可并行完成，第 4–7 步轮到本人时操作。

**整体链路**：`RoboPi 遥控 App（controller.ets / Index.ets）` → 本机 UDP `127.0.0.1:18765` → `板端 flight.py` → 有线 DDS → `工作站 PX4 / AirSim`

### 1　个人笔记本 · 补全代码

只需编辑两份核心文件，删掉对应处的占位异常即可：

- **[stage1/controller.ets](../stage1/controller.ets)**（前端遥控逻辑）
  - `mapSticks`：左右摇杆 → 四轴 `[forward, left, up, yaw_left]`（注意左正与屏幕右正相反）
  - `buttonCommand`：按钮 → `'connect'` / `'disconnect'` / `'takeoff'` / `'land'`
  - `encodeInputPacket`：四轴钳位到 `[-1, 1]`，编码为 `{"type":"input","axes":[...]}`
  - *可选*：`shapeAxis` 可自由调死区和手感曲线。
- **[stage1/flight.py](../stage1/flight.py)**（板端飞控桥，只需改最顶部的 3 个任务）
  - `parse_teleop_packet`（TODO 1a / 1b）：解析校验 `command` 按钮和 `input` 四轴报文
  - `axes_to_px4_control`（TODO 2）：四轴填入 `ControlMsg` 的 `pitch / roll / throttle / yaw`
  - `create_control_publisher` / `publish_control_msg`（TODO 3a / 3b）：从注释列出的候选话题中选出控制话题创建发布器，并把 `msg` publish 出去。
- *可选 UI*：[stage1/Index.ets](../stage1/Index.ets) 是只有双摇杆、状态文字和四个基础按钮的极简界面，欢迎直接让你的 AI Agent 改成喜欢的样式。

左右摇杆方向约定（屏幕右为正、上为正）：

| 四轴 | 对应摇杆 | +1 | -1 |
| --- | --- | --- | --- |
| `forward` | 右摇杆上下 | 上推（前进） | 下拉（后退） |
| `left` | 右摇杆左右 | 左推（左移） | 右推（右移） |
| `up` | 左摇杆上下 | 上推（上升） | 下拉（下降） |
| `yaw_left` | 左摇杆左右 | 左推（左转） | 右推（右转） |

### 2　个人笔记本 · 检查并同步

在学员仓根目录运行：

```powershell
python remote-helper/stage1_sync.py
```

只做本地静态检查（末尾加 `--check` 可仅检查不上传）。看到「同步完成」后进入下一步。

### 3　个人工作台 · 部署到 RoboPi

在 `~/work` 分别运行（一个传板端脚本，一个编装遥控 App）：

```bash
python3 stage1/deploy.py flight
python3 stage1/deploy.py app
```

看到「2 个文件已上传」和「遥控 App 已安装」即完成。以后只改 `flight.py` 就重跑 `deploy.py flight`，只改 `controller.ets` / `Index.ets` 就重跑 `deploy.py app`。两种部署成功后都会显示相同的两行启动命令。保留最后一组，轮到本人时再按**第 4 步**分两次执行。

### 4　个人工作台 · 连接 RoboPi 并启动

确认上一轮已结束、飞机在起点且已上锁后，复制**第 3 步**输出末尾为你生成的命令（**分次执行**，不要照抄别人账号）：

1. 在个人工作台终端 A 执行第一行 `hdc -t … shell`，进入本人的 RoboPi。
2. 看到板端提示符后，执行第二行 `cd … && . ./ros_env.sh && python3 flight.py`，保持终端 A 打开。
3. 看到「飞控桥接服务已就绪，监听本地端口 127.0.0.1:18765」后，点击 RoboPi 桌面图标打开遥控 App。

### 5　RoboPi · 一键连接并检查摇杆

点击 **「连接飞控」**，确认状态变为已就绪、未解锁。先不开赛，轻推左右摇杆确认方向和回零符合预期。

### 6　工作站 + RoboPi · 跑一轮竞速

1. 在工作站 **Race Panel** 选自己的编号（可选，01–08，同时计个人和小组），点一次 **「开始竞速」**。
2. 在 RoboPi 点 **「起飞」**，进入飞行状态后用双摇杆穿越赛门。
3. 完赛后松开摇杆等自动落地、上锁、复位，到[本组竞速榜](http://127.0.0.1:8090)查看成绩。提前结束可点 **「降落」** 或在 Race Panel 点「放弃本轮」。

### 7　收尾与交接

在工作站终端 A 执行 `uv run python stage1/run.py status` 确认 `Disarmed`：

1. RoboPi 点 **「强制断开」**，回到第 4 步进入 RoboPi 的终端 A，按 `Ctrl+C` 退出 `flight.py` 并 `exit`。
2. 换人时保留仿真和面板，下一位从第 4 步接手。
3. 全组结束后关闭 Race Panel，在工作站终端 A 执行：
   ```bash
   uv run python stage1/run.py down
   ```
