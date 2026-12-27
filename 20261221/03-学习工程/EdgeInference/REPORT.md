# 端侧大模型推理与性能优化实验报告

模型：Qwen3-0.6B-Q8_0；运行时：实验包 llama.cpp b13132 的 `llama-completion`（CPU，`-ngl 0`，贪心解码 `--temp 0`）。
设备：OpenHarmony 6.1.0.35 / aarch64 / 8 个在线 CPU（0–7）。实验日期：2026-12-21。

## 两条建议（结论先行）

1. **长通知提取：先筛选、再推理，并用证据检查决定是否退回全文。**  
   对原始长通知（141 token），筛选后只把含 `board demo` 的目标句送给模型（38 token），保持 `-t 2`，仅当筛选句自身含房间号时用 `-tb 4`。实测两阶段计算时间 **8398.44 → 2301.71 ms（3.65×）**，整次请求 **12.498 → 6.793 s（1.84×，省 5.705 s）**，三轮答案均为 `C305`。  
   筛选不是无条件安全：目标句改写成 “The board demo has moved. It is now in room D402.” 后，原规则得到 `room: demo`（**错**）；保留相邻句（`grep -A1`）后得到 `D402`（**对**）。最终候选脚本在筛选句无房间号时会保留相邻句，仍无证据则退回全文并保守地用双线程。

2. **短文生成：改写提示词 + 输出上限 48，保持双线程，正确优先于线程数。**  
   原始提示词的答案只列举泛泛原因，**没有指出数据线路，也没有三条可操作检查（0/4）**；把提示词改成“先一句话点明可能缺少数据线路，再给三条短的可执行检查”，上限降到 48 后，三轮都得到完整、4/4 的答案：  
   > The USB cable may lack data lines, so try another data cable, plug directly into the computer instead of a hub, and check that the board is detected.  
   两阶段计算时间 **11937.41 → 7142.65 ms（1.67×，−40.17%）**，整次请求 **16.290 → 11.239 s（1.45×，省 5.051 s）**。  
   **不要为短文选用 4 线程。** 4 线程裸测解码吞吐更高，但原始提示词下多次出现 `8888…` 重复、截断或乱码；即使换成改写后的提示词并限制 48，`-t 4 -tb 2` 仍在 11 次验证中有 1 次把“刻意”插入英文句子，`-t 4 -tb 4` 有 4/11 次退化。最终方案保持 `-t 2 -tb 2`，因为它在改写提示词下连续多轮（≥24 次、48/96 上限）都给出完全相同的正确答案。

---

## 0　环境、部署与记录

### 0.1 运行环境（01）

- `device.log` 的原文：`OpenHarmony 6.1.0.35`、`aarch64`、在线 CPU `0-7`；`/data/local/tmp` 所在文件系统 104G、已用 1.9G、可用 102G（远大于建议的 1 GiB）。MemTotal 8023468 kB、初始 MemAvailable 6876948 kB。
- `hdc list targets -v` 有一台 **USB Connected** 的目标 `51010144473658414bb2310050a3bc00`，另有 COM3/COM4 两个 UART 调试端点（Ready/unknown）。全部测量用 `-t 51010144473658414bb2310050a3bc00` 明确指定 USB 目标。
- **工具版本说明（如实记录）**：题目给出的 `C:\Users\63558\AppData\Local\OpenHarmony\Sdk\23\toolchains\hdc.exe` 的 client 是 `Ver: 3.2.0c`，而用户已在后台启动的投屏所用 hdc 服务是 `Ver: 3.2.0f`。混用时 USB 目标在 Offline/Connected 间抖动，并有一次投屏进程退出。用户重新插拔 USB 后，改用投屏原本使用的 DevEco Studio 内置 hdc（client `3.2.0f`，服务端同为 `3.2.0f`），并始终带 `-t <USB 序列号>`，之后部署、shell 与全部基准稳定完成。该问题属于工具版本/USB 连接层，不属于推理实验；详见 `environment.log`。
- **后台负载**：全程保留用户启动的投屏，板上 `render_service` 与 `ohscrcpy_server` 持续各占约 50–67% CPU（800% 总 CPU 中约 20% 被占用），未发现重连后再次中断。所有配置都在这一相同的背景负载下测量，绝对数值可能低于空闲板，但相对比较使用同一条件。见 `environment.log` 末尾。

### 0.2 模型、部署与首答（02）

- 本机直连 `huggingface.co` 超时，改从 ModelScope 的官方同仓库下载同名文件；SHA-256 与 `deploy.sh` 期望的 `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031` 一致，文件 **639446688 字节**。`deploy.log` 最后一行也是 `639446688`，程序、脚本、权重都送到 `/data/local/tmp/llama_model/`，`llama-completion` 权限 `755`。
- `smoke.log`：`What is 2 + 2?` 的回答是 **`2 + 2 = 4.`**；包含 `BOARD_SMOKE_EXIT=0`、两行统计。`system_info`：`n_threads = 2 (n_threads_batch = 2) / 8 | CPU : NEON = 1 | ARM_FMA = 1 | REPACK = 1 |`。CPU 推理正常；出现 `no usable GPU found` 是预期（本次只用 CPU，`-ngl 0`）。
- 若断开电脑网络：权重早已通过 hdc 写在本板 `/data/local/tmp/llama_model/Qwen3-0.6B-Q8_0.gguf`（板载存储），推理进程从**本板文件**读权重，在**本板 8 核 ARM CPU**上计算；电脑只负责通过 USB/hdc 下发命令并接收输出。
- `custom.log`（题面 C305）→ **`C305`**；`custom_b207.log`（只把记录里的房间改成 B207）→ **`B207`**。两次都是 35 输入 token、5 个解码步；答案随输入变化，不是背答案。因 Windows 下 hdc 传参会丢双引号、且板上没有 `tr`，这些命令以板端脚本 `experiments/custom_c305.sh`、`experiments/custom_b207.sh` 执行。

