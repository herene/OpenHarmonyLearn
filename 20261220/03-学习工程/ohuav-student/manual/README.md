# OHUAV 课堂手册

第一次上课，按 [Stage 0](stage0.md) 的顺序操作。

1. [准备笔记本](stage0.md#clone) · 克隆仓库、填写编号，让 DSH 检查工具和 SSH。
2. [准备 RoboPi](stage0.md#tcp) · 先通过 USB 记录板号，再换网线。
3. [进入个人工作台](stage0.md#workbench) · 保存远程连接，回到笔记本完成配对。

完成 Stage 0 后，进入 [Stage 1 · 飞手竞速](stage1.md)。按 [1.1](stage1.md) 启动环境，再按 [1.2](stage1.md#exercises) 编程竞速。之后依次完成 [Stage 2](stage2.md)、[Stage 3](stage3.md) 和 [Stage 4 · Jev Agent](stage4.md)。

<a id="terminal"></a>

## 命令在哪个窗口运行？

| 手册标记 | 怎么认出这个窗口 | 在这里做什么 |
| --- | --- | --- |
| 个人笔记本 | DSH 本地终端，当前目录能看到 `stage0/` 和 `remote-helper/` | 编辑作业，用 `python` 运行课程脚本。 |
| 个人工作台 | 从 [DSH 远程工作台](stage0.md#workbench) 登录，账号是自己的 `studentNN`，默认目录是 `~/work` | 用 `python3` 运行已准备好的程序，查看个人日志。 |
| RoboPi | 在个人工作台执行部署输出的 `hdc -t … shell` 后进入 | 按本轮提示运行板端程序，退出板端后才回到个人工作台。 |
| 共享工作站 | 小组共用的桌面，能看到仿真画面 | 本轮操作者启动和管理仿真，组员一起观察。 |

终端 A、B、C 只在当前章节内编号。先看步骤标题里的位置，再看字母。要从笔记本核对远端身份和目录，可在[配对完成](stage0.md#verify)后执行 `python remote-helper/ssh.py "whoami && pwd"`。这条命令执行完会回到笔记本。

## 三个可以单独做的实验

完成 Stage 0 后，按老师安排选择一项。三项都可以在启动仿真前完成。

| 实验 | 做到哪一步 | 自检 |
| --- | --- | --- |
| [SUPER 交叉编译](stage2.md#super-build) | 2.1 第 1–3 步 | 能指出编译发生在哪里、哪个文件将用于部署，以及它在哪台设备上运行。 |
| [pytcim 交叉编译与 AeroVLA 推理](stage3.md#pytcim-build) | 3.1–3.2 | 核对编译产物与板端加载的扩展摘要一致。固定两张图片，改变提示词，比较两次动作。 |
| [DINO 检测](stage4.md#dino-infer) | 4.1 第 03–05 步 | 固定一张图，改变提示词，比较框和分数。单做检测可以跳过 Jev。 |

<a id="files"></a>

## 作业怎么送过去，结果怎么带回来？

在笔记本保存后按对应章节提交。Stage 1 [同步两份程序](stage1.md#exercises)，Stage 2 [同步闭环脚本](stage2.md#deploy)，Stage 3 [同步飞行策略](stage3.md)，Stage 4 [部署策略和编排](stage4.md)。提交后还要按该阶段的步骤启动，才能看到运行效果。

**单独传文件时**，笔记本命令 `python remote-helper/upload.py notes.txt notes.txt` 会把当前目录已有的 `notes.txt` 复制到个人工作台的 `~/work/notes.txt`。目标同名时会覆盖，先确认文件名。这个工具只传文件，提交作业仍用各阶段的入口。不要上传密钥、个人配置或整个仓库。

**带回实验结果时**，先记下程序打印的路径。假设文件在 `~/work/artifacts/result.json`，或整轮记录在 `~/work/artifacts/run-001/`，在**个人笔记本**按需选一条，把示例路径换成自己的。

~~~powershell
python remote-helper/download.py artifacts/result.json ./result.json
python remote-helper/download.py -r artifacts/run-001 ./run-001
~~~

第一个路径从工作台的 `~/work` 算起，第二个路径是笔记本上的保存位置。`-r` 会下载整个目录。保留每轮的运行编号，目标已存在就换个名字。

<a id="handover"></a>

## 换人前核对什么？

- **飞行状态**　按当前阶段的收尾步骤确认落地、上锁和控制权交接。关闭终端或按 Ctrl+C 后，飞机仍可能在空中。
- **本轮结果**　记下账号、运行编号、最后完成的步骤和结果路径。遇到问题，保留第一条报错和当时的画面，方便老师定位。
- **共享程序**　告诉下一位哪些窗口要保留、哪些程序已经退出。只结束本人负责的任务，组员仍在使用的模型服务保持运行。
