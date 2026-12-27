# 来源与迁移边界

早期任务读取、方向提示、动作量程依据相邻 AeroVLA 当前工作区：
https://github.com/XuPeng23/AeroVLA ，上游 HEAD `2c5ae0987a484ab92f00dd9d9ed493cb3e98e492`，含本机未提交的 demo/实时控制修改。原项目 Apache-2.0；本目录保留其许可证为 LICENSE.AeroVLA。模型权重和 Town05 场景单独准备，其分发条件不由代码许可证代替。

本目录不复制模型加载、训练、旧仿真管理服务或批量评估框架。PC `board_api.py` 适配已部署板端 HTTP，旧仓库 `scripts/serve_inference.py` 保留为独立对照。Stage 3 依赖任务给定目标坐标生成动态方向提示，不宣称无坐标目标搜索；原 SimpleFlight、暂停推理结果不等于本链路 PX4 验收。

早期 `board_api.py` 的双图预处理与板端张量 HTTP 契约参考用户提供的 `../aerovla_infer/orchestrator.py`、`service.py`，其交付未附独立许可证，来源及分发条件仍需核实。没有迁入其 AirSim 速度/持续时间控制；本仓库继续使用 PX4 控制器。板端模型实现由 `houmo/src/aerovla/` 维护，PC 适配不复制模型权重。

后续用户补充 `aerovla_board_pkg.tar`，当前双图预处理改以包内 orchestrator_board.py 的 prep_mosaic 为依据；episode.json/prompt_ids.json/id2token.json 只作本地资源导入和校验，不提交 Git。包内运动学传送、暂停/逐帧推进、旧后台启动器及原机远程准备脚本均不执行，不作为 PX4 接入入口。

PNG 输入解码后显式转回原包消费的 AirSim 未压缩 BGR 通道顺序；这一转换已由当前场景只读采样确认。纯算法验证入口 verify_algorithm.py 只消费本地记录双图/位姿并请求模型，不启动仿真或执行动作。

评估规则依据同工作区 src/vlnce_src/closeloop_util.py、env_uav.py、assist.py 迁入 stage3/framework/evaluation.py：保留阈值与观测步计数，去除模型框架依赖。webui.css 直接复用 src/demo/dashboard.css，HTML 按源 UI 布局适配原生浏览器，原 Apache-2.0 许可证同上。STOP 服从服务接口契约：远距离 STOP 提前结束并降落，不复现旧评估器后续继续请求的行为。

## Stage 3 内部统一后的维护入口

| 职责 | 唯一维护位置 | 吸收来源与边界 |
| --- | --- | --- |
| 包资源导入、任务转换 | `prepare_board_package.py`、`prepare_task.py` | `aerovla_board_pkg.tar` 的 episode、方向 IDs 和词表；导入后运行无需相邻仓库 |
| BGR 拼图、双归一化 | `model_input.py` | 包内 `orchestrator_board.py:prep_mosaic`；`board_api.py` 只负责 HTTP 适配 |
| 方向提示、描述与动作契约 | `contracts.py`、`prompt_tokens.py` | 包内八方向提示，严格核对 token 解码；其他描述需要通用 tokenizer |
| 完整目标与执行阶段 | `execution.py` | 包内先更新 yaw 再计算 fwd/down 的终点；大转角先转后移是本仓库 PX4 适配，保留完整位移 |
| 平滑轨迹和前馈 | `motion.py` | 本仓库五次时间曲线，位置/速度/加速度及偏航导数同源；零端点导数，逐动作悬停观测 |
| 独立发送与授权过期 | `execution.py`、`control.py` | 借鉴本仓库 `stage4/framework/follow.py` 的独立发送与过期原则；Stage 3 过期固定位置、清零前馈，不照搬速度接口 |