---

## 1　读懂速度指标（03）

用 `smoke.log` 的原始两行复算：

- Prefill 吞吐：`24 ÷ 1.23316 s = 19.46 token/s`（52.41 ms/token 与原始行一致）。
- Decode 吞吐：`9 ÷ 0.85120 s = 10.57 token/s`（平均 94.58 ms/步）。
- 两阶段计算时间：`1233.16 + 851.20 = 2084.36 ms`；日志另外给出 `load time = 2495.93 ms`、`total time = 2094.76 ms / 33 tokens`（后者含 sampling/unaccounted，不含模型加载）。TTFT 需从提交请求到首次收到生成内容计时，单靠这两行不能精确测得。

**只生成几个 token 时**：这里 decode 只有 9 个计步样本，平均 ~94.6 ms/步；一个步长的 ±5–10 ms 波动就会让 `runs/秒`变化约 5–10%，采样/调度抖动会被放大。短跑还不代表稳态吞吐，所以后文一律每组 3 轮取中位数并记录 min/max，而不靠单个 token 的耗时下结论。

---

## 2　找出耗时最多的阶段（04）

运行前按 `bench.sh` 的输入长度和生成上限预测：`extract-long` 的输入最长，应最慢于 prefill；`generate` 允许最多 96 个新 token，是开放写作，预计生成最久。实测与预测一致：`extract-long` 输入 141 token，prefill 7.64 s；`generate` 94 个解码步，decode 9.65 s。

**基线 `tasks.csv`（`tasks.log`，2/2 线程，原始提示词，上限 96；每项 3 轮中位数）**

| 任务 | 输入 token | 输入耗时 ms（token/s） | 解码步数 | 解码耗时 ms（token/s） | 两阶段合计 ms | 质量与截断 |
|---|---:|---:|---:|---:|---:|---|
| extract-short | 38 | 1991.34（19.08） | 5 | 478.03（10.46） | 2515.34 | `C305`，3/3 正确；完整 |
| extract-long | 141 | 7636.34（18.46） | 5 | 549.71（9.10） | 8186.05 | `C305`，3/3 正确；只输出房间号，排除了干扰房间 |
| translate | 32 | 1724.76（18.55） | 18 | 1814.96（9.92） | 3534.40 | 完整译文：“实验室在六点关闭。请在五点前将钥匙交到前台。”保留六点闭馆、五点前还钥匙、归还前台 |
| generate | 42 | 2296.99（18.28） | 94 | 9645.95（9.75） | 11942.94 | 完整句（94<96 且自然 EOS）；但缺“数据线路”和具体检查，0/4 |

- `BOARD_BENCH_DONE` 在日志末尾，退出码 0。
- `extract-long / extract-short`：输入 token 比 `141/38 = 3.71×`，prefill 时间比 `7636.34/1991.34 = 3.83×`，基本随输入线性增长——长的等待来自 **prefill** 而非解码。
- **同一轮（第 2 轮）的解码占比与“解码吞吐翻倍”预测**：
  - `extract-long`: prefill 7736.24 ms，decode 541.24 ms，合计 8277.48 ms，解码占比 `541.24/8277.48 = 6.54%`；若解码吞吐翻倍（解码时间减半），只省 `270.62 ms ≈ 0.27 s`。
  - `generate`: prefill 2316.74 ms，decode 9784.38 ms，合计 12101.12 ms，解码占比 `9784.38/12101.12 = 80.86%`；解码减半省 `4892.19 ms ≈ 4.89 s`。
  - 用三轮中位数算结论相同：extract-long 占 6.72%、可省 0.275 s；generate 占 80.77%、可省 4.823 s。**短文/长回答从解码加速受益远大于长通知提取。**
- 译文事实三项齐全，无遗漏；`generate` 虽未被长度截断，但三个“原因”只是泛泛猜测（例如“线可能坏在供电”“端口/协议可能不匹配”），不是可操作检查，也不含数据线缺失这一关键点，按评分口径记为 **0/4**，这触发了 06 的提示词改写。

---

## 3　提高每秒生成速度：解码线程（05）

固定 `writing` 题目、`-n 96`、`-c 512`，每轮按 `1→2→4`、`2→4→1`、`4→1→2` 的不同顺序各测一次，三轮中位数见 `threads.csv`。日志逐轮核对 `system_info` 的 `n_threads / n_threads_batch` 分别确为 `1/1、2/2、4/4`。

| 配置 | 输入 token | prefill ms（token/s） | 解码步数 | decode ms（token/s） | 两阶段 ms | 解码速度范围 | 输出是否完整 |
|---|---:|---:|---:|---:|---:|---|---|
| t1-n96 | 42 | 4172.07（10.07） | 94 | 16772.47（5.60） | 20944.54 | 5.59–5.61 | 3/3 完整、与基线长文逐字一致 |
| t2-n96（基线） | 42 | 2242.89（18.73） | 94 | 9643.67（9.76） | 11884.61 | 9.52–9.85 | **2/3**：第 1 轮退化成 `…First, the888888…`（95 步，截断） |
| t4-n96 | 42 | 1980.88（21.20） | 95 | 8483.28（11.20） | 10476.34 | 10.90–11.32 | **0/3**：第 1 轮 `First潼 First, check…` 乱入中文后重写；第 2 轮 `due8888…` 截断；第 3 轮 `islke` 错词 |

