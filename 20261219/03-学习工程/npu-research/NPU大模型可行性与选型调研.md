# SysLong RoboPi（RK3588 / 8 GB）用 NPU 跑更大模型：可行性调研与选型

调研日期：2026-12-23（Asia/Shanghai）  
调研对象：当前 USB 连接的 `SysLong RoboPi`，OpenHarmony 6.1.0.35，8 GB RAM，板端 `/data/local/tmp/llama_model` 中的 Qwen3-0.6B-Q8_0（CPU/llama.cpp）基线。  
范围：只做只读硬件/软件探测、运行厂商自带 RKNN demo、公开资料/第三方实测调研与方案评估；**没有刷机、升级驱动、安装模型、改 App 或改已交付 HAP**。

> **重要更正/补充（2026-12-23 14:45 后）：** 本报告初版只覆盖了 RK3588 的**内置 NPU / RKLLM 路线**。后续核查 `Ashley-Bai/EdgeInference` 并重新探测板卡后确认：RoboPi 还装有**外置后摩 XH2A（M50 系）加速卡**（PCIe `1f6b:0c00`，驱动 `xh2a_drv v1.5.0`，板载 TCIM runtime v2.5.0 的 `get_devices` 可枚举 XH2 后端=1）。EdgeInference 的 NPU 选做/思考题指的正是这个 **Houmo XH2**，不是 RKNN；其官方示例支持 Qwen3.5-0.8B/2B/4B/9B 等 `.hmm` 模型，**可能比内置 RKNN 路线更适合课程开放课题**。详见同目录：**[EdgeInference-NPU线索核查.md](EdgeInference-NPU线索核查.md)**、`evidence/xh2-board-probe.txt`。下文关于“当前 OH 不可行 / 优先 2B–4B VLM / 用 RKLLM”等结论，仅适用于 **RK3588 内置 RKNPU** 这一条路线；外置 XH2 的硬件/软件现状与选型以补充报告为准。

---

## 0. 先给结论

| 问题 | 结论 | 置信度/边界 |
| --- | --- | --- |
| 板子有 NPU 吗？ | **有，而且确认可用**：RK3588，三核 NPU，官方规格最高 6 TOPS（INT4/INT8/INT16/FP16/BF16/TF32）；当前 OpenHarmony 系统带 `librknnrt 2.4.1b0` 和 RKNPU driver v0.9.5。 | **实测**：厂商自带 `rknn_yolov5_demo` 成功，50 次平均约 **29.5 ms**，运行时 NPU Core0 负载 **46%**；证据见 `evidence/`。 |
| 现在这个 OH 系统能直接跑 NPU 大语言模型吗？ | **不能开箱即用，当前不可直接落地**。系统没有 `librkllmrt.so` / `llm_demo` / `.rkllm` / 多模态 demo；当前 RKNPU 驱动 **v0.9.5** 低于 RKLLM 部署通常要求的 **v0.9.8**（部分模型最低 ≥0.9.6）；并且本机 OHOS 用户态是 **musl**，RKLLM 官方 Linux 预编译运行库主要面向 glibc/Ubuntu，未找到官方 OHOS/musl 可直接用的 `librkllmrt.so`。 | **实测 + 公开文档**。RKLLM 官网/主流部署文档；缺运行时是板端 `find` 实测。 |
| 那 NPU 路线到底可不可行？ | **硬件和算力上可行；当前 OH 镜像上需要先拿到匹配的 RKLLM 运行时 + 驱动升级/厂商镜像才可行**。如果允许同一块板刷/启动 **Linux**（官方规格写明支持 OpenHarmony 与 Linux），则是成熟可走的路，但会离开当前 OH 工程环境。 | 中高：需要确认 vendor/老师是否给更新镜像或允许 Linux；本次无法验证升级后的镜像。 |
| 8 GB 板上“大一点”的模型现实上限？ | **视觉模型实用上限约 2B–4B 级**：优先 **Qwen3.5-2B**（第三方 VLM 移植，RAM 约 2.9 GB、约 11 tok/s）或 **Qwen3-VL-2B**（约 5.5–6.5 GB、约 15 tok/s）；**Qwen3.5-4B** 约 5.4 GB/约 5.2 tok/s，能放但慢且紧；**7B/8B/9B 及 MiniCPM-V 2.6 不建议在这块 8 GB 板上做交互式 GUI Agent**（内存约 8–10 GB，容易 OOM/极慢）。 | 第三方基准 + 架构估算；不是本板实测。需先用具体 .rkllm 在本板验收。 |
| 能直接替换 ClawMate 当前视觉模型吗？ | **不是改个地址就行**。ClawMate 的 Agent 每一步要发截图 + 要 JSON 决策，需要 OpenAI 兼容的本地服务把 `image_url` 转成 RKLLM 多模态输入；目前没有板端开箱即用的“OpenAI 兼容 + 图 + RKLLM”服务，需要适配层/服务封装。且 2B 本地 VLM 每步可能约 10–20 秒，完整任务可能分钟级，未必比现在远程模型快。 | 架构分析/估算；须 PoC 实测。 |

