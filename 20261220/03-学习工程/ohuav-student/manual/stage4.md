# Stage 4 · Jev Agent

先让模型做一道选择题，再给它配一个看图找东西的工具。到了 4.2，你会把这两种能力接起来，让无人机在仿真中跟随黄色皮卡。

| 模型 | 在哪里运行 | 在 Agent 里做什么 |
| --- | --- | --- |
| Jev | 共享工作站的 RTX 4090 | 读取当前情况，给候选动作分配概率，选出下一步。 |
| Grounding DINO | 每个人的 RoboPi | 根据图片和文字提示找目标，返回位置、名称和置信度。 |
| DeepSeek | 远程 API | 把任务拆成阶段，审核执行结果，决定继续还是重试。4.3 再用。 |

## 4.1 部署模型，体验决策和检测

**全组共享一个 Jev，每人启动自己的 Grounding DINO。** 这一节无需启动 AirSim 和 PX4。如果刚做完 Stage 3，先按 [Stage 3.5 第 07 步](stage3.md#stage3-cleanup)退出 AeroVLA 并释放模型资源。

### 01　共享工作站 · 启动 Jev（全组一次）

**教师课前核对**　确认工作站仓根的 `.venv/bin/python` 可执行，Jev 使用该环境。检查模型文件和空闲显存。

**一位组员操作**　在共享工作站桌面打开本机终端，执行下面两行。第一行进入管理员仓库，第二行用 PC 已有的环境启动服务。若提示找不到解释器或模型，保留报错并请教师核对配置，不要重新安装依赖。

~~~bash
cd ~/ohuav/ohuav-workstation
uv run python stage4/jev.py
~~~

**怎么确认**　看到「Jev 已就绪」和 `jev-decision`，告诉组员可以开始。保留启动服务的窗口，后面的小循环还会用到它。

### 02　个人笔记本 · 写一道选择题，看看 Jev 怎么选

打开 [stage4/question.py](../stage4/question.py)，试试这道常让大模型犯难的题。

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

**怎么看结果**　[ask_jev](../stage4/jev.py) 通过个人工作台向共享 Jev 发一次请求。笔记本终端会列出各选项的概率和横条，`▶` 标出 Jev 的选择。看第一名和第二名相差多少，结果和你猜的一样吗？

**再试一次**　假如 Jev 让你走过去，车怎么办？这次只把「我想去洗车」换成「我想去问问洗车多少钱」。距离和选项都不动，重新运行。「走过去」的概率升了还是降了？两次去店里的目的有什么不同？

<a id="dino-infer"></a>

### 03　个人工作台 · 部署 Grounding DINO

和 [3.2](stage3.md#aerovla-infer) 一样，先在板上启动模型服务，再发图片和提示词。这次用课程准备好的 `pytcim`，无需重新编译。只做图片检测时，完成 [Stage 0 配对](stage0.md#verify)后可以直接做第 03–05 步，无需启动 Jev 或仿真。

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

<details>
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

先看[黄皮卡照片](../stage4/assets/pickup.png)。如果只说「卡车」，你觉得 DINO 还能找到这辆车吗？在笔记本终端的学员仓根目录先让它找黄色皮卡。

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

![在车队中辨认领头的黄色皮卡](../stage4/assets/pickup.png)

| 轮次 | 你写什么 | 运行时看什么 |
| --- | --- | --- |
| 4.2 小循环 | 给 Jev 设计一道反复使用的选择题 | 每次看到的目标、选项概率和执行意图 |
| 4.3 双循环 | 在小循环外加一层规划和审核 | 每个阶段的目标、报告和审核后的去向 |

两轮都在**个人笔记本**上编辑代码，在学员仓根目录运行 `remote-helper/agent.py`。`deploy` 通过 SSH 只上传 `policy.py` 和 `orchestrator.py` 两份作业。**个人工作台**核对任务版本，再把本次作业和工作站的公共框架一起保存为个人快照。`run` 在个人工作台上运行这份快照。

**第 01–03 步可以并行做，第 04 步每组一次一人。** 保留 4.1 的共享 Jev 和自己的 RoboPi 检测服务。大家先写代码、部署、打开面板，轮到自己再开场景。

### 02　个人笔记本 · 写一道动作选择题

4.1 里你给 Jev 两个选项，让它选走路还是开车。现在换成飞行动作。**你决定给哪些选项，Jev 每一步从中选一个。** 每次提问时，框架会带上当前目标、检测结果、跟踪状态和上一步的执行反馈。

打开 [policy.py](../stage4/student/policy.py)，只填 `decide(context)` 里的两处 TODO。

1. **写选项**　在 `criteria` 里看 `brake` 的例子。照着它，在 `scan_yaw` 后面的引号里写出什么时候应该原地搜索。再想想，刚发现车、已经跟上、短暂看不见时，你还想让 Jev 有哪些选择？在对应动作后面写出适用条件。
2. **写问题**　在 `instructions` 里写一句每一步都能问 Jev 的问题。写好后，删掉 `raise NotImplementedError(...)` 这一行。下面的筛选和返回代码已经写好，无需修改。

[本轮任务](../stage4/tasks/pickup-small.json)允许以下五个动作。**填了说明的动作才会出现在选择题里，留空就跳过。** 至少要有两个选项。只保留 `brake` 和 `scan_yaw` 时，Jev 只能选停住或转向。要让它跟车，记得给它跟随的选项。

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

本轮有两个上限。[小循环任务](../stage4/tasks/pickup-small.json)给 Jev 分配了 60 次决策，`--timeout 180` 规定起飞悬停后模型任务最多运行 180 秒。先用完决策次数时，报告会显示 `jev_budget_exhausted`。即使提前结束，也要等本轮交接完成。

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

沿用 4.2 的跟车任务和 `decide`。这次由 DeepSeek 规划阶段。**每个阶段只保留你填了说明、同时又在该阶段 `allowed_skills` 里的动作。** 比如你写了 `hold_course`，但当前只允许观察和搜索，Jev 就不能选它。筛选后每个阶段仍需至少两个选项。第一次做 4.3，建议先把 [policy.py](../stage4/student/policy.py) 的五项都填好。若面板提示可用动作不足，等本轮交接后补充选项，再按第 02 步重新部署。

打开 [orchestrator.py](../stage4/student/orchestrator.py)，只补 `run(session)`。想一想，哪些事只做一次，哪些事每个阶段都要重复？写好后删掉 `raise NotImplementedError(...)` 这一行。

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

[返回手册](README.md)