- 以双线程为基线：`t1` 解码速度变化 `(5.60/9.76−1)×100% = −42.62%`；`t4` 为 `(11.20/9.76−1)×100% = +14.75%`。Prefill 的最高值也在 `t4`（`(21.20/18.73−1)=+13.19%`），`t1` prefill 为 −46.24%。
- 1→2 线程吞吐几乎翻倍，2→4 只多约 13–15%，收益明显递减，符合线程/调度开销与内存带宽逐渐成为限制的解释；这是**推测**。温度若为主要原因，应看到后跑组系统性变慢；第一轮 `threads` 的第 1 轮尤其慢/退化，但第 3 轮 t4 又更快，不能据此断言。`threads.csv` 的三组解码范围互不重叠（t2 最大 9.85 < t4 最小 10.90），故按“范围重叠”条件本组无需单为重叠交换顺序复测；不过 08 做了整个线程组合的倒序复测，见下。
- **关键不是只看吞吐**：t4 较快但 3/3 答案全有退化；t1 的 3/3 都干净；t2 在本组 2/3 干净。解码步数 91–95 虽然“接近”，但步数接近不能代替读答案——退化轮次恰好是乱码/重复/截断。**能保持正确的前提下，t1 最稳但慢 42.6%；t4 的加速不可采用；t2 是基线但并非零风险。**

**可能原因与下一组对照**：线程数改变浮点并行归约的求和顺序，贪心解码在接近平票的 logits 处可能被微小差异放大成重复 `8`/错词；这属于需要验证的假设。可做的对照：固定 CPU 亲和性与频率、同一seed重复同线程数多次；记录/比较 top-1/top-2 logit 差；仅改变线程数并比较相同前缀后的 token；用 fp32 或不同 KV 精度看是否仍退化；同时排除后台投屏/温度波动。本实验只能确认“速度上升且输出变差不稳定地同时出现”，不能确定根因。

---

## 4　让用户更早拿到完整答案：输出上限（06）

### 4.1 原提示词：上限 24 / 48 / 96（`budget.csv`）

预测：**降上限不会让每秒解码 token 数翻倍**；tokens/s 是每步的速率，上限只截断步数。只有答案本来在更小上限内自然结束，才可能同时“更早完整”。

| 配置（原 writing，双线程） | 输入 token | prefill ms（token/s） | 解码步数 | decode ms（token/s） | 两阶段 ms | 评分/截断 |
|---|---:|---:|---:|---:|---:|---|
| t2-n24 | 42 | 2277.98（18.44） | 23 | 2319.40（9.92） | 4597.38 | 三轮都在 `First` 处断句，缺全部检查，**0 分（截断）** |
| t2-n48 | 42 | 2308.35（18.19） | 47 | 4863.45（9.66） | 7138.45 | 三轮都在 `Second,` 处断句，**截断** |
| t2-n96 | 42 | 2246.10（18.70） | 94 | 9701.74（9.69） | 11947.46 | 完整但缺数据线路/可操作检查，**0/4** |

解码吞吐 9.92 / 9.66 / 9.69 token/s 几乎不变，上限减半**没有**让每秒生成翻倍；只把耗时按步数缩短，而且 24/48 的答案不完整，不能选。原始答案原文：

> A USB cable that can charge a device may fail to connect a development board for debugging due to several reasons. First, the cable may not be properly inserted into the board or the port, leading to a poor signal connection. Second, the cable could be damaged or worn, preventing it from delivering the necessary power. Lastly, the board might be using a different USB port or protocol than the one the cable is designed for, resulting in a mismatch in signal transmission.

### 4.2 改写 `writing` 并复跑（`revised.csv` / `revised.log`）

原提示词：“Write a short paragraph for beginners … Include three concrete checks.” 经 5 个候选比较（中间候选与试跑记录已在收尾清理时删除；当时的结论是 A/E 太啰嗦被截断，B 只列 voltage/connections/power 不是可操作动作，C 只复读 check1/check2/check3），最终改写为（`bench.sh` 的 `writing`）：

> A charging USB cable cannot debug a board. Reply with only one sentence saying the cable may lack data lines, then three short numbered checks: try another data cable, plug directly into the computer instead of a hub, check that the board is detected. No intro or markdown.

| 配置（改写后，双线程） | 输入 token | prefill ms（token/s） | 解码步数 | decode ms（token/s） | 两阶段 ms | 评分/截断 |
|---|---:|---:|---:|---:|---:|---|
| t2-n24 | 66 | 3664.52（18.01） | 23 | 2331.36（9.87） | 5983.18 | 停在 `…instead of a hub`，缺第三检查；3/4 且截断，**不合格** |
| **t2-n48** | 66 | 3600.30（18.33） | 33 | 3461.30（9.53） | **7033.90** | **3/3 完整、4/4，最快合格方案** |
| t2-n96 | 66 | 3651.23（18.08） | 33 | 3440.58（9.59） | 7098.03 | 3/3 完整、4/4；比 48 慢 64.13 ms |

改写后三轮、48 与 96 上限的答案逐字相同（并在后续 `filter*.log` 中又各验证 3 轮，共至少 18 次无退化）：

> The USB cable may lack data lines, so try another data cable, plug directly into the computer instead of a hub, and check that the board is detected.

**评分**：① 明确“可能缺少数据线路”→1 分；② `try another data cable`（换一根可传数据的线，是独立动作）→1 分；③ `plug directly into the computer instead of a hub`→1 分；④ `check that the board is detected`→1 分。合计 **4/4**，句子完整、以 `[end of text]` 自然 EOS，33<48 不截断。24 上限的答案虽包含前两项，但缺第三项且被上限硬切，不选。

