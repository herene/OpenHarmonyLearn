# 开源鸿蒙无人机实践-学生手册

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

- **[stage1/controller.ets](stage1/controller.ets)**（前端遥控逻辑）
  - `mapSticks`：左右摇杆 → 四轴 `[forward, left, up, yaw_left]`（注意左正与屏幕右正相反）
  - `buttonCommand`：按钮 → `'connect'` / `'disconnect'` / `'takeoff'` / `'land'`
  - `encodeInputPacket`：四轴钳位到 `[-1, 1]`，编码为 `{"type":"input","axes":[...]}`
  - *可选*：`shapeAxis` 可自由调死区和手感曲线。
- **[stage1/flight.py](stage1/flight.py)**（板端飞控桥，只需改最顶部的 3 个任务）
  - `parse_teleop_packet`（TODO 1a / 1b）：解析校验 `command` 按钮和 `input` 四轴报文
  - `axes_to_px4_control`（TODO 2）：四轴填入 `ControlMsg` 的 `pitch / roll / throttle / yaw`
  - `create_control_publisher` / `publish_control_msg`（TODO 3a / 3b）：从注释列出的候选话题中选出控制话题创建发布器，并把 `msg` publish 出去。
- *可选 UI*：[stage1/Index.ets](stage1/Index.ets) 是只有双摇杆、状态文字和四个基础按钮的极简界面，欢迎直接让你的 AI Agent 改成喜欢的样式。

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

# Stage 2 · 用 SUPER 飞过树林

先把 SUPER 编译好、传到 RoboPi，再写自己的飞行闭环。2.3 飞固定路线，2.4 在 RViz 自选目标。

<a id="build"></a>
<a id="super-build"></a>

## 2.1 交叉编译 SUPER，发送组件到 RoboPi

