# Stage 1 · 学员练习维护

先读[根约定](../AGENTS.md)和[飞手竞速](../manual/stage1.md)。这里维护 `controller.ets`、`Index.ets`、`flight.py` 和本地检查 `check_exercises.py`。仿真、赛务、遥控 App 工程、公共终端和部署工具由同级 Workstation 维护。开发版供内部联调，交付前按 [Student 发布约定](../manual/TODO.md#release)核对练习。

## 练习与验收

- [1.2](../manual/stage1.md#exercises)聚焦操纵量传递。保留摇杆示例、练习提示、本地 UDP 报文和 PX4 消息契约。起降、ACK、占用检查、状态机和看门狗沿用现有行为。
- 笔记本在学员仓根目录执行 `python remote-helper/stage1_sync.py --check`，检查语法和控制器与飞控桥函数的关键缺项。开发版应该通过，课堂分支尚未填写时应提示缺项。静态结果无法验证摇杆方向、松手回中、ROS 通信或实际控制。
- 同步时去掉 `--check`，只更新本人 `~/work/stage1/` 下的两份作业及可选界面。个人工作台从 `~/work` 依次运行 `python3 stage1/deploy.py flight` 和 `python3 stage1/deploy.py app`。轮到本人后按输出启动板端程序并打开触屏遥控 App。
- 工作站桌面从 `~/ohuav/ohuav-workstation` 执行 `uv run python stage1/run.py up` 和 `uv run python stage1/race_panel.py`，两个终端分开。轮换前确认落地上锁、上一人已断开遥控并退出板端进程。全组结束按手册核对状态再关闭。
- 整理文档、拆分目录或离线验证时不启动仿真、操作设备或复位现场。手动竞速、实际消息通信和故障恢复分别验收，保留本轮版本、运行编号和脱敏记录。

## 历史

旧的 Gazebo、个人 Docker、数字工作区、笔记本直连部署和排行榜变更记录可用 `git show 78da008:stage1/AGENTS.md` 回查。当前工作站准备和运行边界见 Workstation 的 `stage1/AGENTS.md` 和 `docs/stage1.md`。
