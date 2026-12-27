# EdgeInference 仓库 NPU 线索核查（补充并更正前一份 NPU 调研）

核查对象：`https://gitcode.com/Ashley-Bai/EdgeInference`  
核查时间：2026-12-23（Asia/Shanghai）  
本机临时只读副本：`%TEMP%\EdgeInference-review`（`main` @ `77b3a53abb1c99928a0bfcd40a63806bce275577`，2026-12-21 13:25:57 +08:00）  
关联核查：官方示例仓库 `houmo-ai/houmo-examples` 的 `release_xh2_v1.5.0` 分支（commit `9121ddac32d0d1a7317103a592b22f955d656050`，2026-09-28）。

---

## 1. 结论先说

1. **能在 EdgeInference 找到 NPU 相关内容，但目前只在 README 的思考题里，没有可运行代码/脚本/模型。**
   - 当前 README 第 212–218 行是 `Part 2　思考题 · 如果把推理迁移到 NPU`，明确写：  
     > 目前缺少适配这块 OpenHarmony 开发板的后摩 XH2 SDK，本节只需简答，无需上板。
   - README 末尾（242 行）给了一个外部链接：**后摩 XH2 C++ 示例**  
     `https://github.com/houmo-ai/houmo-examples/tree/release_xh2_v1.5.0/models/llm/qwen3.5/cpp`
   - 当前仓库总共只有 9 个文件：`README.md`、`bench.sh`、`deploy.sh`、`smoke.sh`、`summarize.py`、`llama-completion`、两个 LICENSE、`.gitignore`。对全仓库 `git grep` 搜 `npu|xh2|houmo|tcim|rknn|rkllm|.hmm`，除 README 的上述几行/链接和二进制匹配外，**没有任何 NPU 脚本、依赖、驱动、模型或环境配置**。这只是一个 **CPU llama.cpp Qwen3-0.6B 实验**。

2. **EdgeInference 里的 NPU 不是 RK3588 内置 RKNPU，而是外置“后摩 XH2”加速器。**
   - 历史提交 `3964540`（2026-12-21 08:18，“Update edge inference lab instructions and optional XH2 exercises”）曾包含一整段可执行的 **可选 XH2 实验**；当前提交 `77b3a53`（同日13:25，“…shorten NPU section to discussion questions”）把它删减为 3 道思考题。
   - 历史说明明确写：**后摩 v1.5.0 的 Linux + XH2 文本生成路径**；官方 C++ 示例列出 Linux、Windows 11、Android Native，**未给出 OpenHarmony 构建流程**。所以连原有可选实验都不是 OH 板端原生方案，只是 Linux 主机 + XH2 的拓展选做。
   - 它使用的模型是 **Qwen3.5-0.8B**，需要 `.hmm` prefill/decode、量化 embedding、tokenizer 等文件，**不能直接用 CPU 实验的 GGUF**。

3. **重要更正：板子上确实有外置后摩 XH2A 硬件，而且驱动/部分运行时能让它被识别。**
   - 之前 `NPU大模型可行性与选型调研.md` 初版只核查了 RK3588 内置 RKNPU/RKLLM，得出了“当前 OH 镜像没有 RKLLM 运行时”的结论；这对内置 RKNPU 路线仍成立，**但不适用于 EdgeInference 所指的后摩 XH2**。
   - 本次进一步探测到 RoboPi 上：
     - PCIe `0000:01:00.0`，`vendor=0x1f6b`、`device=0x0c00`、`subsystem=0x00ff:0x0055`，绑定驱动 `houmo,xh2a` / 模块 `xh2a_drv`，`driver_version = xh2a driver version v1.5.0`。
     - `/dev/xh2a_ctl0`、`xh2a_ipu0`、`xh2a_memory_*` 等 11 个设备节点和 `/sys/class/xh2a_*` 类。
     - 板上已有 `/data/local/houmo/bin/get_devices`、`libtcim_runtime_lite.so`、`libtcim_dev_ctrl.so`、`/data/local/houmo-sdk/lib/libhal_xh2a.so`、`/vendor/lib64/libhal_xh2a.so`。
     - 用 `LD_LIBRARY_PATH` 指到这些库后运行 `get_devices --version` → **TCIM Version: v2.5.0**（build 2026-05-26）；`--backend` 列出 **Yh1HalBackend、Xh2HalBackend、Xh1HdiBackend**；`--num xh2` → **1**。  
       → **XH2 硬件在位、驱动加载，TCIM 运行时能枚举到 1 个 XH2 后端设备。**
   - 但当前板上**未找到 Qwen3.5 的 `.hmm` 模型、houmo-examples 源码/可执行 demo**；`/data/local` 里只有 `/data/local/houmo` 与 `/data/local/houmo-sdk` 的少量运行时库，没有 examples，默认 shell 也没设置 `TCIM_RUNTIME_PATH` / `HOUMO_EXAMPLES_PATH`，查找库需手工加 `LD_LIBRARY_PATH`。所以**目前只能证明“设备可枚举”，尚未证明能跑通 XH2 LLM 推理**。