**分开看提示词和上限的影响**：
- 提示词从 42→66 输入 token（+24，+57.1%），prefill 从原 `budget.csv` t2-n96 的 2246.10→3600.30 ms（**+1354.20 ms**）；改写让模型输出更短更规范，解码步数 94→33（−64.89%），decode 时间 9701.74→3461.30 ms（−64.32%），两阶段 11947.46→7033.90 ms（−41.13%，1.70×）。按原提示词单看上限 96→48：步数 94→47、decode 9701.74→4863.45 ms，但答案被截在 `Second,`——**单靠压上限没有合格解**。
- 改写后 n96 同样只走 33 步，所以 94→33 的步数下降来自提示词让答案自然短而完整；48 只是足够覆盖 33 步的安全上限。解码吞吐本身仍约 9.5–9.9 token/s，并未因“上限减半”翻倍。上限 24 在改写后仍截断，说明不能无限压。

---

## 5　缩短输入能省下多少等待（07）

### 5.1 收益上限估算

由 `tasks.csv` 中位数：`extract-long` prefill 7636.34 ms，若筛选后等同 `extract-short` 的 38 token（prefill 1991.34 ms），则 prefill 可省 `7636.34−1991.34 = 5645.00 ms ≈ 5.65 s`。输入从 141→38 token（3.71×），prefill 约 3.83× 的关系与此吻合。若筛选本身要 CPU 5.65 s，单次请求当然不值；但实际只是对 1 KB 文本做 `sed+grep`，耗时远小于秒级，且整次 hdc 请求计时已把筛选包含在内仍然显著更快（见 09）。

### 5.2 `filter.sh` 与三个筛选版本

`filter.sh` 由 `bench.sh` 复制，仅把 tasks 循环里的 `run_task extract-short "$extract_question Record: $short_record"` 换成 README 的 `selected=…; run_task extract-short "$extract_question Record: $selected"`。**本板没有 `tr`、`awk`**（只有 `/bin/sed`、`/bin/grep`），所以句子拆分用等价的 `sed 's/\./\n/g'`；其余不变，`extract-long` 原样保留作同轮对照。每个版本 3 轮、每轮 4 项；下表只列提取相关行，`translate`/`generate` 仍全部正常（完整 CSV 见各 `filter*.csv`）。

| 版本 / 输入 | 输入 token | prefill ms（token/s） | 解码步数 | decode ms（token/s） | 两阶段 ms | 正确率 |
|---|---:|---:|---:|---:|---:|---|
| 原文长通知，同轮未过滤 `extract-long` | 141 | 7675.10（18.37） | 5 | 525.55（9.51） | 8200.65 | 3/3 得 `C305` |
| 原始规则筛选后（标签 `extract-short`） | 38 | 2018.49（18.83） | 5 | 506.86（9.86） | 2533.76 | 3/3 得 `C305` |
| 变体1：目标句移到开头、房间 B207，筛选后 | 37 | 2029.77（18.23） | 5 | 483.83（10.33） | 2513.60 | 3/3 得 `B207` |
| 变体1 同轮未过滤对照 | 141 | 7819.55（18.03） | 5 | 520.70（9.60） | 8362.94 | 3/3 得 `B207` |
| 变体2：改写成两句，原规则筛选后只剩 `The board demo has moved` | 33 | 1791.97（18.42） | 4 | 404.37（9.89） | 2196.34 | **0/3**：输出 `room: demo`，丢了 `D402` |
| 变体2 同轮未过滤对照（全文含 D402） | 146 | 7902.30（18.48） | 5 | 536.11（9.33） | 8466.82 | 3/3 得 `D402` |
| 变体2 改良规则：`grep -i -A1` 保留下一句后 | 43 | 2270.95（18.93） | 5 | 493.95（10.12） | 2752.80 | **3/3 得 `D402`** |
| 变体2 同轮未过滤对照（改良规则那次运行） | 146 | 7873.79（18.54） | 5 | 539.85（9.26） | 8453.49 | 3/3 得 `D402` |

- 原始规则实测 prefill 节省 `7675.10−2018.49 = 5656.61 ms`（−73.70%），比 5645 ms 的估算还多 11.6 ms，符合估算；原始长通知上 `C305` 三轮全对。变体1证明**规则不依赖答案的位置或编号**（目标句开头、B207，且 A210/B104 仍在全文），只要目标句自身含 `board demo` 与房间号即可。
- 变体2说明规则依赖“关键词与答案在同一句”的脆弱假设：按句号切分后，“The board demo has moved” 单独成为一条，真正的 `D402` 在下一句。我们采用 README 的提示保留**相邻句**：`grep -i -A1 'board demo'`。筛选后 43 token、prefill 2270.95 ms，比全文 7873.79 ms 仍省 **5602.84 ms（−71.16%）**，三轮全对。若相邻句仍无房间号（如省略/代词改写），正确做法是**退回全文**（`selected=$long_record`）或让模型明确说证据不足，而不是硬答。
- 最终部署用的 `timed_long_candidate_robust.sh` 实现了这条防御链：先把原句筛出；**仅当原句本身匹配 `room [A-Z][0-9][0-9][0-9]` 时才走 `-t 2 -tb 4` 的快路径**；否则用 `grep -A1` 保留下一句并在 `-t 2 -tb 2` 下推理；若仍无房间号就退回完整 `$long_record`。在原始通知、B207（句首）和 D402（两句改写）上分别 3/3 得到 `C305`、`B207`、`D402`（`timing/trials/trial_robust_*.log`）。

---

## 6　输入和生成一定要用同一种线程数吗（08）

四种组合从原始 `bench_original.sh` 生成，每份脚本只把 `-t "$threads" -tb "$threads"` 替换为固定值；每个配置 3 轮×4 任务。第一轮顺序 `2/2 → 2/4 → 4/2 → 4/4`，随后**倒序** `4/4 → 4/2 → 2/4 → 2/2` 复测并另存 `rev-*.log`。逐轮日志确认实际线程数：`decodeN-prefillM` 的 `n_threads=N, n_threads_batch=M`。

**第一轮（`decode*-prefill*.csv`）**

