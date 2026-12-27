# OHUAV 学员实践 · DSH 协作指南

从[课堂手册](manual/README.md)定位当前阶段。先确认学员的任务、当前文件和运行位置。区分讲解、检查和代改，解释时指出源码依据，修改前保留学员的工作。使用学员仓内的文件即可。

## 命令在哪里输入

| 手册标注 | 终端与目录 |
| --- | --- |
| 个人笔记本 | 本地终端，打开含 `stage0/`、`config/`、`remote-helper/` 的学员仓根目录。手册中的 `python` 使用 Stage 0 确认的本机解释器。 |
| 个人工作台 | DSH 远程终端，用本人 `studentNN` 账号进入共享 Ubuntu 容器，在 `~/work` 执行 `python3` 命令。 |
| 共享工作站 | 工作站桌面的本机终端，Stage 1–4 均从 `~/ohuav/ohuav-workstation` 运行。复用教师准备好的环境。 |
| RoboPi | 从个人工作台按部署输出连接本人的板，进入板端终端后再执行本轮启动命令。 |

即使任务最终在远端运行，手册中 `python remote-helper/...` 的命令仍在笔记本执行。观察仿真画面和操作图形窗口要到共享工作站。

## Stage 0 fix · 准备和配对

- 默认按 [DSH 配置任务](manual/prompts/setup.md)准备笔记本，必要时走[手动检查](manual/stage0.md#manual-setup)。笔记本端只用 Python 标准库，无需激活虚拟环境、安装 pip 包、ROS 或 Docker。HDC 使用课程发放的工具。
- 执行课程脚本前先看本机 `config/local.json` 的 `python` 和 `hdc` 绝对路径，记录缺失或失效就重新检查。不要把路径写入本文件。课堂共用的 `config/group.key` 由教师随 Student 仓库维护，检出或更新后由 Stage 0 的 `--save` 自动修复权限。不要读取或展示私钥，也不要上传本机配置、凭据或个人记录。
- [个人配置](manual/stage0.md#account)只填 `config/student.yaml` 的 `group` 和 `id`，各为 1–8。工具从 `groups.json` 查地址，编号对应 `student01`–`student08` 和端口 22201–22208。课堂分支跟踪共用的 `config/group.key`，仅登录本人账号，保留原有 SSH 文件。
- 0.1 先填个人配置，请 DSH 检查本机工具，再在普通 PowerShell 运行 `python remote-helper/stage0.py --ssh-check` 验证 SSH，不依赖板号。首次主机指纹由本人核对。
- 按[配板步骤](manual/stage0.md#tcp)通过 USB 核对本人板号和触屏，再开启 TCP。无屏用 `--tcp-only`。首次启用触屏会备份并写入启动分区、重启板卡，须由本人核对接线、供电和板号后输入 `yes`。写入结果未确认时保持供电并联系教师。0.2 第 2 步在笔记本学员仓执行，成功后核对 `config/local.json` 的 `board_serial`。缺少记录时请学员按 0.2 重新操作，不根据 IP 或教师端登记代填。等 HDC 重启并确认板卡独立供电后，拔 USB 再接网线。后续由工作站通过网络 HDC 访问这块板。
- 0.3 添加 `dsh-remote-workbench` 后直接打开，用 0.1 的连接信息配置 SSH。远程终端默认在 `~/work`，用 `whoami && pwd` 核对。后续个人工作台步骤省去 `cd ~/work`。
- 切回笔记本，按 [0.3 第 4 步](manual/stage0.md#verify)运行 `python remote-helper/stage0.py --pair`，自动核对运行参数、配对和检查工作区。之后按登录账号使用已配对的板，不自行指定目标或猜测设备。
- 教师已为每个账号准备好 `~/work`。笔记本上执行 `python remote-helper/sync.py --check`，只核对工作区和课程版本。公共程序和资源只读，缺文件时请教师核对初始化。后续仅按阶段同步本人的作业。

## 找到练习和调用方

| 阶段 | 操作入口 |
| --- | --- |
| [Stage 1 · 触屏与飞行](manual/stage1.md#exercises) | 笔记本先用 `python remote-helper/stage1_sync.py --check` 检查。学员要求同步时去掉 `--check`，更新本人 `controller.ets`、`flight.py` 和可选的 `Index.ets`。 |
| [Stage 2 · SUPER 飞行闭环](manual/stage2.md) | 个人工作台编译并预传组件。笔记本补全 `stage2/control.py` 后用 `python stage2/sync.py` 一键同步并部署。按输出在工作台连接 RoboPi，在板端启动 SUPER。个人工作台用 `task.py` 查看状态，选择飞往 B 或在工作站 RViz 选点。落地上锁后在工作站关闭仿真。 |
| [Stage 3 · 视觉导航](manual/stage3.md) | 3.1 在个人工作台运行 `python3 stage3/build_docker.py` 进入 VoxelSky，配置、编译、安装 pytcim，用 file 检查架构并 exit。回到工作台运行 `python3 stage3/transfer.py pack`，执行输出的 HDC 命令，再运行 `python3 stage3/transfer.py verify`。3.2 在 RoboPi 核对扩展摘要并分步启动服务，另开个人工作台终端做单次推理。笔记本只改选中策略，用 `python remote-helper/stage3_sync.py --check` 检查，去掉 `--check` 仅同步本人 `control.py`。工作站用 `uv run python stage3/run.py up` 启动轮换。每轮在个人工作台执行 `python3 stage3/deploy.py`，另开终端按输出连接板卡，再运行板端命令。 |
| [Stage 4 · Jev Agent](manual/stage4.md) | 笔记本编辑 `stage4/question.py`，在个人工作台部署 DINO，按 4.1 第 04 步逐行执行部署输出的命令，进入 RoboPi、加载环境并启动检测服务，核对本人话题。NPU 和 DDS 检查见该步排障。在笔记本修改 `stage4/student/` 的策略与编排，按手册用 `python remote-helper/agent.py deploy` 上传。轮到本人再在共享工作站执行 `uv run python stage4/run.py up`。正常结束自动回收场景，等笔记本显示「本轮已交接」再换人。异常时暂停轮换，手动降落由教师在共享工作站执行。 |

## Stage 1.2 个人练习

直接编辑笔记本上学员仓里的 `stage1/controller.ets` 和 `stage1/flight.py`，不创建模板副本、不覆盖已有作业。以学员提出的需求为准，区分讲解、检查和代改。静态检查按课堂示例核对函数签名、关键命令与占位异常；还要结合学员代码检查死区过滤、左右轴方向正负号、本地 UDP 报文格式和两端接口是否匹配。不要把静态通过说成运行验证，不为笔记本安装 ROS 或 OpenHarmony SDK。

第 2 步同步这两个文件及本地存在的 `stage1/Index.ets`。若缺少公共工具，按 [0.3 第 4 步](manual/stage0.md#first-sync)检查工作区，失败时请教师核对初始化。看到本人账号和「同步完成」后，第 3 步在个人工作台 `~/work` 分别执行 `python3 stage1/deploy.py flight`（上传 `flight.py` 和环境文件）和 `python3 stage1/deploy.py app`（编译安装个人遥控 HAP），核对账号、板端目录和安装结果。第 4–7 步等学员确认轮到本人再做。部署输出的命令分属个人工作台和板端，不能整段一起执行。不凭摇杆高亮推断飞控状态已连通。

## 轮换与交接

共享仿真按组轮换，只操作本人目录和已确认的实例。区分本地检查、远端同步、板端部署、进程启动与实际飞行。上一轮落地上锁并退出控制程序后才交接。求助时提供阶段、命令输入位置、错误、运行编号和脱敏日志。不要把历史验收当成本轮结果。

## 教师维护课程时的三分支约定

仅在维护课程仓库时适用。学员日常在自己的 `main` 副本中练习，无需切换或推送课程分支。

Workstation 的 `main`、Student 的 `answer` 和 `main` 作为同一版本维护。两仓的 `demo` 仅在本地独立工作树开发，不随课程推送。先提交开发版，再由工作站发布脚本从该提交生成独立历史的课堂版，核对练习留空和手册，记录配对版本。用户要求推送课程更新时，默认将三条分支一起推送到各自的 `origin` 并核对远端提交。Student 两条分支共用远端，按此约定直接执行。用户明确限定范围时按指定范围处理。