完成 [Stage 0 配对](manual/stage0.md#verify)后，在同一个 DSH 远程终端操作。先在工作站为 RoboPi 编译程序，再把产物传到板上。无需启动仿真。

### 1　个人工作台 · 进入 VoxelSky

~~~bash
python3 stage2/build_docker.py
~~~

若提示找不到脚本或请老师检查编译服务，先用 `whoami && pwd` 核对本人账号和家目录下的 `work`。位置正确时请教师恢复课堂，看到教师确认服务就绪后重试本步。多人使用时会排队。看到 `voxelsky:~$` 后继续。环境已配好 OpenHarmony 工具链和公共消息组件 `common`。

### 2　VoxelSky · 编译地图和规划器

先编译 **ROG-Map**。三行命令依次配置工程、编译、安装。看百分比和 `Built target rog_map`。

~~~bash
cmake -S rog_map -B build/rog_map
cmake --build build/rog_map -j2
cmake --install build/rog_map
~~~

再编译依赖地图的 **SUPER 规划器**。看到 `Built target fsm_node` 后完成安装。

~~~bash
cmake -S super_planner -B build/super_planner
cmake --build build/super_planner -j2
cmake --install build/super_planner
~~~

看一眼 `fsm_node` 的目标架构，找到 `ARM aarch64`，然后退出。

~~~bash
file install/lib/super_planner/fsm_node
exit
~~~

看到「已回到个人工作台」，说明编译产物已校验并存入本人的工作区。

### 3　个人工作台 · 打包并发送到 RoboPi

~~~bash
python3 stage2/transfer.py pack
~~~

核对「本次设备」中的账号和板卡，复制输出的**整行传输命令**执行。下面只示意格式。若已提示「组件已就绪」，直接进入 2.2。

~~~bash
hdc -t <本人设备> file send artifacts/robopi-stage2/components.tar <板端文件路径>
~~~

看到 `FileTransfer finish` 后再解包校验。若设备离线，检查供电和网线，重新执行本步的 `pack`。若更换了板卡，先按[换板流程](manual/stage0.md#reconnect)重新配对。

~~~bash
python3 stage2/transfer.py verify
~~~

看到「组件已就绪」即可。板端程序会在 2.3 启动。以后只改 `control.py`，从 [2.3 第 1 步](#deploy)重新同步即可。

<a id="assembly"></a>

## 2.2 写固定 A → B 的飞行闭环

**个人笔记本 · DSH 编辑器。** 先打开 [drone_sdk.py](stage2/drone_sdk.py)，按下面的顺序读方法注释和实现。

1. 搜索 `class DroneBase`。从 `__init__` 找到 `drone.super` 和 `drone.px4`。看看怎样取得传感器话题名，以及起飞和降落请求怎样影响 `running()` 的返回值。
2. 搜索 `class Super`。看看 `drone.super` 怎样接收两路输入、设置终点、判断到达和读取轨迹采样。想一想，同一轮读取两次采样，第二次会得到什么？
3. 写 TODO 3 前，再看 `Sample`、`enu_to_ned` 和 `class PX4`。找出哪一个向量需要原点偏移，以及发布前必须填齐哪些字段。

再打开 [stage2/control.py](stage2/control.py)，搜索 `TODO`，按顺序替换三处 `pass`。保留 SDK 导入、目标 B、函数签名和原有循环，不额外导入模块、添加循环、递归或直接修改框架属性。

### 1　TODO 1 · 订阅传感器，起飞后设定目标

在 `fly(drone)` 的循环前完成。A 是出生点，B 是相对 A 的东、北、上坐标，单位为米。

| 接口 | 怎么用 |
| --- | --- |
| `drone.get_sensor(["lidar", "odom"])` | 按顺序返回两个话题名，分别对应配准点云和里程计。用两个变量接收。 |
| `drone.super.subscribe(source)` | 每次传一个话题名。两个数据源各订阅一次，后续消息自动更新。 |
| `drone.takeoff()` | 单独写一行。框架在这里暂停，等工作站授权起飞并确认悬停稳定后继续。 |
| `drone.super.set_goal(B)` | 传入模板里的三元组 B，只设一次终点。 |

### 2　TODO 2 · 取出当前采样，决定继续飞还是降落

![SUPER 内部从建图到指令采样](manual/assets/stage2/super-planner.svg)

在 `while drone.running():` 内先判断到达，再取采样。

| 接口 | 返回值或动作 |
| --- | --- |
| `drone.super.arrived()` | 返回布尔值。为真时调用 `drone.land()` 请求降落，随后用 `return` 退出 `fly`。 |
| `drone.super.get_trajectory_sample()` | 返回当前的 `Sample` 或 `None`。每帧只能读一次，保存到变量 `cmd`。 |
| `drone.execute(cmd)` | 仅在 `cmd is not None` 时调用，进入 TODO 3。没有采样时等下一轮，不能据此判定到达。 |

### 3　TODO 3 · 把这一帧交给 PX4

在 `Drone.execute(self, cmd)` 里用 `px4 = self.px4` 取得飞控接口。三个字段都是同一时刻的三维向量。用 `enu_to_ned(vector, *, origin=(0, 0, 0))` 将东、北、上转换为北、东、下。

| 输入 | 转换要求 | 暂存接口 |
| --- | --- | --- |
| `cmd.position`（米） | 额外传 `origin=px4.origin_enu` | `px4.set_position(position)` |
| `cmd.velocity`（米/秒） | 只传向量 | `px4.set_velocity(velocity)` |
| `cmd.acceleration`（米/秒²） | 只传向量 | `px4.set_acceleration(acceleration)` |

每帧都要填齐三项，最后调用一次 `px4.publish()`。框架补齐时间戳和航向。

**自查**　原点为 `(10, 20, 0)`，输入为 `(2, 3, 1)`。位置转换后应为 `(23, 12, -1)`，速度转换后应为 `(3, 2, -1)`。

<a id="demo"></a>

## 2.3 部署与运行，观察从 A 到 B 的飞行

<a id="deploy"></a>

### 1　个人笔记本 · 同步 control.py 并部署

确认 2.1 的组件已就绪，上一轮板端程序已退出。在学员仓根目录执行

~~~powershell
python stage2/sync.py
~~~

遇到 SSH 指纹变化、板号或账号不匹配，先按[连接恢复](manual/stage0.md#reconnect)处理，再重试本步。若换过板，先回到 2.1 第 3 步传送组件。

核对「本次设备」和「板端个人脚本一致」。保留末尾打印的两条命令，第 3、4 步分别使用。以后修改了 `control.py`，保存后重做这一步，无需重新编译。

**每组一次一人。** 轮到本人后再做第 2–8 步。

<a id="start"></a>

### 2　共享工作站 · 启动本轮仿真和飞控

在共享工作站桌面打开终端，进入工作站仓库。

~~~bash
cd ~/ohuav/ohuav-workstation
~~~

启动 AirSim 和 PX4。工作站同时打开 RViz。这一轮先不要在地图上选点。

~~~bash
uv run python stage2/run.py up
~~~

看到「AirSim/PX4 已就绪」和「个人工作台入口已启动」，记下本轮编号。

### 3　个人工作台 · 连接 RoboPi

在 DSH 远程终端 A 执行第 1 步打印的第一条命令，等板端提示符出现。

~~~bash
hdc -t <本人设备> shell
~~~

### 4　RoboPi · 启动自己的 control.py

仍在终端 A，执行第 1 步打印的第二条命令。下面以 `student08` 为例，目录用本人输出。

~~~sh
cd /data/local/workspace/students/student08/stage2 && ./control start
~~~

板端加载你部署的 `control.py`，检查 TODO 1 的两路订阅和起飞请求。此时飞机仍在地面。核对 `run ID` 与工作站本轮编号一致，**保持终端 A 运行**。若编号不一致或已接入其他板端，先不要起飞，请老师核对。

### 5　个人工作台 · 确认自己的程序已就绪

保持终端 A 运行。另开一个 DSH 远程终端 **B**，在默认的 `~/work` 执行

~~~bash
python3 stage2/task.py status
~~~

核对本人账号、`control.py` 和本轮编号。刚启动时若显示「尚未就绪」或「状态已过期或缺失」，保持终端 A 运行，等几秒再执行一次 `status`。若持续未就绪，先不要起飞，请老师核对连接。

看到「任务空闲，飞控桥已就绪」且飞控已上锁，再看工作站的 RViz 画面。

- **Sensing → Live LiDAR returns** 的白色散点是雷达回波。
- **ROG-Map → Live occupied voxels (0.2 m)** 的青色方块是地图中的障碍物。

找一棵树，对照散点和方块，看树干在地图上占了多大范围。若账号或编号不符、状态未就绪，或一直看不到点云和地图，先不要起飞。

### 6　个人工作台 · 让飞机飞向 B

在**终端 B** 执行

~~~bash
python3 stage2/task.py set_goal B
~~~

这条命令授权仿真起飞。悬停稳定后，你写的 `drone.super.set_goal(B)` 才会把目标交给 SUPER。RViz 提前选的点不会覆盖 B。保持终端 B 运行，等待任务结束。

看终端 A 中带 `[control.py]` 的输出，对照自己的三个 TODO。

| 看到什么 | 哪段代码在起作用 |
| --- | --- |
| `takeoff()`、`set_goal(B)` | TODO 1 收到起飞授权，悬停稳定后把 B 交给 SUPER。 |
| `execute(cmd)` | TODO 2 每次取一个新采样，TODO 3 转换坐标并提交给 PX4。终端只展示第一帧的 ENU 和 NED 数据。 |
| 已请求降落 | 正常到达时 TODO 2 的 `arrived()` 返回真，学员代码调用 `drone.land()`。若是框架接管，查看输出中的原因。 |

终端中的目标值表示希望飞机怎样运动。对照下面的实际飞行效果，看看飞机如何跟随轨迹。

1. **看 AirSim**　无人机起飞后先在约 2 米处悬停 6 秒，再飞向 B 点。B 点相对起点向西约 37.57 米、向北约 231.76 米，高度为 6 米。
2. **看 RViz**　对照规划轨迹 **ExpTraj** 和实际航迹 **Path**，找一处绕开青色方块的弯道。
3. **看终端 B**　到达预设终点后无人机会自动降落。看到「SUPER 已到达预设终点并落地上锁」，核对本轮编号。若提前结束，记下最后的状态，按下一步确认落地情况。

**如果飞行和预期不同**，即使终端没有报错，也可以先记下飞机从哪一步开始偏离预期、当时在做什么。对照终端 A 最后一条 `[control.py]` 输出和终端 B 的任务结果，按[第 7–8 步](#close)收尾后再排查。

| 观察到的现象 | 收尾后先查什么 |
| --- | --- |
| 起飞悬停后就降落，没飞向 B | 终端 A 出现过 `set_goal(B)` 吗？如果有，再找首帧「已发布 PX4 目标」，区分目标设置和采样提交。 |
| 已经飞了一段，却在 B 点前降落 | 先看终端 B 有没有报告碰撞或通信中断。若终端 A 提示控制目标有误，检查后续每帧是否都使用了当前采样。 |
| 没有明确报错，但飞机在途中反复调整方向 | 对照同一处障碍物附近的规划轨迹和实际航迹。规划轨迹也在变化吗？还是飞机偏离了原有轨迹？ |

- 如果终端 A 只显示 `requested landing`，终端 B 显示「AirSim 报告新碰撞」，仅凭碰撞无法判断代码有错。保留本轮编号，确认收尾后可从[第 2 步](#start)重新运行。
- 如果终端 A 报出代码错误，对照下表检查 `control.py`。修改保存后从[第 1 步](#deploy)重新同步。

| 终端 A 提示 | 回到代码看哪里 |
| --- | --- |
| 无法从 `None` 读取 `position` 或提示 `NoneType` | 回到 TODO 2，检查同一轮是否读了两次采样。保存第一次的结果，只在它不为 `None` 时交给 `execute`。 |
| 收到 SUPER 采样但未提交 PX4 目标 | 看 2.2 第 2 步拿到 `cmd` 后是否调用了 `drone.execute(cmd)`，再看 2.2 第 3 步是否调用了 `px4.publish()`。 |
| 本轮发布前缺少 `px4.set_velocity()` | 行号可能指向 `publish()`。往上看，确认走到这一行的每个分支都设置了本轮速度。位置和加速度同理。 |
| PX4 位置与当前 SUPER 采样不一致 | 对照 2.2 第 3 步，检查位置转换是否传入了 `origin=px4.origin_enu`。速度和加速度只换轴和方向。 |

<a id="close"></a>

### 7　共享工作站 · 关闭本轮仿真

等终端 B 显示「SUPER 已到达预设终点并落地上锁」或「选点任务已结束并落地上锁」，确认 AirSim 中飞机已落地、任务已退出。回到第 2 步的工作站终端执行

~~~bash
uv run python stage2/run.py down
~~~

`down` 结束仿真并通知板端退出。看到「已停止；诊断日志保留」后继续第 8 步。若提示旧板端未确认退出或无法确认上锁，请保留窗口并联系老师。

**需要中止时**，在空闲的工作站终端用 `uv run python stage2/run.py land` 请求降落。仅收到降落请求时不要执行 `down`。若本轮提前结束，请老师确认落地上锁和任务退出后再关闭。

### 8　RoboPi · 退出板端

等终端 A 的程序退出，回到板端提示符后输入

~~~sh
exit
~~~

回到个人工作台后再交接。下一轮从第 2 步开始。

**怎么比较两轮飞行？** 选两次从 A 飞向 B 的记录，核对场景、目标和速度设置一致。找同一棵树，比较规划轨迹从哪侧绕过、实际航迹有没有偏离，以及哪里出现悬停或反复调整。用运行编号标记每一轮，提前结束的也保留最后状态。选点任务的路线不同，单独记录。

<a id="rviz"></a>

## 2.4 在 RViz 选点飞行

这次你来选终点。试试让飞机绕过一片树林，再在半路换个方向。

**准备新一轮**　上一轮按[2.3 第 7–8 步](#close)收尾后，直接重做[2.3 第 2–5 步](#start)。不用改代码或重新同步。确认本轮编号已更新，停在 `status`，跳过固定路线的 `set_goal B`。

### 1　共享工作站 · 找到选点和降落按钮

在 RViz 顶部找到 **2D Goal Pose**，左侧找到 **RViz Mission → End mission & land**。确认 **Global Options → Fixed Frame** 是 `world`。先别选点。

![RViz 选点工具和固定坐标系](manual/assets/stage2/rviz-goal.png)

### 2　个人工作台 · 起飞，等待选点

看终端 B 的 `status` 输出。确认「任务空闲，飞控桥已就绪」和 `rviz=waiting`。若已有目标，起飞后会直接飞向它，先核对坐标。若显示 `rviz=invalid`，按第 3 步重选空地，再查一次状态。

**即使还没选点，这条命令也会让仿真飞机起飞。** 在终端 B 执行

~~~bash
python3 stage2/task.py set_goal rviz
~~~

保持终端 A、B 运行。未预选目标时，等飞机悬停，RViz 面板会提示「Hovering — select 2D Goal Pose」。

### 3　共享工作站 · 选点，试试途中改道

- **飞到空地**　点击 **2D Goal Pose** 或按 **G**，在地图空地上按住左键，拖出箭头再松开。箭头起点就是目标，朝向不限，高度固定为 6 米。
- **绕过树林**　等飞机到点悬停，选一块树后的空地。看看规划轨迹从哪边绕，飞机实际怎么飞。
- **半路改道**　飞行中再选一个点，看新轨迹从哪里开始。最新的有效点会替换原目标，不用重新起飞。

选点范围为 X −60～20 米、Y −10～250 米。避开青色障碍物，越界的点不会打断当前航段。每段最多 300 秒，整轮最多 600 秒，等待选点也计入仿真时间。

### 4　共享工作站 · 降落并结束本轮

点击 **End mission & land**。面板会显示「Landing requested」或很快切换为 `landing`，观察 AirSim 中的飞机降落。关闭 RViz 窗口不会结束任务。

等终端 B 显示「选点任务已结束并落地上锁」，按[2.3 第 7–8 步](#close)关闭仿真、退出板端。若按钮不可用或任务提前结束，按第 7 步的中止说明处理。

# Stage 3 · AeroVLA 视觉导航

给 AeroVLA 看无人机前方和下方的画面，再告诉它要去哪里。模型一次给出一个动作。怎样把这些动作连起来，让无人机抵达目标？

- **3.1 编译并部署 pytcim**　在 VoxelSky 交叉编译厚摩的 Python 扩展，随 AeroVLA 推理程序上传到 RoboPi。
- **3.2 启动模型服务**　在 RoboPi 上启动 AeroVLA，观察一次推理的输入和输出。
- **3.3 完成既定任务**　编写 `stable_fly`，让无人机反复观测、推理和执行动作。
- **3.4 优化飞行策略（选做）**　分析 `stable_fly` 的飞行记录，尝试另外两种调度策略。
- **3.5 探索场景与提示词导航**　先找到目标，再用自己的提示词引导无人机飞过去。跳过 3.4 也可以参加。

<a id="pytcim-build"></a>

## 3.1 交叉编译 pytcim，发送推理程序到 RoboPi

[2.1](#build) 编译出了可以直接运行的规划器。这次用同样的方法，把厚摩提供的 C++ 源文件 `pytcim.cc` 编译成 Python 能加载的动态库 `pytcim`。AeroVLA 通过它调用 RoboPi 上的 NPU。

完成 [Stage 0 配对](manual/stage0.md#verify)后，在同一个 DSH 远程终端操作，记为**终端 A**。无需启动仿真。

### 01　个人工作台 · 进入 VoxelSky

~~~bash
python3 stage3/build_docker.py
~~~

多人使用时会排队。看到 `voxelsky:~$` 后继续。环境已配好 OpenHarmony 工具链、厚摩 SDK 和板端 Python 3.12 的编译依赖。

若找不到脚本或提示检查编译服务，用 `whoami && pwd` 核对本人账号和家目录下的 `work`。位置正确时请老师检查课堂环境。

### 02　VoxelSky · 编译并检查 Python 扩展

三行命令依次配置工程、编译、安装。看到 `Built target pytcim` 后，执行第三行把动态库放到本轮的安装目录。

~~~bash
cmake -S pytcim -B build/pytcim
cmake --build build/pytcim -j2
cmake --install build/pytcim
~~~

用 `file` 查看产物。找到 `shared object` 和 `ARM aarch64`，确认它是给 64 位 ARM 处理器用的动态库。文件名中的 `cpython-312` 对应板端 Python 3.12。检查完输入 `exit`。

~~~bash
file install/lib/pytcim.cpython-312-aarch64-linux-ohos.so
exit
~~~

看到「已回到个人工作台」，说明扩展已校验并存入本人的 `artifacts/pytcim/`。记下 `pytcim SHA-256` 后面的一串字符。3.2 会用它核对 RoboPi 实际加载的文件。

### 03　个人工作台 · 打包并发送到 RoboPi

三份模型由工作站提前下发。这次只发送刚编译的扩展、厚摩的 `tcim_lite` 模块和 AeroVLA 推理程序。重复实验时，先按[退出步骤](#stage3-cleanup)结束自己的模型服务。

~~~bash
python3 stage3/transfer.py pack
~~~

核对「本次设备」中的账号和板卡，确认 `pytcim SHA-256` 与第 02 步一致。复制输出的**整行传输命令**执行。下面只示意格式。

~~~bash
hdc -t <本人设备> file send artifacts/pytcim/aerovla.pyz <板端文件路径>
~~~

看到 `FileTransfer finish` 后再解包校验。若设备离线，检查供电和网线，重新执行本步的 `pack`。若更换了板卡，先按[换板流程](manual/stage0.md#reconnect)重新配对。若板卡仍在使用或缺少模型，请老师核对。

~~~bash
python3 stage3/transfer.py verify
~~~

看到「部署完成，未启动程序」即可。留在终端 A，按 3.2 启动模型服务。以后只改 `control.py`，无需重编或重传推理程序。

<a id="aerovla-infer"></a>

## 3.2 启动 AeroVLA 服务，试一次推理

**每人一块板，可以同时做。** 本节用两张现成的图片和一条提示词，让模型给出下一步动作。先猜一猜它会怎么飞，再看它的回答。这个实验只做推理，不执行动作。

| 在哪里操作 | 本节做什么 |
| --- | --- |
| 个人笔记本 | 打开手册看图。确认已完成 [3.1 编译和部署](#pytcim-build)。 |
| 个人工作台 | 在远程终端 A 核对账号和板卡，连接自己的 RoboPi。稍后另开终端 B，在 `~/work` 发请求、看结果。 |
| RoboPi | 在终端 A 的板端提示符下配置运行环境，手动启动 AeroVLA 服务。 |
| 共享工作站 | 不用操作桌面，也不用启动仿真。Stage 0 接入网线后，工作站会在 DHCP 分配地址时自动下发模型文件。 |

**板上会发生什么？** 课程已准备好三份 `.hmm` 模型文件。板上的 Python 程序通过 `tcim_lite` 调用 `pytcim`，这是厚摩 SDK 把 C++ 接口封装成的 Python 扩展。NPU 是负责执行模型计算的处理器。

1. 启动服务时，程序用 `load` 加载三份模型。服务就绪后，可以反复发请求。
2. 收到请求后，视觉模型（vision）先把两张图片转换成特征。预填充模型（prefill）把图片特征和提示词一起读入，得到第一个输出并保存上下文。
3. 解码模型（decode）复用这些上下文，逐步生成后续内容。每次执行模型都要准备输入、运行模型、读取输出，对应 `set_input`、`run`、`get_output`。
4. 服务把生成的内容解析成动作。稍后在终端 B 对照生成原文和动作，检查你能否从原文读出同样的结果。

### 01　个人工作台 → RoboPi · 配置 AeroVLA 运行环境

**个人工作台 · 核对账号和板卡**　继续在终端 A 的 `~/work` 执行下面的命令。脚本会按登录账号找到 Stage 0 配对的 RoboPi，检查厚摩 NPU 驱动是否已绑定。

~~~bash
python3 stage3/model.py driver
~~~

核对第一行的账号和 `RoboPi` 后面的地址。看到「已确认 xh2a_drv 绑定 PCI 设备」后，用这一行的完整地址替换 `<板卡地址>`，保留端口号，去掉尖括号。

~~~bash
hdc -t <板卡地址> shell
~~~

若提示配对或序列号不符，回到个人笔记本，按 [0.3 第 4 步](manual/stage0.md#verify)重新配对。若驱动检查失败，保留报错，请老师核对板卡和驱动。

**RoboPi · 配置运行环境**　等板端提示符出现，在终端 A 执行下面这行。保留开头的**点和空格**，让配置在当前终端生效。

~~~bash
. /data/local/workspace/stage3/aerovla_env.sh
~~~

脚本读取 `model-current.json`，找到程序目录和模型目录，检查服务程序和三份预编译模型。随后进入程序目录，设置模型路径、Python 依赖、`pytcim` 接口和厚摩运行库的搜索路径。

**RoboPi · 核对刚编译的扩展**　看到「AeroVLA 环境配置完成」后，在终端 A 执行下面一行。脚本按推理程序的方式导入 `pytcim`，打印实际加载的文件路径和 SHA-256 摘要。

~~~bash
python3 service.py --check-pytcim
~~~

**怎么确认**　核对 `pytcim 路径` 指向程序目录下的 `tcim_python/tcim_lite/`，且 `pytcim SHA-256` 与 3.1 编译后记下的摘要一致。确认后留在终端 A 做第 02 步。若导入失败、路径或摘要不符，保留输出，回到 3.1 核对扩展摘要和部署结果。

### 02　RoboPi · 手动启动 AeroVLA 模型服务

在终端 A 的 RoboPi 上依次执行下面四条命令。第 1 条在板端命令行输入，看到 `>>>` 后，在**同一个 Python 会话**里逐条输入第 2–4 条。

#### 1　检查厚摩 NPU 驱动

~~~bash
python3 -u -i service.py --check-npu
~~~

看到「已确认 xh2a_drv 绑定 PCI 设备」和 `>>>` 后继续。若出现 `RuntimeError`，保留报错，请老师核对板端驱动。

#### 2　监听 RoboPi 本机的 8084 端口

~~~python
server = listen()
~~~

看到「已监听 127.0.0.1:8084」后，继续在终端 A 做第 3、4 步。模型加载完成后，服务才能处理请求。**等终端 A 显示 `AeroVLA ready` 后，再到终端 B 查询状态。** 若提示 `Address already in use`，先检查是否已有模型服务在运行。

#### 3　加载模型配置、词元映射表和词嵌入矩阵

**先看实现**　在 DSH 的个人工作台打开 `/workspace/classroom/houmo/src/aerovla/` 下的 `service.py` 和 `runner.py`。从 `service.py` 的 `load_assets()` 跟到 `runner.py` 中的同名函数，看看程序怎样把 `assets.json`、`id2token.json` 和 `token_embedding.npy` 分别读入 `cfg`、`id2token` 和 `emb`。生成上限 `20` 是在哪里设置的？

回到终端 A，在 `>>>` 后输入下面一行。

~~~python
assets = load_assets()
~~~

看到「模型资源已加载」，核对生成上限为 `20`，再看词元数和词嵌入矩阵的形状。

#### 4　加载三份预编译模型，启动推理服务

**先看实现**　在 `service.py` 的 `serve()` 中找到创建 `AeroVLARunner` 的那一行，再打开 `runner.py` 中这个类的 `__init__()`。程序通过 `tcim_lite` 调用 `pytcim`。对照三次 `tcim.runtime.load()`，找出视觉、预填充和解码模型各自对应的 `.hmm` 文件。

再回到 `serve()`，看看程序怎样用 `make_handler(runner)` 把加载好的模型接入第 2 步创建的 HTTP 服务，再用 `server.serve_forever()` 持续接收和处理请求。回到终端 A，在 `>>>` 后输入下面一行。

~~~python
serve(server, assets)
~~~

看到 `AeroVLA ready on 127.0.0.1:8084` 后，保持终端 A 开启，等待推理请求。

**怎么确认**　在 DSH 的同一个个人工作台新开终端 **B**，在 `~/work` 执行下面的命令。

~~~bash
python3 stage3/model.py status
~~~

看到 `AeroVLA ready` 和 `busy=False`，表示服务已就绪且空闲。若提前查询导致超时，等终端 A 显示 `AeroVLA ready` 后，在终端 B 重新执行上面这条命令。确认就绪后，继续在终端 B 做第 03 步。

**怎样退出**　后面的飞行实验会继续使用这个服务。保留终端 A，等自己做完 Stage 3 后，按[3.5 第 07 步](#stage3-cleanup)释放模型资源。

### 03　个人工作台 · 远程终端 B 指定图片和提示词，查看推理结果

先在笔记本上看任务 48 的两张参考图。前方有哪些地标？无人机正下方有什么？

| 前视图 | 下视图 |
| --- | --- |
| ![任务 48 前视图](stage3/assets/task48-reference-front.png) | ![任务 48 下视图](stage3/assets/task48-reference-down.png) |

回到终端 B。给 `--image` 依次传入**前视图、下视图**，用 `--prompt` 告诉模型「向正前方飞，寻找目标」。保留英文引号。

~~~bash
python3 stage3/model.py infer --image stage3/assets/task48-reference-front.png stage3/assets/task48-reference-down.png --prompt "Fly straight ahead and find the target."
~~~

**推理结束后去哪里看图？**　在 DSH 切到**个人工作台**，展开左侧文件树里的 `stage3`，打开 `inference.png`。完整路径是 `~/work/stage3/inference.png`。左侧是两张输入图，右侧是模型建议。箭头朝上表示正前方，距离看「前进」一栏。

每次成功出图都会覆盖这个文件。想留存就先另存一份。若终端 B 提示「本次对比图未更新」，文件里可能还是上次的结果，以终端为准。

脚本先检查模型是否空闲。看到 `busy=True` 就等当前请求结束再试。若服务未就绪，回到终端 A 查看加载进度或报错。

在终端 B 核对两行「输入图片」的顺序，再读「输入提示词」。脚本会在这句课堂指令后补上任务 48 的目标描述。结合画面猜一猜模型会怎么做，再看这次推理的返回值。

| 字段 | 怎么读 |
| --- | --- |
| `text` | 模型生成的原文。找出动作编码或停止标记 `LAND`。 |
| `action` | `fwd` 表示前进距离（米），`down` 表示向下的位移（米，负值为上升），`yaw` 表示转向角（弧度）。 |
| `should_stop` | `true` 表示模型建议停止，`false` 表示建议继续。 |

**怎么确认**　看到「单次推理完成，未执行动作。」后，用自己的话说出模型建议的下一步。如果模型建议停止，结合前视图和下视图判断你是否认同。

**再试一次（可选）**　仍在远程终端 B，保持两张图片不变，只把提示方向换成左侧。对比两次的提示词、`yaw` 和 `should_stop`，看建议有没有变化。

~~~bash
python3 stage3/model.py infer --image stage3/assets/task48-reference-front.png stage3/assets/task48-reference-down.png --prompt "Fly to your left and find the target."
~~~

再次打开同一张 `stage3/inference.png`。两张输入图片和顺序都没变时，右侧上方显示上次结果，下方显示本次结果。

保留远程终端 A 和 B，下一节继续使用已加载的模型。

## 3.3 编写 stable_fly，完成既定任务

**01–03 每人并行完成。** 保留 3.2 的远程终端 A，让本人 RoboPi 上的模型继续运行。回到个人笔记本写代码。

### 01　个人笔记本 · 看懂一次观测怎样变成下一步动作

在 [2.2](#assembly) 中，你给 SUPER 设定终点 B，再逐帧取出轨迹采样交给 PX4。这次，AeroVLA 每看一组前视图和下视图，只给出下一步动作。你要决定什么时候取下一组图，什么时候执行模型的建议。

<a id="flight-tools"></a>

在 DSH 编辑器里打开 [flight_tools.py](stage3/framework/flight_tools.py)，搜索 `class FlightTools`，按下面的顺序读方法注释和实现。

1. 先看 `arrived()` 和 `stable()`。飞机刚到位时，为什么还不能说它已经停稳？
2. 写 TODO 1a 前，看 `observe()`、`infer_async()` 和 `pending()`。还没拿到新图时，`observe()` 返回什么？
3. 写 TODO 1b 前，从 `ready()`、`result()` 读到 `action_to_goal()` 和 `execute()`。模型已经回答，动作还没执行，这时 `pending()` 和 `ready()` 分别返回什么？

### 02　个人笔记本 · 补全 stable_fly

再打开 [stage3/control.py](stage3/control.py)，在 `main()` 中保留 `do_fixed_prompt()` 和 `flight_policy = stable_fly`。本轮用任务 48，框架根据无人机与目标的相对位置生成提示词。

搜索 `TODO 1a`，在 `stable_fly` 中按顺序完成下面两项，删掉这个函数里的 `raise NotImplementedError(...)`。保留另外两种飞法的占位代码。框架会反复调用 `stable_fly`，条件不满足就等下一次调用，不在函数里用 `while` 或 `sleep` 等待。

1. **TODO 1a · 取图并发起推理**　飞机停稳且没有待处理的请求时，尝试取一组观测。拿到新观测才提交请求。
2. **TODO 1b · 取出动作并计算目标**　结果已返回且飞机仍然停稳时，用执行这一刻的位置和机头朝向计算目标，交给框架执行一次。模型建议停止时由框架处理。

**自查**　停稳后，前两次调用都没拿到新图，第三次才拿到。到这里应当只发出一次请求。如果模型回答时飞机又晃动了，等它重新停稳再执行，不要重复提交。

### 03　个人笔记本 · 检查并同步 control.py

保存文件，在本地 PowerShell 的学员仓根目录执行。

~~~powershell
python remote-helper/stage3_sync.py
~~~

**怎么确认**　先看到「作业静态检查通过」和 `stable_fly`，再看到「同步完成」、本人账号和 `~/work/stage3/control.py`。这一步只把作业传到个人工作台。若只想检查本地代码，在命令末尾加 `--check`。改完代码后重新同步。

### 04–08　小组轮换 · 每人完成一轮任务 48

**工作站 · 每组一人操作，其他组员一起观察。** 先排好顺序。每轮只有一位学员启动自己的控制程序，其他人可以继续写代码。保留 3.2 的远程终端 A，模型服务不用重启。

**04　工作站 · 启动 AirSim 和 PX4**

在共享工作站桌面打开本机终端，依次执行。脚本会使用工作站已配置的仿真环境。

~~~bash
cd ~/ohuav/ohuav-workstation
~~~

~~~bash
uv run python stage3/run.py up
~~~

执行 `up` 后，工作站直接启动本组仿真。每轮重新执行一次 `up`，无需输入学员账号。

**怎么确认**　工作站桌面出现 AirSim 场景，浏览器打开 Dashboard。若浏览器没有自动打开，在工作站访问终端打印的 Dashboard 地址。等终端显示「AirSim/PX4 已就绪」和 `Task 48`，终端回到命令行后，轮到的同学做第 05 步。

**05　个人工作台 · 部署到自己的 RoboPi**

轮到你的时候，回到 3.2 的远程终端 B，在 `~/work` 执行。工作站根据发起部署的账号找到 Stage 0 配对的板卡，生成本轮通信配置。第 06 步在板上启动控制程序后，RoboPi 就会连接本组仿真。

~~~bash
python3 stage3/deploy.py
~~~

**每轮都执行一次，包括代码没改的重测。** 首次部署会传输完整程序和任务配置。以后脚本会校验板上已有文件，只补传有变化、缺失或损坏的文件。看到「程序文件 SHA-256 通过 · 复用 31/31」这样的提示，表示所有程序文件都已复用。本轮仍会生成新的运行编号，请用本轮打印的启动命令。

**怎么确认**　看到「接入本轮」和「部署完成」，核对本人账号、板卡地址和任务编号，记下本次运行编号。同一个任务可以飞多轮，每轮的运行编号都不同。末尾会打印两条命令。保留终端 B，它还要等本轮结束后回收日志。

**06　个人工作台 → RoboPi · 启动 control.py**

第一次操作时，在 DSH 同一个远程工作台新开终端 C，直接执行下方第 1 条。

**重复实验时**　只有上一轮控制程序已退出、终端 C 仍显示 RoboPi 的 `#` 提示符时，才在终端 C 执行下面这行，退回个人工作台。

~~~bash
exit
~~~

看到个人工作台的提示符后，将第 05 步**本轮新生成**的两条命令分两次复制，每次只执行一条。

1. **个人工作台**　在终端 C 复制「进入本人 RoboPi」下方以 `hdc -t` 开头的整行命令，执行后等板端提示符出现。
2. **RoboPi**　仍在终端 C，复制「在板端提示符下启动」下方以 `cd /data/local/workspace/` 开头的整行命令。它会进入个人部署目录，核对本轮编号，启动控制程序。

**怎么确认**　终端 C 显示「启动控制程序」后保持开启，回到个人工作台的终端 B。

**07　个人工作台 · 开始任务，观察飞行**

在终端 B 核对本轮编号，看到「确认终端 C 已启动本轮控制程序」后按回车开始任务。若提示「等待本轮控制程序和相机就绪」，稍等再按回车。看 Dashboard 上的前视图、下视图和模型动作，观察无人机停稳后到下一次移动之间等了多久。

**08　个人工作台 → 工作站 · 看图自检并交接**

- **个人工作台**　确认落地上锁后，终端 C 的控制程序退出，终端 B 自动回收日志。先对照第 05 步的运行编号确认日志属于本轮，再在「Stage 3 回收日志自检」中核对本轮策略（第一轮为 `stable_fly`），查看平均飞行间隔、步数、最近距离和模型 STOP。按「板端日志」给出的路径打开「最近一帧」的 `front.png` 和 `down.png`，对照[参考前视图](stage3/assets/task48-reference-front.png)里的红砖楼和高树，再看[参考下视图](stage3/assets/task48-reference-down.png)里草地与步道交界处的人。你能认出哪些特征？如果看不清，可以翻看前后几帧，距离和 STOP 只作参考。
- **工作站**　控制程序退出后，仿真会自动关闭。等本轮学员的终端 B 显示「本轮已交接」，下一位同学再从 **04** 开始，重新执行 `up`。

如需中途结束本轮，在共享工作站仓根执行 `uv run python stage3/run.py down`，等本轮控制程序退出后再交接。

若未确认落地上锁、控制程序退出或出现「轮换中断」，保留现场请老师核对，先不要换人或重复启动。改完代码要重新执行 **03**，在下一轮部署后才会生效。

若碰撞后导航提前结束，先确认落地上锁，再保留本轮编号、最后画面和报错。若日志回收失败或编号不符，保留终端 B 的输出，请老师核对，别拿上一轮的图片补交。

## 3.4 分析飞行耗时，优化调度策略（选做）

**每次只改一处。** 三种飞法都用 [同一套工具](#flight-tools) 发起异步推理，也都要等飞机停稳、模型回答后才执行移动动作。

| 策略 | 什么时候开始取图？ | 用哪一刻的位姿算目标？ |
| --- | --- | --- |
| `stable_fly` | 停稳后 | 执行时 |
| `hush_fly` | 刚到位就尝试 | 执行时 |
| `async_fly` | 刚到位就尝试 | 拍图时 |

三种策略用同一套停稳条件。轨迹结束后，位置误差不超过 0.2 米、速度不超过 0.1 米/秒、航向误差不超过 2°，连续保持 0.5 秒仿真时间才算停稳。每次仍用任务 48 和 `do_fixed_prompt()`。看数据、写代码可以各自进行，试飞按 3.3 第 04–08 步轮换。

### 01　个人笔记本 · 请 DSH 找出 stable_fly 在等什么

**观察提示 · 卡顿**　无人机飞一段，停住很久才继续。它是在等机身停稳，还是已经停稳了，仍在等模型回答？

3.3 第 08 步回收日志时，[计时工具](stage3/profile.py)会把有效计时记录导出为两份 CSV。`profile_steps.csv` 汇总每一步的耗时，`profile_timeline.csv` 记录每段活动的起止时间。两份表都在你的个人工作台，字段见[计时说明](stage3/PROFILE_PROMPT.md)。

在笔记本上打开学员仓的 DSH 对话，试试下面这段提示词。DSH 通过 SSH 读取个人工作台的数据，不用自己下载 CSV。后续实验中，看到值得追查的现象，随时可以用自己的话提问。

~~~text
请按 stage3/PROFILE_PROMPT.md 通过 SSH 读取我工作台上任务 48 最近一轮 stable_fly 的记录。给我一张中文时间轴图，放大停稳后等得最久的完整一步，标出首次到位、停稳和推理请求。结合全轮耗时占比解释，飞机停稳后在等什么？如果提前拍图，哪段等待可能和推理重叠？只分析，不改代码。
~~~

**怎么看图**　找到 DSH 标出的那一步。对齐上下两行，看推理开始时飞机是否已经停稳。再找出「首次到位」到「停稳」之间的时间，想一想这段时间能不能用起来。

### 02　个人笔记本 · 写 hush_fly，提前拍图

回到 [control.py](stage3/control.py)，把 `stable_fly` 中自己写的代码复制到 `hush_fly`，替换占位异常。保留原来的 `stable_fly`。

**只改取图时机。** 在发请求的条件中，把 `tools.stable()` 换成 `tools.arrived()`。刚到位就尝试取图，拿到新图就发起推理。执行前仍要等飞机停稳、结果就绪，继续用 `tools.current_pose()` 计算目标。

**自查**　如果模型在飞机停稳前就给出了移动建议，哪一处判断能让飞机等到停稳再动？核对后，在 `main()` 选择 `flight_policy = hush_fly`。

按 3.3 第 03 步检查并同步，确认策略名是 `hush_fly`。轮到你时重复 3.3 第 04–08 步。看 Dashboard，停顿有没有缩短？留意飞机接近目标时有没有反复左右修正。

### 03　个人笔记本 · 写 async_fly，用拍图时的位姿计算目标

拍图后，飞机可能又往前滑了一段，机头也可能转了。模型说的「向前」，指的是哪一刻的前方？

**只改计算目标用的位姿。** 把 `hush_fly` 中自己写的代码复制到 `async_fly`，替换占位异常。保留取图和执行的条件，把传给 `action_to_goal()` 的 `tools.current_pose()` 换成 `tools.observation_pose()`。

沿着 [action_to_goal()](stage3/framework/flight_tools.py) 找到下面两处减法。注意每次减去的是什么。

1. 在 [execution.py](stage3/framework/execution.py) 搜索 `target_correction_ned`。同一个动作，分别用拍图和执行时的位姿计算，两个目标相差多少？
2. 在 [motion.py](stage3/framework/motion.py) 搜索 `class Motion`，看 `sample()` 里的 `delta`。从这段轨迹的起点到选定的目标，还要飞多远？

**自查**　拍图时飞机在 0 米处，执行时已向前滑到 0.15 米处，机头朝向不变。模型建议向前飞 1 米。`hush_fly` 的目标在 1.15 米处，`async_fly` 的目标在 1 米处。以前进为正方向，核对两次计算的结果。

- 换用拍图位姿后，新目标与原目标的位置差为 `1.00 - 1.15 = -0.15` 米。
- 飞机从当前位置到新目标，还要向前飞 `1.00 - 0.15 = 0.85` 米。

在 `main()` 选择 `flight_policy = async_fly`，重复 3.3 第 03–08 步。观察飞机接近目标时的转向和修正动作。

在终端 B 的「板端日志」目录中，用 `profile_steps.csv` 的 `step` 对应 `actions.jsonl` 的 `inference_step`。`obs_exec_drift_m` 是拍图与执行位置之间的直线距离，`target_correction_ned` 是两个目标在北、东、下三个方向上的差值。两者的单位都是米。

想用自己的数据核对计算过程，可以把下面这段话发给 DSH。

~~~text
请按 stage3/PROFILE_PROMPT.md 分析我在任务 48 最近一轮 async_fly 的记录。选目标位置差最大的一步，列出拍图位姿、执行位姿和动作。把实际目标减去执行位置，再把实际目标减去按执行位姿算出的目标。用本步数字逐项写出两道减法，解释各自的结果。核对这一轮代码实际用了哪一刻的位姿。只分析这一轮，不改代码。
~~~

两个目标重合也可能是正常结果。先看两次位姿是否相同。位置差很小而转角较大时，仍可能算出不同的目标。需要跨轮对比时，再告诉 DSH 要比较的策略或运行编号。

### 04　小组验收 · 展示自己的飞行结果

选一轮你想分享的飞行，告诉组员你改了什么。打开个人工作台远程终端 B 的「Stage 3 回收日志自检」，任选一种方式展示。

- **平均飞行间隔**　展示策略名、平均间隔和样本数，讲讲飞机多久收到一次新动作。比如连续下发 4 次动作，就有 3 个间隔。结合你看到的停顿或晃动，说说飞起来是否更连贯。
- **任务报告**　展示本轮步数、最近距离、模型是否建议停止和落地上锁状态。打开「最近一帧」的前视图或下视图，指出判断无人机是否找到目标的画面依据。

如果跑过多种策略，选同一任务、同一提示词下模型给出相同动作的两步。把每轮的运行编号、拍图时刻、执行时刻和两次位姿记在一起。比如两次都选了「向前」，执行时机头已经转了多少？用这个差异解释为什么同一个动作会飞向不同的位置。

可以带上自己分析出的图表。一次实验也可以展示，结果没有改善时，讲清楚你观察到了什么、下一次想改哪里。

## 3.5 探索场景，用提示词引导无人机

**全组一起找一次，每个人再独立试飞。** 这次要让无人机找到广场上的圆形喷泉，停在喷泉上方。先看两张参考图，商量从空中怎样认出它。

| 前视图 · 看周围的地标 | 下视图 · 确认喷泉 |
| --- | --- |
| ![前方道路、绿篱和住宅楼](stage3/assets/fountain-reference-front.png) | ![广场上的圆形喷泉和长椅](stage3/assets/fountain-reference-down.png) |
| 弯道对面有一排绿篱，后面是深色屋顶的浅色住宅楼。 | 浅色方砖铺成的广场上有一座圆形水池，池心有深色雕塑。图中水池右边有三张长椅。 |

### 01　共享工作站 · 全组启动一次自由探索

等上一轮学员的终端 B 显示「本轮已交接」。每个人都保留远程终端 A 的模型服务。

一位组员在工作站桌面的本机终端执行。

~~~bash
cd ~/ohuav/ohuav-workstation
uv run python stage3/run.py explore-up
~~~

**怎么确认**　看到「自由探索已就绪」，切到 AirSim。现在只移动相机。相机位于[预设起飞点](stage3/assets/fountain-start.json)上方 2 米，朝向 180°，和稍后无人机起飞后的视角一致。先记住正前方有什么。

### 02　共享工作站 · 一起找喷泉，标记位置

一人操作相机，其他人对照参考图找地标。用方向键移动，PageUp / PageDown 升降，A / D 左右转向，W / S 调整俯仰。可以先升高看看广场在哪里，再降下来确认喷泉。

找到喷泉后，调整相机，让**下视图中心对准喷泉中央的雕塑**。停稳后，在工作站终端执行下列命令。工作站会用下视图中心的深度和相机姿态计算选点坐标，同时保存两张图。

~~~bash
uv run python stage3/run.py explore-capture
~~~

**全组核对**　看到「喷泉选点已保存」后，按「探索截图」给出的目录打开 `front.png` 和 `down.png`。确认下视图中心落在喷泉上。程序不会自动识别喷泉，若中心落在路面或长椅上，调整相机后重新截图。以本次探索最后一次成功选点为准。确认后关闭探索。

~~~bash
uv run python stage3/run.py explore-down
~~~

看到「自由探索已关闭」即可。全组可以复用这次选点，每次试飞仍从预设起点出发。重新启动探索后需要重新选点。

### 03　个人笔记本 · 各自写英文提示词，选择飞行策略

打开 [stage3/control.py](stage3/control.py)。在 `do_custom_prompt()` 里填写 `text`，保留 `return text`。用英文描述喷泉外观和附近的地标，不要写固定的转向指令。你填写的描述保持不变。

~~~python
text = "The target is a round fountain with a dark sculpture in the center of a paved plaza."
~~~

在 `main()` 中修改这两行。跳过 3.4 的同学直接用 `stable_fly`。也可以换成自己完成的 `hush_fly` 或 `async_fly`。

~~~python
prompt_text = do_custom_prompt()
flight_policy = stable_fly
~~~

### 04　个人笔记本 · 检查并同步

保存文件，在本地 PowerShell 的学员仓根目录执行。

~~~powershell
python remote-helper/stage3_sync.py
~~~

**怎么确认**　核对策略名、「自定义提示词」后的英文原文和「同步完成」后的本人账号。若仍显示「固定提示词」，回到第 03 步检查 `main()`。同步后先保留这一版，等本轮结束再改。

### 05　共享工作站和个人工作台 · 每人从同一起点试飞

**共享工作站**　每次试飞都在第 01 步的工作站终端重新执行下面的命令。工作站从预设起点启动 AirSim 和 PX4。

~~~bash
uv run python stage3/run.py up --fountain
~~~

看到「AirSim/PX4 已就绪」和「喷泉」后，终端回到命令行。若提示缺少选点，回到第 01–02 步重新探索和截图。

**个人工作台 → RoboPi**　轮到你时，在远程终端 B 的 `~/work` 执行。工作站会读取你已同步的提示词，生成本轮任务。

~~~bash
python3 stage3/deploy.py
~~~

在终端 B 核对「本轮喷泉选点」的截图名、本人账号和 `Task custom-` 开头的任务编号。按 3.3 第 06 步在终端 C 分两次执行本轮打印的命令。如果 C 还在上一轮的板端提示符，先用 `exit` 退回个人工作台。看到「启动控制程序」后，回到终端 B 按回车开始任务。一起看 Dashboard，对照提示词，观察无人机在哪里转向、在哪里停下。

**交接**　等终端 B 回收日志并显示「本轮已交接」。本次命令随即结束，下一人重新执行第 05 步。未确认落地上锁时保留现场，请老师核对。

### 06　个人工作台 · 对照参考图，自检飞到了哪里

在远程终端 B 的「Stage 3 回收日志自检」里核对自己的提示词和策略。沿「板端日志」给出的路径打开本轮 `observations/`，从编号最大的文件夹往前看几步。每次对照同一步的 `front.png` 和 `down.png`。

| 参考前视图 · 飞到广场附近了吗？ | 参考下视图 · 能认出喷泉吗？ |
| --- | --- |
| ![弯道对面的绿篱和浅色住宅楼](stage3/assets/fountain-reference-front.png) | ![圆形水池、池心雕塑和三张长椅](stage3/assets/fountain-reference-down.png) |
| 找找弯道、绿篱和浅色住宅楼。机头朝向不同，看到的楼也可能不同。 | 看圆形水池里有没有深色雕塑，旁边有没有一排长椅。飞行高度不同，水池大小也会变化。 |

**自己判断就好。** 如果喷泉出现在下视图里，看看它最后还在画面中，还是已经从边缘移出了。只认出附近的楼和道路，也可以记下「到了广场附近，还不能确认看到喷泉」。

画面不用和参考图完全一致，模型发出 STOP 也只是一条线索。无需提交截图或重飞到成功。想再试一次，可以改写一句地标描述，再按第 03–05 步试飞。

<a id="stage3-cleanup"></a>

### 07　结束 Stage 3，释放模型资源

**个人工作台 · 确认本轮结束**　飞行结束后，确认已落地上锁、终端 C 的控制程序已退出、终端 B 已回收本轮日志并显示「本轮已交接」。只做了单次推理的同学直接关闭自己的模型服务。

**RoboPi · 关闭 AeroVLA**　在运行模型服务的终端 A 按 Ctrl+C。看到 Python 提示符 `>>>` 后，输入下面这行，退出 Python，释放模型和 8084 端口。

~~~python
exit()
~~~

**RoboPi · 退回个人工作台**　看到板端提示符 `#` 后，在终端 A 执行下面这行。终端 C 若也停在板端，在 C 中再执行一次。

~~~bash
exit
~~~

**共享工作站 · 结束轮换**　任务 48 和喷泉试飞都会在交接后自行结束。如果只启动了仿真，确认无人接入后，在工作站仓根目录执行下面的命令。

~~~bash
uv run python stage3/run.py down
~~~

**怎么确认**　终端 A 和用过的终端 C 都回到个人工作台。全组结束后，工作站上的 AirSim 场景已关闭。

# Stage 4 · Jev Agent

先让模型做一道选择题，再给它配一个看图找东西的工具。到了 4.2，你会把这两种能力接起来，让无人机在仿真中跟随黄色皮卡。

| 模型 | 在哪里运行 | 在 Agent 里做什么 |
| --- | --- | --- |
| Jev | 共享工作站的 RTX 4090 | 读取当前情况，给候选动作分配概率，选出下一步。 |
| Grounding DINO | 每个人的 RoboPi | 根据图片和文字提示找目标，返回位置、名称和置信度。 |
| DeepSeek | 远程 API | 把任务拆成阶段，审核执行结果，决定继续还是重试。4.3 再用。 |

## 4.1 部署模型，体验决策和检测

**全组共享一个 Jev，每人启动自己的 Grounding DINO。** 这一节无需启动 AirSim 和 PX4。如果刚做完 Stage 3，先按 [Stage 3.5 第 07 步](#stage3-cleanup)退出 AeroVLA 并释放模型资源。

### 01　共享工作站 · 启动 Jev（全组一次）

**教师课前核对**　确认工作站仓根的 `.venv/bin/python` 可执行，Jev 使用该环境。检查模型文件和空闲显存。

**一位组员操作**　在共享工作站桌面打开本机终端，执行下面两行。第一行进入管理员仓库，第二行用 PC 已有的环境启动服务。若提示找不到解释器或模型，保留报错并请教师核对配置，不要重新安装依赖。

~~~bash
cd ~/ohuav/ohuav-workstation
uv run python stage4/jev.py
~~~

**怎么确认**　看到「Jev 已就绪」和 `jev-decision`，告诉组员可以开始。保留启动服务的窗口，后面的小循环还会用到它。

### 02　个人笔记本 · 写一道选择题，看看 Jev 怎么选

打开 [stage4/question.py](stage4/question.py)，试试这道常让大模型犯难的题。

> 我想去洗车，洗车店离我家只有 50 米。我该走过去还是开车去？

你可以用文件顶部注释里的问题和两个选项，也可以自己出题。

写好 `question` 和 `options`。把做决定需要的线索写进问题，每个选项用引号括起来，选项之间用英文逗号分隔。可以写 2～16 个不同的选项。保留最后一行调用。

~~~python
ask_jev(question, options)
~~~

先猜 Jev 会选哪一项。保存文件，在笔记本终端的学员仓根目录执行。

~~~powershell
python stage4/question.py
~~~

**怎么看结果**　[ask_jev](stage4/jev.py) 通过个人工作台向共享 Jev 发一次请求。笔记本终端会列出各选项的概率和横条，`▶` 标出 Jev 的选择。看第一名和第二名相差多少，结果和你猜的一样吗？

**再试一次**　假如 Jev 让你走过去，车怎么办？这次只把「我想去洗车」换成「我想去问问洗车多少钱」。距离和选项都不动，重新运行。「走过去」的概率升了还是降了？两次去店里的目的有什么不同？

<a id="dino-infer"></a>

### 03　个人工作台 · 部署 Grounding DINO

和 [3.2](#aerovla-infer) 一样，先在板上启动模型服务，再发图片和提示词。这次用课程准备好的 `pytcim`，无需重新编译。只做图片检测时，完成 [Stage 0 配对](manual/stage0.md#verify)后可以直接做第 03–05 步，无需启动 Jev 或仿真。

在 DSH 个人工作台执行下面的命令。

~~~bash
python3 stage4/dino.py deploy
~~~

看到「DINO 部署完成」，核对账号、板卡地址和「本人话题」。即使所有文件都显示「校验一致，复用」，也要继续第 04 步启动服务。

### 04　个人工作台 → RoboPi · 启动检测服务

像 3.3 连接板卡时一样，**从刚才的部署输出逐行复制命令**。每行成功后再执行下一行。

1. **个人工作台**　执行 `hdc -t` 开头的整行命令，等板端提示符出现。
2. **RoboPi**　执行 `cd` 开头的命令进入程序目录，再执行 `. ./dino_env.sh` 加载环境。保留开头的点和空格。
3. **同一个 RoboPi 终端**　执行 `python3 -u ros_service.py` 开头的整行命令。模型路径、分词器目录和本人话题都已填好。

看到 `DINO ROS ready`，核对后面的话题和第 03 步一致，例如 8 号同学应看到 `/stage4/dino/student08`。保留这个终端，4.2 还要用它。

<details open>
<summary>部署或启动没成功？</summary>

- 提示「DINO 已在运行」时，回到原终端。确认服务仍在运行且话题属于自己，直接做第 05 步。若话题不符或提示「板端已有不同文件」，保留现场请老师核对。
- 启动时报 NPU 错误时，在 RoboPi 终端检查设备。应列出两个节点，最后一行应为 `1`。

~~~bash
ls -l /dev/xh2a_ctl0 /dev/xh2a_ipu0
LD_LIBRARY_PATH=/data/local/houmo-sdk/lib:/data/local/houmo/lib:$LD_LIBRARY_PATH /data/local/houmo/bin/get_devices --num xh2
~~~

- 若服务启动后收不到请求，先核对本人话题。在另一个个人工作台终端用第 03 步输出的命令进入同一块板和程序目录，加载环境后检查本组 ROS 域和程序目录下的 `dds.xml` 路径。不要重复启动服务。

~~~bash
echo "$ROS_DOMAIN_ID"
echo "$FASTRTPS_DEFAULT_PROFILES_FILE"
~~~

检查不通过时保留输出，请老师核对。

</details>

### 05　个人笔记本 · 同一张图，换个说法

先看[黄皮卡照片](stage4/assets/pickup.png)。如果只说「卡车」，你觉得 DINO 还能找到这辆车吗？在笔记本终端的学员仓根目录先让它找黄色皮卡。

~~~powershell
python remote-helper/dino.py --image stage4/assets/pickup.png --prompt "a yellow pickup truck."
~~~

**去哪里看图？**　用浏览器打开终端打印的 `.svg` 路径。每次结果都单独保存在笔记本的 `artifacts/stage4-dino/`。看框的位置、名称和置信度。4.1 只显示分数高于 0.35 的框，没框也可能是分数不够高。

**再试一次**　保留图片，只把提示词换成更宽泛的说法。

~~~powershell
python remote-helper/dino.py --image stage4/assets/pickup.png --prompt "a truck."
~~~

并排打开两次结果。两次都框住了这辆车吗？看看框的位置、大小和分数有没有变化。

**换成自己的图**　也可以在宠物照里找猫。选择适合小组分享、不超过 3 MB 的 PNG 或 JPEG，图片会经过小组工作站。把路径和英文提示词换成自己的，保留引号。

~~~powershell
python remote-helper/dino.py --image "C:\Pictures\my cat.jpg" --prompt "a cat."
~~~

### 06　个人笔记本 · 自检 4.1

- **Jev**　看第 02 步自编题的概率条。它选了哪一项？和你猜的一样吗？
- **Grounding DINO**　看第 05 步的结果图。它框出了你想找的东西吗？如果显示 0 个检测框，看看原图里有没有漏掉的目标。

两次请求都返回结果，你能对照自己的输入判断效果，就完成了 4.1。模型选了不同答案、框错或漏检都可以如实记录，无需提交截图。

## 4.2 小循环 · 让 Jev 决定下一步

### 01　全组 · 看清两轮共同的任务

**找到车队最前面的黄色皮卡，持续跟在车后 8 米、车顶上方 2 米。** 前后以车的行驶方向为准。两轮都从相同的初始场景开始。

![在车队中辨认领头的黄色皮卡](stage4/assets/pickup.png)

| 轮次 | 你写什么 | 运行时看什么 |
| --- | --- | --- |
| 4.2 小循环 | 给 Jev 设计一道反复使用的选择题 | 每次看到的目标、选项概率和执行意图 |
| 4.3 双循环 | 在小循环外加一层规划和审核 | 每个阶段的目标、报告和审核后的去向 |

两轮都在**个人笔记本**上编辑代码，在学员仓根目录运行 `remote-helper/agent.py`。`deploy` 通过 SSH 只上传 `policy.py` 和 `orchestrator.py` 两份作业。**个人工作台**核对任务版本，再把本次作业和工作站的公共框架一起保存为个人快照。`run` 在个人工作台上运行这份快照。

**第 01–03 步可以并行做，第 04 步每组一次一人。** 保留 4.1 的共享 Jev 和自己的 RoboPi 检测服务。大家先写代码、部署、打开面板，轮到自己再开场景。

### 02　个人笔记本 · 写一道动作选择题

4.1 里你给 Jev 两个选项，让它选走路还是开车。现在换成飞行动作。**你决定给哪些选项，Jev 每一步从中选一个。** 每次提问时，框架会带上当前目标、检测结果、跟踪状态和上一步的执行反馈。

打开 [policy.py](stage4/student/policy.py)，只填 `decide(context)` 里的两处 TODO。

1. **写选项**　在 `criteria` 里看 `brake` 的例子。照着它，在 `scan_yaw` 后面的引号里写出什么时候应该原地搜索。再想想，刚发现车、已经跟上、短暂看不见时，你还想让 Jev 有哪些选择？在对应动作后面写出适用条件。
2. **写问题**　在 `instructions` 里写一句每一步都能问 Jev 的问题。写好后，删掉 `raise NotImplementedError(...)` 这一行。下面的筛选和返回代码已经写好，无需修改。

[本轮任务](stage4/tasks/pickup-small.json)允许以下五个动作。**填了说明的动作才会出现在选择题里，留空就跳过。** 至少要有两个选项。只保留 `brake` 和 `scan_yaw` 时，Jev 只能选停住或转向。要让它跟车，记得给它跟随的选项。

| 动作 | 含义 |
| --- | --- |
| `brake` | 减速或保持位置 |
| `reacquire` | 原地等待重新确认目标 |
| `scan_yaw` | 保持位置和高度，先朝向 95°，再在 70°～120° 之间往返扫视，转速上限为每秒 20° |
| `approach_target` | 接近已确认的目标 |
| `hold_course` | 按阶段指定的相对位置跟随 |

可以把这段话交给 DSH。

> 阅读 stage4/student/policy.py 和 stage4/tasks/pickup-small.json，和我一起设计 Jev 的问题和选项。参考 brake 的例子，用尚未看到车、刚发现车、跟随中、短暂遮挡四种情况推演选择。先问我想保留哪些动作，再帮我检查选项之间有没有容易混淆的地方。只改 decide 里的选项和问题，保留下方的筛选和返回代码。先不要启动在线任务。

### 03　个人笔记本 · 部署并打开观察面板

在终端 A 执行，部署会自动检查两个入口。

~~~powershell
python remote-helper/agent.py deploy
~~~

看到「PC 源码快照已部署」后，检查 `exercises.policy` 是否为 `ready`。这表示入口能加载。选项是否足够、条件是否合适，还要在运行时检查。此时 `orchestrator` 可以是 `incomplete`。改过任一份作业，或运行前提示工作站公共代码已变化，都要重新部署。若提示任务文件与工作站不一致，保留个人作业，请老师核对课件版本。

~~~powershell
python remote-helper/agent.py dashboard
~~~

保留终端 A，浏览器打开 [个人任务面板](http://127.0.0.1:8191/)。页面跟随本次部署的最新任务，开始前显示「等待任务」。重新部署后，在终端 A 按 Ctrl+C 关闭旧面板，再执行一次 `dashboard`。

### 04　共享工作站 → 个人笔记本 · 轮到自己时运行

**共享工作站**　先和组员确认上一阶段已结束，工作站上没有其他仿真或探索场景。组内换人时，等上一位同学看到「本轮已交接」。轮到你时，在工作站桌面另开终端执行。

~~~bash
cd ~/ohuav/ohuav-workstation
uv run python stage4/run.py up
~~~

执行 `up` 后，程序会检查 Jev，自动启动或复用本组在线控制服务，再启动 AirSim、PX4 和 ROS。无需输入学员账号。看到「AirSim/PX4 已就绪，已上锁且空闲」后，终端回到命令行。接下来在笔记本运行任务时，程序会用本人的工作台账号申请控制权。同一时间只能有一位同学控制仿真。

如果提示本组仿真已启动，先和组员核对正在进行的任务。无法确认时请老师查看[工作站状态](#stage4-interrupted)。

**个人笔记本**　另开终端 B 查询状态。查询状态不会占用控制权。

~~~powershell
python remote-helper/agent.py status
~~~

确认 `fresh` 和 `ready` 均为 `true`、`control.disarmed` 为 `true`、`control.occupied` 为 `false` 且轮到自己，再执行。

**想调整检测灵敏度？**　4.1 的 DINO 会返回分数高于 0.35 的框。小循环默认只让分数至少为 0.7 的框进入后续筛选。想让更多框参与跟踪，可以在下面这条命令末尾加 `--dino-min-score 0.55`。取值范围是 0.35 到 1，调低也可能引入误检。参数只对本轮生效，下一轮不加参数就恢复默认值。无需重新部署。

~~~powershell
python remote-helper/agent.py run --loop small --timeout 180
~~~

本轮有两个上限。[小循环任务](stage4/tasks/pickup-small.json)给 Jev 分配了 60 次决策，`--timeout 180` 规定起飞悬停后模型任务最多运行 180 秒。先用完决策次数时，报告会显示 `jev_budget_exhausted`。即使提前结束，也要等本轮交接完成。

**运行时看哪里**

- **单步决策**　看概率条里有哪些动作，把鼠标停在动作那一行，核对是不是你写的条件。对照「Jev 建议」和「执行意图」。例如，Jev 建议接近目标时，如果前方受阻，执行器可能会让飞机停住。
- **目标观测**　在「检测」「原图」「深度」之间切换，看看框住的是哪辆车。画面会持续更新，留意目标被遮挡前后，Jev 的选择有没有变化。

<a id="stage4-handoff"></a>

**等本轮交接**　正常结束时，程序会自动请求降落，确认上锁、释放控制权后，工作站自动关闭本轮仿真。保留终端 B，等它显示「本轮已交接，共享 Jev 保留」再换人。保留面板、共享 Jev 和自己的 DINO。下一轮从第 04 步重新执行 `up`，同一人接着做 4.3 也一样。

面板显示「任务结束」或「任务停止」后，工作站可能还在回收场景。若终端 B 报错且没有交接提示，暂停轮换，按[异常处理](#stage4-interrupted)核对。

### 05　个人笔记本 · 自检小循环

跟车效果由你对照画面判断。挑一个你感兴趣的瞬间。画面里是领头车吗？选项的概率和你预想的一样吗？如果跟丢了，从哪一步开始出现偏差？`awaiting_review` 表示小循环申请验收。

**两轮都以观察和解释为主。** 跟丢、重做或中途停止的片段也可以展示。无需达到固定跟随时长，也无需提交截图或报告。想留档时，可在重新部署前下载本次部署的记录，每次换一个新目录。

~~~powershell
python remote-helper/agent.py logs --output artifacts/stage4-pc/small-01
~~~

## 4.3 双循环 · 让 DeepSeek 规划和审核

### 01　个人笔记本 · 给小循环加上外层

沿用 4.2 的跟车任务和 `decide`。这次由 DeepSeek 规划阶段。**每个阶段只保留你填了说明、同时又在该阶段 `allowed_skills` 里的动作。** 比如你写了 `hold_course`，但当前只允许观察和搜索，Jev 就不能选它。筛选后每个阶段仍需至少两个选项。第一次做 4.3，建议先把 [policy.py](stage4/student/policy.py) 的五项都填好。若面板提示可用动作不足，等本轮交接后补充选项，再按第 02 步重新部署。

打开 [orchestrator.py](stage4/student/orchestrator.py)，只补 `run(session)`。想一想，哪些事只做一次，哪些事每个阶段都要重复？写好后删掉 `raise NotImplementedError(...)` 这一行。

| 接口 | 用途 |
| --- | --- |
| `session.plan()` | 创建一次初始计划 |
| `session.context()` | 按需查看当前计划和阶段下标 |
| `session.execute()` | 运行当前阶段的小循环，拿到报告 |
| `session.review(report)` | 交给 DeepSeek 审核，即使报告为 `done` 也要审核 |
| `session.route(decision)` | 交回原始决定，处理通过、重做、修改或终止 |
| `session.finished` | 判断全部阶段是否已通过 |

重做时可能再次进入同一阶段。把 `execute()` 返回的报告原样交给 `review()`，再把审核决定原样交给 `route()`。由它更新当前阶段。

### 02　个人笔记本 · 部署双循环作业

在终端 B 重新部署。

~~~powershell
python remote-helper/agent.py deploy
~~~

确认 `exercises.policy` 和 `exercises.orchestrator` 都是 `ready`。这只说明两个入口能加载。回到终端 A，按 4.2 第 03 步重启面板。

### 03　共享工作站 → 个人笔记本 · 轮到自己时运行双循环

前两步可以和组员并行完成。到这一步，先确认上一轮已交接，Jev 和自己的 DINO 仍在运行。在线规划和审核可将仿真图像和文本发给配置的 DeepSeek 服务。请老师确认已配置 DeepSeek，学员无需填写密钥。

轮到自己时，在工作站按 4.2 第 04 步执行一次 `up`。回到笔记本终端 B，用 `python remote-helper/agent.py status` 核对 4.2 第 04 步的启动条件，并确认 `control.deepseek_configured` 为 `true`。然后执行下面的命令。

~~~powershell
python remote-helper/agent.py run --loop dual --budget 10 --timeout 180
~~~

规划和审核共用 10 次调用额度，模型任务限时 180 秒。结束后按[4.2 的交接步骤](#stage4-handoff)等待自动回收。保留面板做第 04 步。

### 04　个人笔记本 · 自检双循环

跟车效果仍由你对照画面判断。看看阶段计划和「单步决策」。从寻找目标到跟随目标，可选动作有变化吗？挑一次审核，结合当时的图像或报告解释下一步为什么继续、重做或停止。再想想，同样的情况交给 4.2 的小循环会怎样处理？

试着把一次审核讲完整。先在原图里指出目标，再看同一帧的检测框和深度。看不清就记作「无法确认」。把 Jev 选的动作和执行反馈放在一起，看看飞机实际做了什么。最后核对 DeepSeek 用了哪些证据，尤其留意小循环报告完成、审核仍要求重试的情况。

<a id="stage4-cleanup"></a>

### 05　处理异常和关闭服务

已正常交接或只做了 4.1 的同学，直接看「关闭服务」。还有同学要做实验时，保留共享 Jev。只关闭自己启动且不再使用的程序。

<a id="stage4-interrupted"></a>

#### 如果任务中断或需要手动回收

遇到断线、取消或未确认交接，先暂停轮换。在共享工作站执行 `uv run python stage4/run.py status`，和老师核对运行编号 `run_id`、场景状态 `phase` 和当前控制账号 `control.owner`。如果本轮已是 `stopped`，场景已回收。

**如果本轮飞机仍在空中，需要手动降落**，由老师确认是本组本轮的仿真后，在共享工作站仓根执行下面的命令。

~~~bash
uv run python stage4/run.py land
~~~

看到 `"requested": true` 只说明已发出请求。等飞机落地，再在工作站查状态。如果状态过期、仍有人控制、`control.recovery_required` 为 `true` 或无法确认归属，保留现场请老师处理。

**只开了场景还没运行任务，或老师确认需要手动回收时**，确认是本轮场景、已落地、`control.disarmed` 为 `true`，且 `control.occupied` 和 `control.recovery_required` 都为 `false`，再在共享工作站执行。

~~~bash
uv run python stage4/run.py down
~~~

看到「本轮已回收，共享 Jev 保留」后再换人。

#### 关闭服务

1. **个人笔记本**　看完面板后，在运行 `dashboard` 的终端 A 按 Ctrl+C。
2. **RoboPi**　在运行 `ros_service.py` 的终端按 Ctrl+C。看到板端提示符 `#` 后，输入下面这行，退回个人工作台。

   ~~~bash
   exit
   ~~~

3. **共享工作站**　全组都用完 Jev 且轮换已结束后，由启动 Jev 的同学在运行 `stage4/jev.py` 的终端按 Ctrl+C。

**怎么确认**　面板和 Jev 终端都回到命令行，DINO 终端回到个人工作台。