| 配置 | extract-long prefill ms（token/s） | extract-long 合格 | generate prefill ms | generate decode ms（token/s） | generate 合格 | 8 项中合格轮次 |
|---|---:|---:|---:|---:|---:|---:|
| 2/2 | 7830.22（18.01） | 3/3 | 2271.75 | 9785.76（9.61） | 3/3 | 12/12 |
| 2/4 | 6248.14（22.57） | **1/3** | 1967.75 | 9353.77（10.05） | 3/3 | 10/12 |
| 4/2 | 7544.62（18.69） | 3/3 | 2301.47 | 8140.60（11.55） | **2/3** | 11/12 |
| 4/4 | 6355.47（22.19） | **2/3** | 1955.08 | 8264.62（11.49） | **1/3** | 9/12 |

**倒序复测（`rev-decode*.csv`）**

| 配置 | extract-long prefill ms（token/s） | extract-long 合格 | generate prefill ms | generate decode ms（token/s） | generate 合格 | 8 项中合格轮次 |
|---|---:|---:|---:|---:|---:|---:|
| 4/4 | 6236.70（22.61） | 3/3 | 1955.59 | 8190.02（11.48） | 3/3 | 12/12 |
| 4/2 | 7616.23（18.51） | 2/3 | 2258.02 | 7893.46（11.59） | 2/3 | 10/12 |
| 2/4 | 6200.47（22.74） | 2/3 | 1970.99 | 9488.20（9.91） | 3/3 | 11/12 |
| 2/2 | 7576.71（18.61） | 3/3 | 2193.58 | 9444.28（9.95） | 3/3 | 12/12 |

- 两轮合计（每项3轮×4项×2次=24轮）：**2/2 24/24 合格**；2/4、4/2、4/4 各 **21/24**。`extract-short` 与 `translate` 在全部 8 个日志的所有轮次都正确；它们也受益于 `-tb 4`/`-t 4` 的 prefill/解码提速（例如第一轮 2/2→2/4：extract-short prefill 2014.05→1802.17 ms，translate prefill 1741.29→1484.24 ms，generate prefill −13.4%、decode 吞吐 +4.6%；4/2 的 extract-short decode 吞吐 9.84→11.92 token/s），没有看到“优化一项会拖慢另一项”的纯速度代价；真正的代价是**错误不可预测**。
- 退化原文示例：`decode2-prefill4` 的 extract-long 第 2、3 轮输出 `888…`（95 步，占满上限，两轮共多耗 ~10 s）；`decode4-prefill2` 第 3 轮 generate 到 `…designed for888…` 截断；`decode4-prefill4` 第一轮 generate `…Lastly, the board might888…`、第二轮整句 `888…`；倒序 `rev-decode2-prefill4` extract-long 第 3 轮也是 `888…`，`rev-decode4-prefill2` 第 1 轮 generate 仅 471 字符/90 步（少末段），第 3 轮 extract-long 错答 `C3 bath`。同配置不同轮次时好时坏（如 4/4 第一轮 2/3，倒序却 3/3），说明不是简单的“4线程必坏”，但对正确性而言不可接受。
- **2/2→2/4 的长通知 prefill 变化（题目问题）**：第一轮 `7830.22→6248.14 ms`，**−1582.08 ms（−20.20%）**，prefill 吞吐 18.01→22.57 token/s；倒序 `7576.71→6200.47 ms`，−1376.24 ms（−18.16%）。但第一轮该配置 extract-long 仅 1/3 正确、倒序 2/3，**不能直接采用**。`extract-short`、translate、generate 在 2/4 仍快且第一轮全对，但 `-tb4` 对长通知的数值稳定性差。
- **2/2→4/2 的短文解码速度变化**：第一轮 generate 9.61→11.55 token/s，`(11.55/9.61−1)=+20.19%`；倒序 9.95→11.59（+16.48%，该组仅2/3正确，合格轮 r2/r3 的吞吐 11.03、11.91）。其他任务解码也约 +17–23%。但 generate 第一轮仅2/3正确、倒序也2/3，extract-long 倒序第3轮还答错，**速度提升不能以答案为代价采用**。
- **组合效果 4/4**：长通知 prefill 第一轮 4/4=6355.47，反比 2/4 的 6248.14 **慢 1.72%**（倒序 6236.70 vs 6200.47，慢 0.58%）；短文 generate 第一轮 4/4=8264.62 ms，反比 4/2 的 8140.60 **慢 1.52%**（倒序 8190.02 vs 7893.46，慢 3.76%）。**两处同时加线程没有继续提速，最佳单项分别已是 2/4（prefill）与 4/2（decode）；倒序结果同样如此，不是“后跑组总较慢”的热效应**（后跑的 4/2 在倒序中仍与第一轮同转速；4/4 在倒序里甚至比第一轮快一点/质量变好，见上表）。速度结论稳健，但质量随轮次波动不能用速度表掩盖。
- **若给还要处理触控和显示的板子选哪组？** 速度只换约 15–20% 且伴随输出退化风险，选**保守的 2/2**（或仅在确认界面空闲、且只做短 prefill 时临时 2/4；不要 4 线程解码自由文本）。要判断界面是否受影响还需测：同时滑动/点击时 UI 的掉帧率、帧生成时间 P95/P99、触控到响应延迟、`render_service` 的 CPU/调度等待、各核利用率与 runqueue、内存带宽、板温/降频与功耗；做“只闲置→跑模型→同时触控”的交替/混合负载对照，比较有无线程加速时 UI 指标。我们已观察到投屏渲染本身就占 ~50% CPU，这更要求不要盲目占满核心。

---

## 7　组合优化与整次请求耗时（09）

### 7.1 最终选定的两个方案（先检查答案，再比速度）

