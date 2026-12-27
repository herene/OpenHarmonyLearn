# Stage 2 · 用 SUPER 飞过树林

先把 SUPER 编译好、传到 RoboPi，再写自己的飞行闭环。2.3 飞固定路线，2.4 在 RViz 自选目标。

<a id="build"></a>
<a id="super-build"></a>

## 2.1 交叉编译 SUPER，发送组件到 RoboPi

完成 [Stage 0 配对](stage0.md#verify)后，在同一个 DSH 远程终端操作。先在工作站为 RoboPi 编译程序，再把产物传到板上。无需启动仿真。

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

看到 `FileTransfer finish` 后再解包校验。若设备离线，检查供电和网线，重新执行本步的 `pack`。若更换了板卡，先按[换板流程](stage0.md#reconnect)重新配对。

~~~bash
python3 stage2/transfer.py verify
~~~

看到「组件已就绪」即可。板端程序会在 2.3 启动。以后只改 `control.py`，从 [2.3 第 1 步](#deploy)重新同步即可。

<a id="assembly"></a>

## 2.2 写固定 A → B 的飞行闭环

**个人笔记本 · DSH 编辑器。** 先打开 [drone_sdk.py](../stage2/drone_sdk.py)，按下面的顺序读方法注释和实现。

1. 搜索 `class DroneBase`。从 `__init__` 找到 `drone.super` 和 `drone.px4`。看看怎样取得传感器话题名，以及起飞和降落请求怎样影响 `running()` 的返回值。
2. 搜索 `class Super`。看看 `drone.super` 怎样接收两路输入、设置终点、判断到达和读取轨迹采样。想一想，同一轮读取两次采样，第二次会得到什么？
3. 写 TODO 3 前，再看 `Sample`、`enu_to_ned` 和 `class PX4`。找出哪一个向量需要原点偏移，以及发布前必须填齐哪些字段。

再打开 [stage2/control.py](../stage2/control.py)，搜索 `TODO`，按顺序替换三处 `pass`。保留 SDK 导入、目标 B、函数签名和原有循环，不额外导入模块、添加循环、递归或直接修改框架属性。

### 1　TODO 1 · 订阅传感器，起飞后设定目标

在 `fly(drone)` 的循环前完成。A 是出生点，B 是相对 A 的东、北、上坐标，单位为米。

| 接口 | 怎么用 |
| --- | --- |
| `drone.get_sensor(["lidar", "odom"])` | 按顺序返回两个话题名，分别对应配准点云和里程计。用两个变量接收。 |
| `drone.super.subscribe(source)` | 每次传一个话题名。两个数据源各订阅一次，后续消息自动更新。 |
| `drone.takeoff()` | 单独写一行。框架在这里暂停，等工作站授权起飞并确认悬停稳定后继续。 |
| `drone.super.set_goal(B)` | 传入模板里的三元组 B，只设一次终点。 |

### 2　TODO 2 · 取出当前采样，决定继续飞还是降落

![SUPER 内部从建图到指令采样](assets/stage2/super-planner.svg)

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

遇到 SSH 指纹变化、板号或账号不匹配，先按[连接恢复](stage0.md#reconnect)处理，再重试本步。若换过板，先回到 2.1 第 3 步传送组件。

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

![RViz 选点工具和固定坐标系](assets/stage2/rviz-goal.png)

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