**推荐结论：**

1. **若开放课题必须留在当前 OpenHarmony 镜像上、且无法升级固件/驱动：NPU 大模型本轮不可行**；可以展示 NPU 能力，但只能用已有 RKNN CV 模型（如 YOLOv5s），不能用 LLM/VLM 作为项目主模型。别把 `librknnrt` 当作 `librkllmrt`，也别强装 Linux 运行库到 musl 上碰运气。
2. **若老师允许更新 RoboPi 官方系统/vendor 镜像，或允许用 Linux 启动同一块板：可行**。优先验证 **Qwen3.5-2B（VLM，内存最友好）**；更保守的运行时兼容路线是 **Qwen3-VL-2B（RKLLM 1.2.3 生态，448 编码器，内存约 5.5 GB，偏紧）**；要更高质量再试 **Qwen3.5-4B**。不建议直接上 7B+。
3. **建议先拿“更新镜像 + RKLLM 运行库”作为 Go/No-Go 条件**，未取得前不投入改 App/改 HAP；拿到后用一天做本板文本/单图 PoC，再决定是否接入 ClawMate 的“本地 NPU 模式”。

---

## 1. 本板实测现状（2026-12-23）

### 1.1 硬件与 OS

| 项目 | 实测/规格 |
| --- | --- |
| 设备 | SysLong RoboPi（`SysLong RoboPi`，`rockchip,Syslong-RoboPi-VS1.0.0`） |
| SoC | RK3588，8 核：4× Cortex-A76（`0xd0b`）+ 4× Cortex-A55（`0xd05`） |
| NPU | 3 核，Rockchip 官方规格最高 **6 TOPS**，支持 INT4/INT8/INT16/FP16/BF16/TF32；当前 freq `1,000,000,000` Hz |
| 内存 | 8 GB LPDDR4；`MemTotal=8,023,468 kB`（约 7.65 GiB），空闲采集 `MemAvailable=6,648,448 kB`（约 6.34 GiB） |
| 存储 | `/data` 对应可用约 **87 GB**；根分区剩余约 564 MB，`/vendor` 240 MB/剩余 110 MB（分区很小，不适合把大模型塞 `/vendor`） |
| 系统 | OpenHarmony-6.1.0.35 / API 23，Linux 6.6.101 PREEMPT_RT，aarch64 Toybox |
| libc | `/lib/ld-musl-aarch64.so.1`，musl；**不是 glibc Linux** |
| NPU 内核驱动 | `/sys/kernel/debug/rknpu/version` = **RKNPU driver: v0.9.5**；`fdab0000.npu` 绑定 `RKNPU` |
| NPU 用户态 | `/vendor/lib64/librknnrt_v2.4.1b0_ohos_arm64.so`（SDK 2.4.1b0）；`libhalrknpu.z.so`、`libshimrknpu.z.so` |
| NPU 样例 | `/vendor/bin/rknn_yolov5_demo` + `/vendor/etc/models/yolov5s-640-640.rknn` |
| 系统 Python（供参考） | `/sys_prod/robot/out/bin/python3`（RoboFrame 环境，不是普通系统 Python） |