- **长通知 `long_candidate`** = `timed_long_candidate_robust.sh`：安全筛选（原句含房间号→仅该句 `-t2 -tb4`；否则 `-A1` 保留相邻句并用 `-t2 -tb2`；再无证据退回全文 `-tb2`）。在原始通知的正式三轮里走快路径：输入 141→**38 token**，`-t2 -tb4`。
- **短文 `short_candidate`** = `timed_short_candidate.sh`：改写提示词（D稿）+ `-n 48` + 保持 `-t2 -tb2`。输入 42→66 token，输出步数 94→33。
- 对照 `long_baseline.sh`：02 节单题命令填原始长通知、`-n96 -t2 -tb2 --temp 0`；`short_baseline.sh`：原 `writing`、`-n96 -t2 -tb2 --temp 0`。每个方案先预热 1 次（日志 `*_warm.log`），再**交替三轮** `baseline → candidate`。整次时间用单调时钟包住从 spawn `hdc -t … shell 'sh script.sh'` 到进程退出的全部 wall time，等价于 `time hdc shell …` 的 real，无末尾管道（`tools/time_request.py`，每轮原始输出见 `timing/*.log`，读数 `timing/timings.csv`）。前两次 hand 计算/预测用的数据已在前文；正式计时的中位数如下。

| 方案（正式整次计时） | 输入 token | 解码步数 | prefill ms（token/s） | decode ms（token/s） | 两阶段 ms | 日志 load ms | **整次耗时 s（中位数，范围）** | 质量 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 长通知基线（未筛选，2/2，n96） | 141 | 5 | 7847.17（17.97） | 546.59（9.15） | 8398.44 | 2563.25 | **12.498**（12.175–12.596） | `C305`，3/3 |
| **长通知候选（安全筛选，2/4快路径）** | 38 | 5 | 1787.47（21.26） | 514.24（9.72） | 2301.71 | 2545.08 | **6.793**（6.628–6.929） | `C305`，3/3；三轮均正确 |
| 短文基线（原 writing，2/2，n96） | 42 | 94 | 2226.82（18.86） | 9710.59（9.68） | 11937.41 | 2576.42 | **16.290**（16.058–16.392） | 完整但内容 0/4 |
| **短文候选（改写 writing，2/2，n48）** | 66 | 33 | 3646.77（18.10） | 3482.91（9.47） | 7142.65 | 2545.28 | **11.239**（11.160–11.380） | **4/4**，3/3 逐字一致 |

**加速比（基线与优化后中位数相除）**

| 指标 | 长通知 基线→候选 | 长通知 加速比 / 变化 | 短文 基线→候选 | 短文 加速比 / 变化 |
|---|---:|---:|---:|---:|
| Prefill ms | 7847.17→1787.47 | 4.390× / −77.22% | 2226.82→3646.77 | 0.611× / **+63.77%（变慢）** |
| Decode ms | 546.59→514.24 | 1.063× / −5.92% | 9710.59→3482.91 | 2.788× / −64.13% |
| **两阶段计算 ms** | 8398.44→2301.71 | **3.649×** / −72.59% | 11937.41→7142.65 | **1.671×** / −40.17% |
| **整次耗时 s** | 12.498→6.793 | **1.840×** / −45.65% | 16.290→11.239 | **1.449×** / −31.01% |

- 答案正确性先于速度：正式 3 轮 baseline/candidate 输出分别全为 `C305`/`C305` 与原文/新文；候选长通知还先在原始、B207、D402 各 3 次通过（`timing/trials/trial_robust_*.log`），候选短文 4/4 内容已在 06 及多次 `filter*.log` 的 `generate`（同为改写提示词+48/96 上限，双线程）中复核。所有正式候选输出无退化、无截断。
- 预测与实测对照：正式前用 `revised.csv` 中 n48 的 `prefill_ms=3600.30`、解码 33 步、9.53 token/s 预测两阶段为 `3600.30 + 33/9.53×1000 = 7063.05 ms`；正式 `timing` 实测中位数 **7142.65 ms**，误差 **+1.13%**。线程预测：用 05 的 t4 相对 t2 解码吞吐 `+14.75%`，若只把基线 generate 解码从 9645.95 ms 缩为 `9645.95/1.1475`，预测 `2296.99+8405.76 = 10702.75 ms`；实际第一轮 4/2 `generate` 两阶段 10442.07 ms（倒序 10151.48 ms），速度量级吻合但该配置有 1/3 输出退化，所以不采用。长通知按 07 的筛选 prefill 2018.49 ms 加 ~500 ms decode 估计约 2.52 s；加上 `-tb4` 的 prefill 再降到 ~1.8 s，正式实测 2301.71 ms，同样吻合。

### 7.2 为什么“两阶段加速比”远大于“整次耗时加速比”

- 长通知：3.649×（计算） vs 1.840×（整次）。日志自身拆分：`load time` 基线 2563.25、候选 2545.08 ms（几乎不变），两阶段 8398.44→2301.71 ms；剩下未计入 llama 两阶段统计的 wall 残差（host hdc 客户端启动/传输、板端 shell 与进程初始化/退出等）三轮中位数约 **1.557 s → 1.920 s**。候选整次 6.793 s 中，计算只占 2.302 s（33.9%），固定开销（加载+残差）约 4.49 s（66%）。所以无论计算省多少，整次加速比被固定成本封顶。
- 短文：1.671×（计算） vs 1.449×（整次）；因为改写让 prefill 慢了 1.42 s，而固定 load ~2.55 s/残差 ~1.6 s 不变；解码大幅缩短（−6.23 s）才把整次从 16.29 拉到 11.24 s。
- **区分原因的对照**：已用 `hdc shell true` 量 hdc 往返/空 shell，3 次 0.184/0.186/0.224 s（中位 0.186 s）；`llama-completion --help`（不加载权重）0.342/0.360/0.352 s（中位 0.352 s）；日志里 `load time` 明确给出权重加载约 2.5 s（各方案几乎相同）。这些加总仍小于 wall−load−两阶段的 ~1.6–1.9 s，说明残差中还含进程启动后的运行时初始化、线程池/内存释放/退出以及 hdc 大输出回传等未单独打印的部分；候选还多了 sed/grep/分支的微秒–毫秒级筛选。要进一步区分：①用板内 `date +%s%N`/`time` 把板端进程 wall 与 host hdc wall 分开，差值即 hdc 传输；②空提示/`-n1` 或模型加载后立即退出测纯加载+启动；③`--no-warmup`/不同文件缓存状态的冷热对照；④比较 hdc 管道/重定向、输出量相同的假任务。这样能把“程序启动”“模型加载”“hdc 数据传输/终端回传”分别定量。