---

## 2. EdgeInference 的版本/历史细节

| commit | 时间 | 标题 | NPU 相关内容 |
| --- | --- | --- | --- |
| `64d47f5` | 2026-12-21 08:14 | Initial commit | 初始 README |
| `5410906` | 2026-12-21 08:17 | Add OpenHarmony ARM64 Qwen inference lab and benchmark scripts | 加 CPU 实验脚本、二进制，README |
| `3964540` | 2026-12-21 08:18 | Update edge inference lab instructions and optional XH2 exercises | README 含完整 **Part 2 拓展选做 · 在后摩 XH2 NPU 上部署** |
| `77b3a53` | 2026-12-21 13:25 | Add OpenHarmony flashing and CPU optimization labs, shorten NPU section to discussion questions | 重写 CPU 实验；**删掉 XH2 步骤，只保留 3 道思考题**，并注“缺少适配这块 OpenHarmony 开发板的后摩 XH2 SDK” |

当前版本 `git grep -n -i -E 'npu|xh2|houmo|后摩|tcim|\.hmm|rknn|rkllm' HEAD -- .` 仅命中：
- `README.md:212,214,216,217,218`（Part 2 标题/说明/思考题）
- `README.md:242`（后摩 XH2 C++ 示例链接）
- 二进制文件内部偶然字节匹配、`summarize.py` 的 `input_tokens`（不是 NPU 代码）

**结论：当前仓是纯 CPU 实验包；找不到任何现成 NPU SDK/脚本/模型。**

---

## 3. 历史 `3964540` 曾给出的 XH2 部署路径（仅留档）

被删掉的旧版 README 中的关键信息（原文见 `git show 3964540:README.md`，对应第 ~132–173 行）：

- **平台**：沿用后摩 v1.5.0 的 **Linux + XH2** 文本生成路径。官方 C++ 示例列 Linux、Windows 11、Android Native，**没有 OpenHarmony 构建流程**。必须“拿到兼容的 XH2 设备、驱动、TCIM Runtime 和完整示例工程”后才执行。
- **模型**：选择示例支持的 **Qwen3.5-0.8B**，准备同版本 `prefill.hmm`、`decode.hmm`、量化 embedding 文件、tokenizer 目录和匹配配置。**CPU 的 GGUF 不能直接用**。自己转换需在厂商支持的 Linux x86-64 环境按模型指南量化/编译，量化阶段需 GPU；优先用已编译产物。
- **环境变量与构建**：
  ```bash
  export HOUMO_TARGET=xh2
  export HOUMO_EXAMPLES_PATH="$PWD"
  export TCIM_BACKEND=Xh2HalBackend
  export TCIM_RUNTIME_PATH=/opt/tcim_runtime
  cd models/llm/qwen3.5/cpp
  bash build_linux.sh
  ./build/demo --help
  ```
- **推理命令**：
  ```bash
  model_dir="$HOME/models/qwen3.5-0.8b-xh2"
  ./build/demo --model_name qwen3.5 --model_size 0.8b \
    --prefill "$model_dir/prefill.hmm" --decode "$model_dir/decode.hmm" \
    --embedding "$model_dir/quant_embedding.bin" --tokenizer "$model_dir/tokenizer" \
    --prompt "The board demo is in room C305. Which room hosts the demo? Reply with only the room code." \
    --max-tokens 96 2>&1 | tee npu.log
  ```