板卡官方规格与系统支持：RoboPi 为 RK3588、8GB LPDDR4 + 64GB eMMC，支持 OpenHarmony 和 Linux（[OpenHarmony-Robot/device_board_syslong robopi](https://gitcode.com/openharmony-robot/device_board_syslong/tree/RoboOH-v2.0-Release/robopi)、[RoboFrame 平台说明](https://gitcode.com/oee_summit_2026/IB_Robot_oee_summit_2026/blob/3e1b06ea75888b94efb1c1aada8a6c33757d3685/README.OpenHarmony.md)）。RK3588 三核 6 TOPS/多精度：Rockchip 官方规格页（文中链接见 §8）。

### 1.2 当前“CPU 小模型”到底是什么

- 板上确有 CPU llama.cpp 基线：`/data/local/tmp/llama_model/`：
  - `Qwen3-0.6B-Q8_0.gguf`：约 610 MB
  - `llama-completion`：约 15 MB
  - `bench.sh`：`-t 2 -ngl 0`（`-ngl 0` 即不用 GPU/NPU offload，CPU）、`-c 512 -n 96`；`smoke.sh` 为简单问答冒烟。
- **注意区分**：ClawMate 主 App 目前资料问答/设备任务默认不是板端这个 CPU 小模型，而是远程 OpenAI 兼容服务（教师 `Qwen35-35B` 端点）；此前 DeepSeek 实验也是远程 HTTPS，**都没有走板端 NPU**。本地 CPU Qwen3-0.6B 是另一个板端部署基线（可能来自其他会话/课程实验），本次未修改它。
- 如果目标是“让 NPU 真正参与推理”，当前最直接的 NPU 可用证据是 RKNN 的 YOLOv5s；LLM/VLM 需要补齐 §2 的软件栈，不能仅靠改 App 配置。

### 1.3 NPU 真的在工作（实测证据）

执行厂商自带 demo（模型/图片只读）：

```sh
/vendor/bin/rknn_yolov5_demo /vendor/etc/models/yolov5s-640-640.rknn /vendor/etc/models/bus.jpg
```

结果摘要：

- `sdk version: 2.4.1b0 ... driver version: 0.9.5`
- `rknn_run` 成功；单次约 21.3 ms；50 次循环平均约 **29.5 ms/次**
- 检测到 person×4、bus×1（样例数据正常）
- 并行读取 `/sys/kernel/debug/rknpu/load` 多次：**`Core0: 46%, Core1: 0%, Core2: 0%`**（初始为空闲 0%，demo 运行后上升）
- 原始输出：`evidence/rknn-yolov5-smoke-with-npu-load.txt`

结论：**NPU 驱动/RKNN 用户态/硬件是可工作的**，不是“板上有 NPU 但完全没用”。问题是 **RKLLM 大模型运行时层缺失/版本不匹配**，不是 NPU 坏了。

---

## 2. 为什么当前 OH 镜像还不能直接跑 RKLLM

### 2.1 缺 RKLLM 运行时和模型

板端在 `/vendor`、`/system`、`/data/local/tmp` 查找 `*rkllm*`、`llm_demo`、`*qwen3-vl*` 无结果；库列表只有 `librknnrt`/RKNN 相关，没有 `librkllmrt.so`，也没有 `.rkllm` 模型或 RKLLM 多模态 demo 依赖。  
`librknnrt.so` 只负责 RKNN 格式模型（当前用于 CV），**不能直接加载 RKLLM 权重**；RKLLM 的软件栈是 `RKLLM-Toolkit`（PC 转换/量化）→ `.rkllm` → `librkllmrt.so`（板端 C API）→ RKNPU 驱动。参见 [Rockchip rknn-llm](https://github.com/airockchip/rknn-llm)。

### 2.2 驱动版本低于常见 RKLLM 要求

- 本板：`RKNPU driver: v0.9.5`。
- 主流 RKLLM 文档/实测要求：**RKNPU driver ≥0.9.8**（部分 Qwen2.5-VL 权重说明写 ≥0.9.6，并在 0.9.8 测试；Radxa 文档明确要 v0.9.8；多篇 2026 部署指南同样强调低于 0.9.8 不能正常跑 RKLLM）。
  - [Radxa RKLLM 安装文档](https://github.com/radxa-docs/docs/blob/837d3dc8503c8912c705a1589e9eb02b9ae57a9e/i18n/en/docusaurus-plugin-content-docs/current/common/dev/_rkllm-install.mdx)
  - [Qwen2.5-VL-3B-RKLLM README](https://huggingface.co/happyme531/Qwen2.5-VL-3B-Instruct-RKLLM)（写 driver ≥0.9.6，示例检查 0.9.8）
  - [Android/Linux RK3588 部署指南（驱动 ≥0.9.8）](https://deeplearningpython.blog.csdn.net/article/details/163341652)
- 单靠安装 App/模型文件无法把内核驱动从 0.9.5 变 0.9.8；需要厂商内核/固件镜像更新（或自编译内核模块/刷机），风险与工作量都不小。当前板是课程共享/已经验收 OH 系统的开发板，**未经确认不应刷机**。

### 2.3 OpenHarmony musl 与 RKLLM 预编译 Linux 运行库的差异

- 本板是 OHOS：`/lib/ld-musl-aarch64.so.1`（musl）。
- RKLLM Runtime 官方发布是预编译 `.so`（按 Linux/Android 交叉工具链/NDK 构建）。公开常见平台是 Ubuntu/Armbian/Android；未找到官方可直接用于 OpenHarmony musl 的 `librkllmrt.so` 发布。
- 这不是“复制 .so 就能解决”的小问题：动态加载器、libc ABI、依赖库（如 OpenCV/NumPy 等，多模态 Python demo）都可能不兼容；即使能链上，还必须匹配驱动/运行时版本与内核。
- 另有华为开发者论坛的 `librkllmrt.so` 接入 HarmonyOS native 失败案例（链接可见 §8），说明不能假定可移植。

### 2.4 模型转换环境

- RKLLM-Toolkit 官方 wheel 针对 **Linux x86_64**（多为 Python 3.8–3.12 的 Linux wheel），并且需要 HuggingFace 权重下载、calibration/量化、RKNN/RKLLM 工具；Windows 直接装常见踩坑（须 WSL2/Ubuntu VM/Linux 机器）。
- 这意味着即使板端环境就绪，还需要一台 Linux 转换主机（可以是课程/个人 WSL2 或 Ubuntu 服务器），不能只在当前 Windows 工程里 `pip install` 了事。

### 2.5 内存与 OH UI 的余量

- 板上 `MemAvailable` 采集约 6.34 GiB（未跑大模型、未把 ClawMate 全部常驻时）；OH 桌面、ClawMate、系统服务还要占内存。
- Qwen3.5-2B 约 2.9 GB、Qwen3-VL-2B 约 5.5–6.5 GB、Qwen3.5-4B 约 5.4 GB（均为第三方测得/口径见 §3），其中 5.5 GB 以上在“同时开着 OH 桌面 + ClawMate”下会很紧张。
- 7B/8B/9B 的 W8A8 权重及运行时约 8–10 GB，**8GB 板上不做交互式部署**；加 16GB 板的 RK3588 或 RK1828 算力卡（内置 5GB 专用内存）才合适。

---

## 3. 候选模型与“能多大”评估

以下数字全部为**公开资料/第三方实测参考**，不是我在这块 RoboPi 上的实测；最终必须用匹配的 runtime 在本板重测。内存/速度受上下文长度、量化、是否启用图片编码器、CPU/DDR 频率、是否跑 OH 桌面影响很大。

| 候选模型（类型） | 转换/来源成熟度 | 量化/运行时要求 | RK3588 参考内存/速度 | 8GB RoboPi 评估 |
| --- | --- | --- | --- | --- |
| **Qwen3.5-2B**（视觉语言 VLM） | 第三方 Qengineering 预转换；Qwen3.5 支持是较新路线 | LLM W8A8 + Vision FP16；RKLLM runtime **1.3.0**；驱动按最新栈要求 ≥0.9.8 | RAM 约 **2.9 GB**；约 **11 tok/s**（448 图像编码器，Qengineering 表） | **最推荐先试**：内存最宽松、比 0.6B 大约 3.3×、带视觉。但 runtime 最新，必须确认 OH 可获得 1.3.0 兼容库/驱动 |
| **Qwen3-VL-2B-Instruct**（视觉语言 VLM） | 社区预转换；RKLLM 1.2.3 生态、官方有 multimodal demo 路线 | LLM W8A8（2.3 GB）+ vision RKNN（448:812 MB / 672:854 MB）；RKLLM ≥1.2.1，常见 1.2.3；驱动 ≥0.9.8 | Gatekeeper 表：**~15 tok/s decode**；峰值 RAM 约 **5.5 GB（448）** / **6.5 GB（672）**；编码器约 2 s（448）/4 s（672） | 可选但偏紧：448 编码器可尝试；672/896 在 OH+App 同时运行时风险高 |
| **Qwen3.5-4B**（视觉语言 VLM） | 第三方 Qengineering 预转换 | W8A8 + Vision FP16；RKLLM **1.3.0**；驱动 ≥0.9.8 | 总用 RAM 约 **5.4 GB**；约 **5.2 tok/s**（448） | 可考虑但紧且慢；质量换速度。若只做离线演示可以，GUI 多步任务每步会明显久 |
| **Qwen2.5-VL-3B-Instruct**（视觉语言 VLM） | 较成熟社区移植（happyme531），驱动 ≥0.9.6 | LLM W8A8 + vision RKNN；运行时依赖 Python `rknn-toolkit-lite2` 生态 | **6.1 GB**（上下文 1024）；编码器 3.4 s + prefill 2.3 s + **8.2 tok/s** | 偏老但资料多；8GB 上很紧、Python/多模态栈复杂，作为备选而非首选 |
| **Qwen2.5-3B** / **Qwen3-4B**（纯文本） | 官方/社区预转换、RKLLM 常见 | W8A8；RKLLM 1.2.x/1.3.x | Qwen2.5-3B W8A8 权重约 3.5 GiB；Qwen3-4B 官方 benchmark 参考约 **4.0 GB / 6.53 tok/s**（短上下文，旧版数据） | 内存可行；但**不能看截图**，无法直接替换 GUI Agent 的视觉模型，可用于离线资料问答/文本判断 |
| **Qwen2.5-7B / DeepSeek-R1-Distill-Qwen-7B**（纯文本） | 有社区 RKLLM 包；7B 非官方主推 | W8A8 权重约 8.3 GB；需新驱动/运行时 | 8GB 板内存不足（加上 OH/App/运行时几乎必 OOM 或极限换页）；有社区反馈 7B/部分 R1 在 RKLLM 上输出异常 | **不推荐**；要到 16GB RK3588 或 RK182X 协处理器才考虑 |
| **MiniCPM-V 2.6** / **Qwen3.5-9B** | 有 RKLLM 移植 | — | MiniCPM-V 2.6 约 **9.7 GB**；Qwen3.5-9B 约 **9.2 GB** | **超出 8GB，不推荐** |
| **Gemma4 E2B**（文本/小模型，官方最新 benchmark 有 RK3588 行） | 官方 1.3.0 支持 | W8A8；1.3.0 | 约 2.5 GB / 11 tok/s（官方 benchmark 片段） | 内存可行但不是本项目中文视觉 Agent 首选；可作为文本对照 |
| **当前 CPU 基线 Qwen3-0.6B-Q8_0** | 已在板上 | 纯 CPU llama.cpp/-ngl0 | 610 MB 文件、线程=2；本次未跑基准 | 作为“更大”对照，2B/4B NPU VLM 才有明显参数提升 |

**参考来源：**

- 官方 RKLLM benchmark 与当前发布说明：[airockchip/rknn-llm benchmark.md](https://github.com/airockchip/rknn-llm/blob/f7390530443bf84f0394255a449d7cbe81e69d1c/benchmark.md)、[最新 release v1.3.0](https://github.com/airockchip/rknn-llm/releases/tag/release-v1.3.0)、[Qwen3-4B w8a8 表（社区镜像）](https://codeberg.org/airockchip/rknn-llm/commit/d8a9f6a9cce06922bf61ea9151d72fbf55dd55bb)。
- Qwen3.5-2B / 4B 第三方 RK3588 移植与速度表：[Qengineering/Qwen3.5-2B-rk3588](https://huggingface.co/Qengineering/Qwen3.5-2B-rk3588)、[Qengineering/Qwen3.5-4B-rk3588](https://huggingface.co/Qengineering/Qwen3.5-4B-rk3588)、[性能表 commit](https://huggingface.co/Qengineering/Qwen3.5-0.8B-rk3588/commit/7716de7eec36b6be69f6c35c3fb4559910c9606f)。
- Qwen3-VL-2B 预转换及 RKLLM-API-Server 实测表：[GatekeeperZA/Qwen3-VL-2B-Instruct-RKLLM-v1.2.3](https://huggingface.co/GatekeeperZA/Qwen3-VL-2B-Instruct-RKLLM-v1.2.3)、[RKLLM-API-Server](https://github.com/GatekeeperZA/RKLLM-API-Server)。
- Qwen2.5-VL-3B：[happyme531/Qwen2.5-VL-3B-Instruct-RKLLM](https://huggingface.co/happyme531/Qwen2.5-VL-3B-Instruct-RKLLM)。
- Qwen2.5-3B / MiniCPM-V 2.6 / 7B 大小及 8GB 评估：[Qwen2.5-3B-RKLLM 文件表](https://huggingface.co/HanzoHuang/Qwen2.5-3B-Instruct-RKLLM)、[MiniCPM-V-2.6-rkllm](https://huggingface.co/thanhtantran/MiniCPM-V-2_6-rkllm)、[Qwen2.5-7B W8A8 约 8.31GB](https://huggingface.co/FlimsyFox/Qwen2.5-7B-Instruct-rk3588-1.1.2)、[8GB/7B 经验](https://enm.gzdcsmt.com/cn/sys-nd/4454.html)。
- 第三方数据仅作选型初筛；不同转换版本/上下文/温控/OH 后台会显著改变结果，**不能当作本板已验收**。

---

## 4. 按目标选型建议

### 4.1 如果开放课题只要求“做出比 0.6B 更大的 NPU 模型演示”

优先级：

1. **Qwen3.5-2B（VLM）**：内存约 2.9 GB、约 11 tok/s，最容易和 OH/ClawMate 共存；能看图，展示效果最好。前提是你能拿到 RKLLM **1.3.0** 兼容的 OH/板端运行环境（当前没有）。
2. **Qwen3-VL-2B（VLM，448 编码器）**：如果你能拿到的是 RKLLM 1.2.3 生态/社区预转换，且驱动足够；约 5.5 GB 偏紧但有机会。
3. **Qwen3.5-4B / Qwen3-4B（文本）**：想强调“4B 级参数”且仅做文本问答时；VLM 4B 约 5.4GB/5.2 tok/s 较慢，文本 4B 约 4.0GB/6.5 tok/s 更稳一些。

### 4.2 如果目标是直接接替 ClawMate 的视觉推理（截图 → JSON 动作）

- 只能用**多模态**：Qwen3.5-2B 或 Qwen3-VL-2B；纯文本 Qwen3-4B 不可行。
- 但要把“NPU 推理”接进现有 App，需要补一个本地 OpenAI 兼容桥接：将 `messages[].content[].image_url` data URL 解码成图片，走 RKNN 视觉编码器 + RKLLM 多模态 prompt，再把 token 流/文本包装回 OpenAI JSON。RKLLM 官方主要提供 C API/`llm_demo` 与多模态示例，不是现成可给 OH ClawMate 用的 `/v1/chat/completions` 服务。
- 当前 ClawMate 的 Agent 每步都要截图请求、可能多轮（此前同条件 Qwen 用了 8 次模型调用、总 43.3 s）；本地 2B VLM 编码+prefill+decode、再加上多步规划，**可能比远程 35B 更慢**。因此建议：
  - 先做 **“NPU 本地文本问答/实验模式”**（不替换远程视觉链路）；
  - 或做 **独立 VLM 单图/单任务 demo** 作为开放课题展示；
  - 只有在实测单步延迟、JSON 成功率、内存都过关后，才考虑替换设备任务默认模型。

### 4.3 量化为 w8a8 还是 w4a16

- 当前可用 **W8A8** 的官方/社区包最多，兼容性与精度更稳；2B/4B 在 8GB 上 W8A8 才刚够/偏紧。
- RK3588 的 W4A16 可减小权重但并非所有转换/算子都同样成熟，可能需要更多调试；若 Qwen3.5-2B W8A8 已经 2.9GB，优先 W8A8，别一上来为省内存换 W4 增加不确定性。
- 任何模型都应先跑原版预转换包验证链路，再考虑自己转换/微调；不要用 GGUF 直接当 `.rkllm`。

---

## 5. 可行路线对比与建议

| 路线 | 怎么走 | 优点 | 主要阻塞/风险 | 建议 |
| --- | --- | --- | --- | --- |
| **A. 当前 OH 镜像直接上 RKLLM** | 在板上放 `librkllmrt.so` + `.rkllm`，用 C/Python 服务调用 | 若成功，App 可全在 OH 内、离线 | 现无 RKLLM 库/模型；musl 与 Linux 预编译库不匹配；驱动 0.9.5<0.9.6/0.9.8 | **当前不可行**；需厂商提供 OH 版 RKLLM/驱动更新，才转为可评估 |
| **B. 更新 RoboPi 官方 OH 镜像到带 NPU0.9.8+RKLLM 的版本** | 向老师/厂商确认是否有新镜像；备份后刷机或换一块板 | 保留 OH/ClawMate 环境，路径最干净 | 不确定是否有此镜像；刷机可能影响现有验收；仍要写桥接与模型适配 | **首选 Go/No-Go**：先问清镜像与运行时；有则试 Qwen3.5-2B/Qwen3-VL-2B |
| **C. 同一块板 Linux 启动 / 另一块 RK3588 Linux 板做 NPU 服务** | Ubuntu/Armbian + RKNPU0.9.8 + RKLLM1.3.0；跑 RKLLM 服务/llm_demo；ClawMate 通过局域网 HTTP 访问 | 工具链最成熟、现成基准/模型多；板官方支持 Linux | 会离开当前 OH 系统；同板不能同时跑 OH App（除非另一块板/PC网关）；需要 Linux 环境与刷机 | 如果开放课题只要求 NPU 大模型演示，**这是最快出结果**；若必须 OH App 同机则只能当外部服务 |
| **D. OpenHarmony 上的开源 `oh-llama.cpp` / RKNN LLM backend** | 用 OpenHarmony-Robot 的 oh-llama.cpp 构建带 RKNN 后端的 llama.cpp；GGUF 模型 | 理论可留在 OHOS musl，不依赖 glibc RKLLM | 非常新/实验性；需 RKNN backend 支持与驱动/运行时版本匹配；缺本板验证数据；性能和模型支持未知 | 并行小 PoC/长期探索，**不作为本轮主路线** |
| **E. 只做现有 RKNN CV / 不碰 LLM** | 用已可用 `librknnrt` 跑检测/分类/视觉编码器 | 今天就能跑，已实测29.5ms | 不是“更大模型”，开放课题可能不接受 | 可作为已有 NPU 能力佐证，但不满足大模型目标 |

补充：`oh-llama.cpp` 项目见 [OpenHarmony-Robot / mdvista 镜像](https://gitcode.com/mdvista/oh-llama.cpp)；其构建需要 GCC aarch64 工具链，属实验路线，不能用“有仓库”当作已验证可行。另一篇 2026 年的 `ork-driver`/llama.cpp NPU 后端资料也表明该方向仍在快速演进，且对 rknpu/librknnrt 版本、DDR governor 等条件敏感。

---

## 6. 推荐的最小验证计划（拿到运行库/镜像后再做）

> 当前没有更新驱动/RKLLM，以下为建议，尚未执行。不要在没确认镜像来源前刷坏当前 OH 板。

### Phase 0：Go/No-Go（0.5 天）

1. 向老师/板卡厂商确认：
   - 是否有 **RoboPi OpenHarmony 更新镜像**：RKNPU driver ≥0.9.8，且包含 musl 可用的 RKLLM runtime（或官方 OHOS RKLLM 支持）？
   - 若没有，是否允许**换一块可刷 Linux 的 RoboPi / 备用板**做 NPU 服务（不破坏当前已验收 OH 板）？
   - 开放课题是否接受“NPU 模型独立演示”，还是必须接入当前 ClawMate UI？
2. 没有上述任一支持 → 结论写“**当前 OH 镜像 NPU 大模型不可行，硬件可跑 RKNN CV**”；不要冒险改固件。

### Phase 1：最小 NPU LLM 证据（Linux/新镜像，0.5–1 天）

- 在 Ubuntu 22.04 x86_64（WSL2 VM/服务器）准备 RKLLM-Toolkit 1.3.0（或与板端 runtime 匹配的1.2.3），下载预转换模型而非先自行量化：
  1. 首选 **Qwen3.5-2B-VL** 或（更保守 runtime）**Qwen3-VL-2B w8a8 + 448 vision encoder**；
  2. 文本-only 冒烟：`只回复 NPU_OK`，确认文本能生成且 NPU 负载 >0；
  3. 单图冒烟：输入一张 800×1280 的 UI 截图，问“图中有哪些按钮/文字”，输出必须基于图像、不能胡编。
- 记录：NPU load、MemAvailable/峰值 RSS、冷启动加载时间、TTFT、decode tok/s、JSON 解析成功率、温度/是否降频。

### Phase 2：与 ClawMate 任务对齐（1 天）

- 用当前 Agent 的同类提示词/截图尺寸（800×1280 截图，长边缩到模型允许尺寸），测 1 个“打开备忘录新建写入保存”任务的完整步数、每步时延、JSON 错误/纠正次数、是否 OOM。
- 验收标准建议（最低门槛，可调）：
  - 不 OOM、不触发系统杀 App；推理后 MemAvailable > ~300–500 MB；
  - 单任务能在可接受时间（如 ≤2–3 分钟）完成，或能证明只作离线/演示模式；
  - 动作 JSON 格式与 grounding 正确率不低于当前远程方案（需要多次重复，不可只看一次 success）。
- 不达标：保留远程模型为默认，仅将 NPU 模型作为独立 open-topic 演示或文本问答模式，不替换。

### Phase 3：接入（仅在 Phase2 达标后）

- 在板端/局域网写 OpenAI 兼容 adapter，端点 `POST /v1/chat/completions`，同时支持 `image_url`（base64 data URL）和 JSON 输出；ClawMate 设置页指向本地 URL、模型名填本地模型名、Key 填占位 `xxxx`（本地 endpooint 不校验也可以）。
- 先做**可选模式切换**，不要直接改默认课堂 Qwen 配置；保留当前远程/DSH 路径回退。
- 设备上验证冷启动、内存、超时重试，并记录实测结果到交接文档。

---

## 7. 风险与限制

- **最大阻塞不是算法、是平台软件栈**：当前 OH 镜像没有 RKLLM runtime、驱动旧、musl 与预编译 glibc 不匹配。没有这些，不建议直接接 App；不要用 `librknnrt` 硬加载 `.rkllm`。
- **模型数字来自第三方/不同板卡**：Qwen3.5/Qwen3-VL 的 RAM/tok/s 会因 runtime、上下文、图片编码器分辨率、DDR/NPU governor、是否开 OH 桌面而变。必须在本板实测后才写入验收报告；不要直接引用社区数字声称达标。
- **8GB 内存墙**：2B 合适；4B VLM/3B VL 偏紧；7B+ 需16GB或RK182X。同时运行 ClawMate OH UI 和推理服务会使内存更紧，可能被 LMK/系统杀进程。
- **质量/Agent 可靠性**：2B/4B 本地 VLM 的能力与 JSON/坐标 grounding 远不能假定等同远程 35B；之前 DeepSeek 换模实验已说明“更快/更便宜不等于 Agent 任务更可靠”，必须用冷重开落盘验证，不可只看自报 success。
- **许可证/分发**：Qwen 系列及第三方转换权重分发前核对上游许可证与模型卡；不要把大模型权重塞回本交付包（原交付包已完成脱敏，保持不动）。
- **当前板共享/刷机风险**：板上有其他实验留下的文件和当前 OH 验收环境；不擅自刷机、不覆盖 vendor、不改 NPU 驱动；升级前需备份/备用板。
- **本次未做**：未升级驱动/固件，未安装 RKLLM 库或模型，未下载大模型，未改 ClawMate，未在 NPU 上跑 LLM/VLM；仅运行了厂商自带 RKNN 检测 demo 验证 NPU 可用。因此“能用哪个大模型”是**有依据的候选推荐**，不是已验收结论。

---

## 8. 主要来源

1. Rockchip RK3588 产品规格（6TOPS、三核、INT4/INT8/INT16/FP16/BF16/TF32）：<https://www.rock-chips.com/a/cn/product/RK35xilie/2022/0926/1656.html>
2. Rockchip RKLLM 官方仓库（Toolkit/Runtime/驱动栈与多模态示例）：<https://github.com/airockchip/rknn-llm>；最新 release v1.3.0：<https://github.com/airockchip/rknn-llm/releases/tag/release-v1.3.0>
3. RKLLM 官方 benchmark（RK3588 Qwen3/Qwen3.5/Gemma4/MiniCPM3 等行）：<https://github.com/airockchip/rknn-llm/blob/f7390530443bf84f0394255a449d7cbe81e69d1c/benchmark.md>（镜像：<https://raw.githubusercontent.com/airockchip/rknn-llm/main/benchmark.md>）
4. Radxa RKLLM 安装要求（RKNPU driver v0.9.8）：<https://github.com/radxa-docs/docs/blob/837d3dc8503c8912c705a1589e9eb02b9ae57a9e/i18n/en/docusaurus-plugin-content-docs/current/common/dev/_rkllm-install.mdx>
5. Qwen2.5-VL-3B RKLLM（RAM6.1GB、编码3.4s、prefill2.3s、8.2tok/s、驱动≥0.9.6）：<https://huggingface.co/happyme531/Qwen2.5-VL-3B-Instruct-RKLLM>
6. Qwen3-VL-2B RKLLM 模型文件与运行要求：<https://huggingface.co/GatekeeperZA/Qwen3-VL-2B-Instruct-RKLLM-v1.2.3>；RKLLM-API-Server 峰值内存/编码时间/15tok/s 表：<https://github.com/GatekeeperZA/RKLLM-API-Server>
7. Qwen3.5-2B/4B RK3588 NPU 移植与性能表：<https://huggingface.co/Qengineering/Qwen3.5-2B-rk3588>、<https://huggingface.co/Qengineering/Qwen3.5-4B-rk3588>、<https://huggingface.co/Qengineering/Qwen3.5-0.8B-rk3588/commit/7716de7eec36b6be69f6c35c3fb4559910c9606f>
8. Qwen2.5-3B RKLLM 权重：<https://huggingface.co/HanzoHuang/Qwen2.5-3B-Instruct-RKLLM>；MiniCPM-V-2.6 RKLLM（9.7GB）：<https://huggingface.co/thanhtantran/MiniCPM-V-2_6-rkllm>；Qwen2.5-7B W8A8 约8.31GB：<https://huggingface.co/FlimsyFox/Qwen2.5-7B-Instruct-rk3588-1.1.2>
9. RK3588 8GB/7B 经验及 RK3588 支持范围：<https://enm.gzdcsmt.com/cn/sys-nd/4454.html>
10. RoboPi 板卡规格（RK3588/8GB/64GB，支持 OpenHarmony、Linux）：<https://gitcode.com/openharmony-robot/device_board_syslong/tree/RoboOH-v2.0-Release/robopi>；RoboFrame 对 OH5.1 musl 交叉编译与 RK3588 NPU 的说明：<https://pages.openeuler.openatom.cn/embedded/docs/build/html/openEuler-26.09/features/embodied_ai/overview/supported_platforms.html>
11. OpenHarmony RKNN backend llama.cpp 研究项目 `oh-llama.cpp`：<https://gitcode.com/mdvista/oh-llama.cpp>（实验性，非官方 RKLLM）
12. RKLLM 多模态 Qwen3-VL-2B 部署示例（Requires RKLLM/RKNN runtime）：<https://openkits-wiki.easyeda.com/zh-hans/tspi-4-rk3588/ai/qwen3-vl-2b-deploy.html>
13. HarmonyOS native 链接 prebuilt `librkllmrt.so` 失败案例（说明跨系统库并非即插即用）：<https://developer.huawei.com/consumer/cn/forum/topic/0202176741868372022>

---

## 9. 本地证据文件

- `evidence/board-probe.txt`：本板只读探测汇总（SoC、内核、内存、libc、NPU sysfs、缺少 RKLLM、CPU 基线）
- `evidence/rknn-yolov5-smoke-with-npu-load.txt`：厂商 RKNN demo 原始终端输出 + 并行 NPU load（Core0 46%）

本次调研未改动交付包、已验收 HAP、原始工作树或板上模型文件。
