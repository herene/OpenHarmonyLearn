# Stage 2 · 学员练习维护

先读[根约定](../AGENTS.md)和[SUPER 飞行闭环](../manual/stage2.md)。学员在 `control.py` 里完成 fly 和 Drone.execute。笔记本包含地图、规划器和规划消息的完整阅读副本。算法源由 Workstation 维护，发布时逐文件核对。开发版供内部联调，交付前按 [Student 发布约定](../manual/TODO.md#release)核对练习。

## 命令与边界

1. 在个人工作台按 [2.1](../manual/stage2.md#build) 执行 `python3 stage2/build_docker.py` 进入 VoxelSky。依次配置、编译并安装 rog_map 和 super_planner，用 file 看 fsm_node 架构。exit 回到个人工作台，再用 `python3 stage2/transfer.py pack` 打包，执行输出的 HDC 命令，最后用 `python3 stage2/transfer.py verify` 解包校验，暂不启用。
2. 在笔记本补全 `stage2/control.py` 三处 TODO，保留学员代码。改闭环无需重编。内部模拟回放工具不随课堂版发布。
3. 运行 `python stage2/sync.py` 同步并部署到已配对的 RoboPi。`--list` 只供排查运行包清单。
4. 工作站运行 `uv run python stage2/run.py up`。轮到本人后按部署输出在个人工作台执行 `hdc -t … shell`，进入 RoboPi 后在本人目录运行 `./control start`。个人工作台终端 B 执行 `python3 stage2/task.py status`，核对账号、编号、点云和地图后用 `python3 stage2/task.py set_goal B` 授权。2.4 改用 `python3 stage2/task.py set_goal rviz`，在工作站 RViz 选点和结束任务。落地上锁、任务退出后执行 `down`，板端程序退出后输入 `exit`。

## 验收与历史

文档与离线检查不启动场景或设备。区分静态格式、清单、板端加载、DDS 通信和飞行验证。HDC 与有线 DDS 分别验收。保持坐标转换、仿真时间和 AB 终止条件。降落请求发出后还要确认落地上锁。停止或恢复前核对实例身份，避免影响其他用户。

GCOPTER、直连部署和旧版 Forest AB 验收记录可用 `git show 78da008:stage2/AGENTS.md` 回查。当前工作站开发规则和运行边界见 Workstation 的 `stage2/AGENTS.md` 和 `docs/stage2.md`。