PX4 的位置＋速度＋加速度前馈组合依据[官方 Offboard 文档](https://docs.px4.io/v1.17/en/flight_modes/offboard#copter)，输出为本地 NED、米/秒制；偏航与角速度为弧度制。仿真时钟推进轨迹、单调墙钟监测通信的分工沿用 Stage 2；不引入 SUPER 规划器。板端包的传送/暂停/逐帧推进不进入控制链路。当前仍是到点稳定后观测、悬停推理，没有实现飞行中连续重规划。

板端包 SHA-256：`c800e673716bca9e24f9bbdff829bca6eebb19e36feba2ecb37ccb819e8c42c5`。包内代码未提供独立许可证，后续分发前仍需核实授权；本次保留来源说明，只迁入必要接口与算法逻辑，不分发权重。

## 2026-10-19：以新拉取子模块核对实现来源

当前可核对上游为 `submodules/AeroVLA`，commit `2d7ebd60e36ce12c3c0898f7b7a4ad52c1315e31`。前述相邻工作区 commit 是历史接入来源，不是当前子模块版本；不据此将本地优化统称上游原版。该固定版本用于来源核对，不是运行依赖。

| 实现 | 执行/等待 | 近障判定与结束 |
| --- | --- | --- |
| 当前上游子模块 | AirVLNSimulatorClientTool_AeroVLA.py 的 move_path_by_actions：解除暂停、阻塞转向、速度×时长执行，末尾零速度0.5秒；大偏航分支只执行高度。eval_aerovla.py 串行模型→动作→观测 | assist.py 中五向量化深度≤1且占比>10%，设置collisions/dones；属于评估监视器，非模型避障输出 |
| 早期 aerovla_infer/orchestrator.py | 双图分别归一化；moveByVelocityAsync、0.6秒速度接口 | 没有复用上述五向评估器；当前已不采用该预处理/执行方式 |
| aerovla_board_pkg.tar | BGR拼图双归一化；完整相对动作终点；simSetKinematics、simContinueForFrames、simPause，属运动学演示 | 没有上述五向近障检查，模型停止/距离/步数为另一套结束逻辑 |
| 当前 Stage 3/PX4 | 包预处理和完整终点＋本仓库平滑轨迹/前馈；到点稳定→观测→真实悬停推理；不暂停仿真 | 移植上游评估近障判据，control.py 将其终止映射为PX4 LAND。LAND是本仓库恢复动作，上游评估done不等于该飞控处置 |

证据入口：子模块 src/vlnce_src/assist.py:check_collision_by_depth、eval_aerovla.py 对Assist的评估用途注释、closeloop_util.py:update_from_env_output、airsim_plugin/AirVLNSimulatorClientTool_AeroVLA.py:move_path_by_actions/getImageResponses。当前子模块只在初始化setPoses/setObjects调用暂停，动作入口解除暂停；不能笼统声称它每次推理都冻结仿真。当前Stage3/evaluation.py是评估规则，execution.py/control.py是执行与终止处置，两层应分别讨论；近障并不向模型提供绕行建议。

用户明确约束：PX4链路不接受暂停仿真。当前Stage3无simPause/simContinueForFrames调用，模型等待期间由Offboard持续悬停；板端包仅借鉴预处理、token和动作终点，其暂停/传送执行器不运行。近障数据来自AirSim五向DepthPerspective，PC sensors计算占比、evaluation作终止判定；另一路真实接触由AirSim/UE物理碰撞事件经simGetCollisionInfo提供，runtime采集，当前控制也会因新接触事件请求降落。不能将legacy_collision字段（还涵盖卡住/距离不下降）解读为物理接触证据。

## 服务与任务生命周期统一

PC图像输入适配是算法层，使用model_input.py的OpenCV预处理，不采集AirSim、不经HDC管理板子，不执行飞行动作；HTTP张量端点可以位于板端或其他主机。原board-api CLI保留兼容别名，新调试名为inference-adapter；日常up自动启动适配与WebUI，down/stop回收本run进程，外部图像API不创建本地适配。模型离线不阻塞PC本地/静止启动，task起飞前才检查模型完整健康。

AeroVLA的run.sh/run.py提供与Qwen一致的serve/background/status/stop接口，serve_aerovla.sh仅处理model-services端口并委托。AeroVLA 进程身份/启停维护在 `houmo/src/aerovla/service_control.py`；PC 服务由 Docker 2 的 `run_nodes.sh` 管理，借鉴Qwen的starttime/独立进程组范式并增加boot_id/脚本核验。未重写或改变Qwen/DINO现有推理协议、部署路径与进程。

任务ID来自已准备的episode/task_index，在up初始化场景；task可核对相同ID，不能静默更换出生点。max-steps可由task覆盖本run预算，保留up时快照与实际start请求。来源/许可证和模型预处理算法不因生命周期统一而改变。

## 当前部署边界：与课程双Docker对齐

本节替代此前“Host PC适配/WebUI进程”的部署描述，历史来源不变。Host只运行AirSim与短时管理CLI；Docker1生命周期先拉起Host场景，再启动PX4；Docker2 uav-computer内运行全部算法服务、RPC、图像/token、模型HTTP、任务监视、控制与WebUI。RoboPi只运行模型HTTP。

mission.py负责Docker2中的场景初始化、任务RPC/碰撞/真值采样与模型健康检查；run_nodes.sh监督全部长期节点。check-env的token检查、api-probe、verify-algorithm和review也委托同一计算镜像，Host不加载图像处理栈。运行资源只读挂载到/model-inputs，run目录读写挂载到/run/airsim；WebUI只读取当前run，避免依赖Host绝对路径。共享Stage2生命周期只新增显式RPC归属开关和附加只读挂载接口，其默认路径保持原行为。