- **验收提醒**：检查设备初始化、模型加载、生成文本和 profiler 统计；要用运行时后端执行记录或设备监控证明计算实际提交到 XH2，**仅设置环境变量或得到 C305 不够**。对比 CPU 与 XH2 时要记录模型/精度/输入输出/计时范围/答案质量；两平台模型和运行时不同，只能比较两套部署方案，不能直接算硬件加速比。
- 旧版故障表还有 `NPU 初始化失败：先核对设备识别和驱动，再检查运行库、模型目标芯片与版本，保留首条错误`；最新版也删掉了这一行。

当前 commit 将以上整段删为思考题，同时引用 `houmo-ai/houmo-examples` 的 `release_xh2_v1.5.0` 作为延伸阅读。

---

## 4. 外部 `houmo-examples`（被 README 链接）实际支持什么

从公开 GitHub 仓库只读元数据/README 确认（branch `release_xh2_v1.5.0`, commit `9121ddac…`）：

- `models/llm/qwen3.5/README.MD`：
  - 模型：**Qwen3.5-0.8B、2B、4B、9B、122B-A10B**（例子只适用于 `xh2`）。
  - 产物：`*_prefill.hmm`、`*_decode.hmm`、`*_visual_m96/m196/m384/m704/m1536.hmm`（视觉多档），以及量化 embedding / tokenizer。
  - 量化/编译仅支持 **Linux x64**，量化需要 **NVIDIA GPU + CUDA 12.8**（Docker 镜像后摩大道）；运行时文档列 **Linux / Windows 11 / Android Native**，没有 OHOS。
  - 模型权重不随示例发布，可用 `get_model.py --type hmm ...` 下载预编译 `.hmm`（部分模型/类型支持；自己转换需要 GPU）。
- `models/llm/qwen3.5/cpp/README.MD`：
  - C++ demo支持文本生成（只传 prefill/decode/embedding/tokenizer）和 **multimodal MLLM**（`--image` + `--visual` dynamic HMM）。
  - 构建脚本：`build_linux.sh`、`build_win.bat`、`build_ndk.sh`（Android）；仍无 OpenHarmony。
- 因此：**如果拿到可用 XH2 环境，课程材料所指的 NPU 路线可跑的模型远不止 Qwen3.0.6B：官方示例至少列到 Qwen3.5-4B/9B（甚至 122B-A10B 的编译配置）**。但能否在这块板上跑，要看实际卡内存、主机 8GB 内存和 runtime/示例是否匹配；README 的模型支持列表 ≠ 本板已验证性能。

性能/规格参考（第三方，非本板实测）：
- 后摩 M50 单芯官方规格页：**160 TOPS @INT8、100 TFLOPS @bFP16、内存 12–48 GB、典型功耗 10 W**、PCIe Gen4 x4；LQ50 M.2 卡基于 M50。
- Firefly LQ50 指南（第三方实测，Linux 主机 + 8900 级板）称：Qwen3.5-**0.8B 约 2.1GB、8GB 板无 swap 可跑、E2E约25 tok/s**；**9B 加载峰值>8GB，8GB 板会 OOM，需要 swap**；0.8B/2B/4B 还有规格。  
  → 对当前 **8 GB RoboPi**，XH2 上应优先尝试 **Qwen3.5-0.8B/2B**，4B 需谨慎，9B 不能直接假设可跑；122B-A10B 不是本板现实目标。
- 本板只看到 1 个 XH2 逻辑设备，`get_devices` 不汇报卡内存大小；需要 `hm_smi -a` 或厂商工具确认具体 M50/卡型号与内存。

---

## 5. 对前一份 NPU 调研的修正与当前建议

### 5.1 分开两条 NPU 路线