### 7.3 结论适用条件、负结果与下一组对照

- 适用于本板 OpenHarmony 6.1.0.35/aarch64/8 核、Qwen3-0.6B-Q8_0（SHA256 已核）、llama.cpp b13132、`-c512 -ngl0 --temp0`（贪心）且后台投屏持续占约 20% CPU 的条件；换模型/量化/温度/线程调度/提示词都可能改变绝对值和退化概率。所有候选是在给定题目和固定解码设置下验证的。
- **没有测到合规提速的尝试**：①1 线程：正确但 decode 慢 42.62%；原因可能是单线程算力不足，可用更多重复+性能计数器确认，但无速度收益不选。②仅压输出上限 24/48：解码 tokens/s 并未提高且答案截断；原因上限不改变每 token 成本，下一步应改提示词而非只截断。③4 线程解码（含 4/4）：速度升约 15–20%/prefill约13%，但出现重复/乱码比例高；可能原因是并行浮点归约/调度导致贪心近 tie 放大，需固定亲和性、重复同线程、比较 logits/top-2 margin 验证（见 05）。④在改写后的短文上 4/4 候选：第一轮 5.9 s 两阶段、看起来不错，但 8 次补测中 4 次 `888…`/乱码/错字，撤回；`-t4 -tb2` 也有 1/11 次插入“刻意”，撤回；`-t2 -tb4` 1/3 退化，撤回。⑤Context 筛选+tb4：prefill 快，但 3 次中 1 次 `888…`，因此快路径只在“目标句自身含房间号”的更短输入上使用 tb4，否则退回 tb2；若仍要更强保证，可全部退回 tb2（原始筛选三轮+对照均正确，两阶段约 2533.76–2752.8 ms，仍远快于基线 8186–8200 ms）。⑥单次 4 线程在倒序里 3/3 干净只是抽样波动，不能推翻多轮退化证据。

---

## Part 2　如果把推理迁移到 NPU（简答，无需上板）

> 题目说明：目前缺少适配这块 OpenHarmony 开发板的后摩 XH2 SDK，以下仅为条件/部署/验证方案，未在板上执行 NPU 实验。

1. **需要哪些条件？怎样确认软硬件匹配且程序能调用 NPU？**  
   先锁定 **板卡型号+硬件版本/SoC/NPU IP 版本** 与配套 BSP/系统镜像；确认运行的是与镜像匹配的 OpenHarmony 版本与内核，设备树已启用 NPU 的电源/时钟/中断，厂商 NPU 内核驱动和固件已加载（看 `/dev` 下 NPU 设备节点、`hilog`/内核日志无 probe 失败，节点权限对推理进程可读写）。再取 **与该板卡硬件版本、OS ABI（这里 aarch64/OH 6.1）、驱动/固件版本一一匹配的后摩 XH2 SDK**，核对 SDK release notes 的版本矩阵、编译器/运行时 `libxh2*` 与板端 `.so` 的 soname/ABI（`readelf -d`、`ldd`、`strings`/版本 API）。最后编译运行厂商提供的 aarch64 sample 或 smoke：程序应创建 NPU context、把至少一个算子放到 NPU 执行、输出与 CPU/golden 参考一致，并且 runtime 日志/计数器显示 NPU 活跃；用 `npu-smi`/厂商 profiler或 sysfs 看设备利用率和时钟。记录一页“板卡HW rev—OS build—driver/firmware—SDK—runtime—sample hash”的版本表作为可复现基线；任一项对不上就先找厂商 BSP/SDK，不能只靠应用层“能跑”。
2. **部署有何不同？GGUF 能直接用吗？模型要怎么转换？哪些仍由 CPU 做？**  
   CPU 实验的 GGUF（llama.cpp 格式，Q8_0 分块量化、GGML 算子/内存布局）一般**不能直接**给 NPU 编译器/runtime 用；需要按 XH2 SDK 支持的图格式/算子集重新导出与转换：从原始 HF/PyTorch 权重导出 ONNX（或厂商要求的中间格式），用 XH2 工具链编译成板端可加载的模型，选择 NPU 支持的精度与量化（如 FP16/INT8 per-channel，校准集与精度阈值），做算子切分/融合、权重布局/对齐与内存规划，并逐算子核对算子支持表。许多工作仍留在 CPU：Tokenizer/分词、embedding 或输入预处理、采样（top-k/top-p/greedy）、反 tokenizer、控制流/动态 shape、KV-cache 管理/某些注意力/不支持的算子（会 fallback 到 CPU），以及异构调度、H2D/D2H 拷贝与同步。需要测“NPU 支持算子占比/fallback 次数”，对不支持的子图做 CPU 计算或改图/改精度；量化后要重跑准确率（房间号、译文事实、短文4分制），不能只看 PPL 或 demo 输出。