| 路线 | 硬件 | 当前板端事实 | 课程材料 | 可行性判断 |
| --- | --- | --- | --- | --- |
| 内置 RK3588 RKNPU（6TOPS） | fdab0000.npu + 3核 NPU | 驱动0.9.5、librknnrt2.4.1b0，RKNN YOLO可跑；**无RKLLM runtime/模型；musl且驱动低** | EdgeInference 完全没提 RKNN/RKLLM；Part1是CPU | 跑大模型需刷/升级到RKLLM0.9.8+、适配musl，当前不可开箱；此前判断依然成立 |
| **外置后摩 XH2A (M50 系)** | PCIe 1f6b:0c00，xh2a_drv v1.5.0，/dev/xh2a_* | **TCIM v2.5.0 + get_devices 识别 Xh2HalBackend=1**；有 libhal/tcim runtime lite；但无 Qwen3.5 .hmm、无示例源码；runtime来源/版本匹配待确认 | **EdgeInference 的 NPU 指的就是这个**（历史 XH2 选做，当前删为思考题；README说缺适配 OH 板的 XH2 SDK） | **最相关且看起来更可行**：硬件/驱动/部分 runtime 已在；需补齐匹配的示例工程和预编译 .hmm，再做 OHOS 端编译/运行 PoC。目前只验证到设备枚举，**还未跑过模型** |

### 5.2 下一步建议（按优先级）

1. **先确认板上 `/data/local/houmo` 这份 runtime 的来源与版本**：它可能是其他课程项目/实验安装的（本板 `/data/local/workspace` 还有 AeroVLA、GroundingDINO 的 `.hmm`），目前没有 `houmo-examples` 源码，没有 `hm_smi`/`hm_check`，默认 `TCIM_RUNTIME_PATH` 未设置；TCIM v2.5.0 与 EdgeInference 旧指南/外链的 v1.5.0 可能 API/驱动要求不完全一致。不要覆盖现有环境。
2. **拿到匹配的 `houmo-examples`（建议先试 `release_xh2_v1.5.0` 或与 runtime v2.5.0 对应的 release）和预编译 Qwen3.5-0.8B `.hmm`**：
   - `get_model.py --type hmm --model_name qwen3.5 --model_size 0.8b`（需 Linux/网络/JFrog 或课程资源）；准备 tokenizer/embedding/prefill/decode（若做视觉还需 visual HMM）。
   - 若只验证文本，可不传 `--image`；要验证 ClawMate 视觉/截图，必须包含 `--visual` 与 `--image` 的动态视觉 HMM。
3. **在板上直接运行已有可执行 demo 或编译 OHOS 版**：
   - 官方只有 Linux/Windows/Android 构建脚本；本板 OHOS musl 需要像 `/data/local/houmo/bin/get_devices` 那样已有 `libtcim_runtime_lite.so` 等适配库，并自行编译 C++ demo/链接 `libtcim_runtime_lite`、`libhal_xh2a`（或找到已编译好的 OHOS demo）。这是接下来真正的工程点。
   - 也可先在 Linux 主机/另一块带 XH2 的机器验证模型和正确性，再处理 OHOS 编译移植。
4. **最小验收**：`get_devices` → 跑 `demo` 文本输出 C305 → 输入图片/多模态输出合理 → 记录 `perf_stats`、NPU/驱动监控与内存 → 再讨论接入 ClawMate。
5. **对 ClawMate 的集成**：XH2 的 C++ demo 同样不是 OpenAI HTTP Server；如果要让 OH ClawMate 使用，需要写桥接服务（C++/NAPI 或本地 HTTP 适配）把截图/JSON 输出接进现有模型接口；建议先在独立模式验证，不直接替换远程默认模型。

### 5.3 简短答用户

**EdgeInference 里能找到 NPU，但只是思考题和历史可选 XH2 实验；它指向的是后摩 XH2，不是 RK3588 的 RKNPU。** 好消息是：本板确实插着 XH2A，驱动 `xh2a v1.5.0` 在位，板载 TCIM v2.5.0 的 `get_devices` 能识别到 **1 个 XH2Backend**；坏消息是 `houmo-examples` 源码、Qwen3.5 的 `.hmm` 模型和 OpenHarmony demo 目前都没找到，EdgeInference 当前也明确说“缺少适配这块 OpenHarmony 开发板的后摩 XH2 SDK”，所以**还没有到跑通模型的阶段**，需要补齐匹配版本的示例/模型并做 OHOS 编译验证。如果这条打通，XH2/M50 的规格与官方示例支持 Qwen3.5-0.8B/2B/4B/9B，空间比 RK3588 内置 RKNPU 的 RKLLM 路线更大；但 8GB 主机上 9B 大概率需 swap，先从0.8B/2B验证。

---

## 6. 证据与复现

- `evidence/xh2-board-probe.txt`：本次 XH2 PCIe/驱动/设备节点/runtime/get_devices 记录。
- EdgeInference 只读副本：`%TEMP%\EdgeInference-review`（HEAD `77b3a53`，9 文件；完整历史4 commits）；旧 README 可用 `git show 3964540:README.md` 查看。
- `houmo-examples` 只读元数据副本：`%TEMP%\houmo-examples-review`（branch `release_xh2_v1.5.0` commit `9121ddac…`）；`models/llm/qwen3.5/README.MD`、`cpp/README.MD`。
- 本次只读探测，未修改 EdgeInference 仓库、板端 `/data/local/houmo` 或交付包；运行 `get_devices` 是只查询设备，不做推理、不写板端模型。

### 来源链接

- EdgeInference：<https://gitcode.com/Ashley-Bai/EdgeInference>（`main`@`77b3a53`，历史 `3964540`）
- 后摩 XH2 Qwen3.5 C++ 示例：<https://github.com/houmo-ai/houmo-examples/tree/release_xh2_v1.5.0/models/llm/qwen3.5/cpp>
- 后摩 XH2 Qwen3.5 模型说明（0.8B/2B/4B/9B/122B-A10B、.hmm、转换要求）：<https://github.com/houmo-ai/houmo-examples/blob/release_xh2_v1.5.0/models/llm/qwen3.5/README.MD>
- 后摩漫界 M50 官方规格（160TOPS INT8 / 12–48GB）：<https://www.houmoai.com/60/ProductType.html>
- Firefly LQ50 指南（Qwen3.5 0.8B 约2.1GB，9B在8GB板需swap）：<https://community.t-firefly.com/docs/products/accessories/HOUMO-LQ50/started>
- 后摩 XH2 软件平台/开发者文档：<https://developer.houmoai.com/hmdoc/v3/software/software-manual/v1.5.0/applications/modelzoo_user_guide/02_models/llm/llm_qwen3.5.html>

---

## 7. 追加：XH2 上比 Qwen3.5-0.8B 更大的其他模型（2026-12-23 15:10）

来源：`houmo-examples` 的 `release_xh2_v1.5.0`（EdgeInference 当前 README 链接的版本）与 `release_xh2_v1.6.0`（当前最新分支，commit `2127cfcd99ba482781155193cd53eb9314cbea29`）的模型目录/README。两者模型支持有演进；板载 runtime 为 TCIM v2.5.0，实际兼容需按厂商版本配对，以下为官方示例清单而非本板实测。

### 7.1 最优先：同家族放大（改动风险最低）

| 模型 | 类型/大小 | 官方示例/资源备注 | 对当前板 |
| --- | --- | --- | --- |
| **Qwen3.5-2B** | 多模态 VLM / 2B 级 | `models/llm/qwen3.5` 支持 `0.8b/2b/4b/9b/122b-a10b`；预编译 `.hmm` 可通过 `get_model.py --type hmm` 下载 | **首选下一档**；比当前0.6B大约3.3×，8GB主机有机会，需实测峰值内存 |
| **Qwen3.5-4B** | 多模态 VLM / 4B 级 | 同上；有 prefill/decode + visual HMM | **第二选择**；质量更高，8GB主机偏紧、速度更慢，需实测 |
| **Qwen3.5-9B** | 多模态 VLM / 9B 级 | 同上；官方示例支持，第三方 LQ50 文档称加载峰值>8GB、8GB主机需 swap | 可尝试但**不当作8GB无swap稳跑目标**；可能需临时 swap/关桌面，不适合直接进 ClawMate 默认 |
| Qwen3.5-122B-A10B | MoE / 122B总参数、10B激活 | 示例支持；量化需要 ≥80GB GPU 显存（至少制作阶段） | 本板单卡/8GB不现实，跳过 |

### 7.2 其他多模态/文本模型（至少比0.8B大或不同家族）