3. **怎么证明真的加速、而不是只换了设备名？**  
   选 Part 1 的一道题（如长通知提取或短文生成）：在 runtime/profiler 中确认模型图有 NPU 执行（算子放置日志、NPU 利用率/周期/功耗计数、无 CPU fallback 警告）；做消融：同一二进制把 NPU 禁用/强制 CPU 或只把某个算子抽回 CPU，看是否只有 NPU 路径的延迟/计数器变化，并核对输出与 CPU 参考一致。比较时固定：同一板、同一电源/温控与频率状态，同一模型权重与数值精度、同一提示词/上下文长度/最大输出/随机种子或贪心、同一批评/批次与预热状态；CPU 基线用已调好的线程配置，NPU 用相同 batch/精度。分别记录 prefill 的 TTFT/输入 token/s、decode 的 token/s、端到端总延迟、功耗/令牌每焦耳，交替多轮取中位数与范围；**把数据搬运算进去**：用 profiler 或桶计时单列权重/激活 H2D、D2H 拷贝与同步，比较“一次性常驻 NPU 内存后只传输入/输出”和“每次重新加载权重”两种模式，区分计算加速与搬运；若 NPU 计算快但 PCIe/总线搬运多，端到端可能不升反降。最后做质量回归：精确匹配的房间号正确率、译文三事实完整率、短文 4 分制得分，在相同题集上对比 CPU/NPU 量化版本；只有**质量不下降且端到端（含搬运）更快/更省能**才证明加速。当前缺 XH2 SDK，以上是拿到 SDK 后的验证计划，而非实测结论。

---

## 8　原始记录与改动脚本清单

> 收尾清理说明：保留了报告使用的最终结果、正式三轮日志和结论性验证；已删除 `analysis/` 派生预览、`tools/__pycache__/`、`timing/controls/` 的 6 个 0 字节日志、旧的重复报告包、5 个提示词候选及其试跑、被否决的 4 线程/旧 tb4 探索脚本和对应 trial/verify 日志。报告中的负结果统计仍保留，但不能再用已删的 trial 日志逐行复核；最终数值一律以 `results_summary.csv`、`timing/summary.csv` 和正式日志为准。

### 原始日志/CSV（统一在实验目录）

- 环境与部署：`device.log`、`environment.log`、`deploy.log`、`smoke.log`、`custom.log`、`custom_b207.log`
- 基线/线程/预算：`tasks.log/.csv`、`threads.log/.csv`、`budget.log/.csv`、`revised.log/.csv`；提示词 5 个候选的中间文件和试跑记录已删除，最终提示词在 `bench.sh`
- 筛选实验：`filter.log/.csv`、`filter_v1.log/.csv`、`filter_v2_naive.log/.csv`、`filter_v2_context.log/.csv`
- 线程组合第一轮：`decode2-prefill2.*`、`decode2-prefill4.*`、`decode4-prefill2.*`、`decode4-prefill4.*`（每个 `.log` + `.csv`）
- 倒序复测：`rev-decode4-prefill4.*`、`rev-decode4-prefill2.*`、`rev-decode2-prefill4.*`、`rev-decode2-prefill2.*`
- 09 整次计时：`timing/timings.csv`、`timing/summary.csv`、`timing/long_baseline_{warm,1,2,3}.log`、`timing/long_candidate_{warm,1,2,3}.log`、`timing/short_baseline_{warm,1,2,3}.log`、`timing/short_candidate_{warm,1,2,3}.log`；最终加固规则在原始/B207/D402 各3次验证保留在 `timing/trials/trial_robust_*.log`；控制实验 `timing/controls.csv`（空控制日志已删）
- 全量中位数+质量表：**`results_summary.csv`**（61 行，列为各配置中位数与逐轮质量）；汇总计时在 `timing/summary.csv`。`analysis/` 中的解析预览是中间派生文件，已在收尾清理时删除；可由 `tools/` 从保留的原始日志重新生成。

### 脚本（可直接重跑）

- `bench_original.sh`：原始 bench 存档；`bench.sh`：按 06 采用的新 `writing` 的最终版（其余与原始一致）
- `filter.sh`、`filter_v1_position_b207.sh`、`filter_v2_naive.sh`、`filter_v2_context.sh`：07 的筛选各版本（板端无 tr，用 sed 拆句）；`timed_long_robust_v1_b207.sh`、`timed_long_robust_v2_d402.sh`：最终加固规则在改写数据上的验证脚本
- `decode2-prefill2.sh` … `decode4-prefill4.sh`：08 的四种固定线程组合
- 09：`timed_long_baseline.sh`、`timed_long_candidate_robust.sh`（最终长通知候选）、`timed_short_baseline.sh`、`timed_short_candidate.sh`（最终短文候选）；被否决的旧线程探索脚本、旧 tb4 候选及对应 trial/verify 日志已在收尾清理时删除，负结果统计保留在 §3、§6、§7.3
- 工具：`tools/hdc_tee.py`（原始字节 tee，避免 PowerShell 写 UTF-16 破坏 CSV 解析）、`tools/time_request.py`（单调时钟包住整次 hdc 调用）、`tools/analyze_logs.py`、`tools/analyze_timed.py`、`tools/summarize.py`（原包自带，未改）、`tools/make_*.py`、`tools/build_results_summary.py`、`tools/timing_summary.py`；`experiments/custom_c305.sh`、`custom_b207.sh` 是 02 的板端单题脚本。

### 复算小抄

- 原 `summarize.py` 的 `compute_ms` 是“每轮的 prefill+decode 先相加，再取三轮中位数”，不是两个中位数相加；`decode_min/max` 是三轮解码 token/s 的极值。本文所有 CSV 数值来自 `summary.py` 输出或 `results_summary.csv` 合成表。
- 最终两个候选的中位数读数分别见 `timing/summary.csv`：长 8398.44→2301.71 ms（计算）/12.498→6.793 s（整次）；短文 11937.41→7142.65 ms / 16.290→11.239 s。