| 模型 | 官方示例版本 | 大小/要求 | 评价 |
| --- | --- | --- | --- |
| **MiniCPM-V 4.7** | v1.6.0 | `1b`（单卡12GB可运行）或 **`35b-a3b`（单卡24GB可运行）**；35B为MoE，官方未给host内存要求 | 若卡是24GB且host内存够，35B-A3B是“更大”选项；否则先用1B（不比0.8B大多少） |
| **MiniCPM-V 4.6** | v1.5.0/v1.6.0 | **1.3B**；官方写**单卡12GB可运行**；自量化需GPU≥24GB、编译host内存≥128GB | 比0.8B略大、另一个多模态家族；但需12GB卡。预编译HMM可直接下载，不必自己编译 |
| **Gemma 4** | v1.5.0/v1.6.0 | E2B / E4B / 26B-A4B / 31B（图文；E2B/E4B含音频）；E4B≈4B级 | 同档替代品，E4B可尝试；26B-A4B/31B需更大卡/内存，8GB单卡不建议先试 |
| **MiniCPM-V 4.5** | v1.5.0/v1.6.0 | W4A8，视觉VL；具体参数量/设备要求在目录README | 可作第二备选，优先4.6/4.7的预编译包 |
| **Xing4.0-29B-A4B** | v1.6.0 | 文本MoE，**单设备双核**；官方称实际显存取决于上下文/布局，未给最低显存/内存 | 若卡内存≥24GB且host内存足，可能是“文本大模型”选项；8GB单卡需先实测，暂不优先 |
| **Qwen-AgentWorld-35B-A3B** | v1.5.0/v1.6.0 | 文本 MoE 35B-A3B；有预编译HMM下载；GET/资源要求未给最低设备内存 | 面向Agent，但35B总参数+host限制，本板先验证2B/4B后再看；可能需更大卡 |
| **Ornith 1.0-35B-A3B** | v1.5.0/v1.6.0 | 图文 VLM，35B-A3B；W4A8；未给显存最低值 | 同上，大模型候选但不适合作为8GB单卡第一站 |
| **Qwen3.8-Flash-Next**（`models/vlm/qwen4`） | v1.6.0 | 多模态；默认 **4 个 XH2 设备 ×2核**、256K ctx | 需要多卡，本板1个XH2设备不可行 |
| **DeepSeek-V4-Flash-0731** | v1.6.0 | 284B总参数/13B激活；**四芯 XH2** | 需要4张XH2；本板1张，不可行 |
| **Laguna-S-2.1 118B-A8B** | v1.5.0/v1.6.0 | 需要 M50 **48GB×2 或24GB×4**；量化/编译要求极高 | 单卡不可行 |
| **Ling 3.0 Flash 124B-A5.1B** | v1.6.0 | 官方默认**4芯XH2**、每芯2核 | 单卡不可行 |
| DeepSeek-R1-Qwen3-8B / Qwen3 / Qwen2.5 / Qwen3-30B-A3B | 旧分支支持（根README标注最后支持 v1.3/v1.4.0） | 已不在 v1.5/v1.6 的 `models/llm` 目录；需对应旧runtime/工具链 | 不建议倒腾旧版；Qwen3.5-9B 可替代 |

### 7.3 对当前 8GB 主机的现实排序

0. **先确认 XH2 卡实际容量**（`hm_smi -a`/厂商工具或资产记录；本次 `get_devices` 只报 1 张卡，不报容量）。M50 单芯典型有12–48GB内存规格；只有确认容量后才能判断12GB/24GB卡的模型。
1. **Qwen3.5-2B**（同家族下一档，风险最低）
2. **Qwen3.5-4B**（质量升级，需测内存/速度）
3. **Gemma4-E4B / MiniCPM-V4.6-1.3B / MiniCPM-V4.7-1B**（跨家族、尺寸相近；若想换风格）
4. 若卡≥24GB且host内存足够：**MiniCPM-V4.7-35B-A3B / Xing4.0-29B-A4B / Qwen-AgentWorld-35B-A3B** 值得评估；8GB主机可能需swap/高内存，风险高
5. **Qwen3.5-9B** 仅在允许 swap、能接受慢速/可能OOM时试；不用于默认
6. **不试**：122B-A10B、118B-A8B、124B-A5.1B、284B-A13B、Qwen3.8-Flash-Next（本板单卡/8GB不满足官方配置）

关键提醒：这些都是“官方示例列出/第三方资料”，**还没有在当前离线板卡上实测**；当前板仍缺模型文件与完整示例工程。另一个大坑是 runtime/模型版本对应（EdgeInference 旧实验用1.5.0，板载TCIMv2.5.0，而最新示例已到v1.6.0），请先匹配版本再下载大模型避免白传几十GB。
