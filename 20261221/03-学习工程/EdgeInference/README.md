# 端侧大模型推理与性能优化

一块开发板要完成两项工作。从一页活动通知中找出教室号，再给第一次接线的同学写一段 USB 调试指南。第一项只输出几个字符，为什么仍可能等很久？第二项已经开始显示文字，怎样让后面的文字更快出现？

在 OpenHarmony 开发板上运行 Qwen3-0.6B，用实测数据为这两项工作分别选择配置。**保留正确答案是优化的前提。**

## Part 0　鸿蒙系统烧录

按开发板型号和硬件版本选择配套的 OpenHarmony 系统镜像，参照板卡烧录指南完成烧录并启动系统。烧录前备份板上数据。已装好系统的同学可直接进入 Part 1，核对系统版本和连接状态。

## Part 1　用 llama.cpp 在 CPU 上推理

**先找瓶颈，再选参数。** 同一块板上，读完一页通知和写完一段指南，可能需要不同的优化方案。先完成 01–04，得到两项任务的基线。做 05–08 时，每次只改一个因素，最后在 09 中把有效的改动组合起来。

| 你观察到的现象             | 先试什么                   | 怎样判断有效                            |
| -------------------------- | -------------------------- | --------------------------------------- |
| 通知越长，等答案越久       | 精简输入，调整输入处理线程 | 答对房间号，筛选与 prefill 的总耗时下降 |
| 文字逐个出现得慢           | 调整解码线程               | 相同题目下，解码 token/s 提升           |
| 出字很快，整段仍要等很久   | 约束回答格式，调整生成上限 | 三项检查齐全，实际解码步数和总耗时下降  |
| 单次计算很快，连续答题却慢 | 分开测量模型计算与整次请求 | 相同时间内得到更多合格答案              |

### 01　确认运行环境

电脑安装 Python 3 和 OpenHarmony SDK 的 hdc。用数据线连接一块已启用调试的 OpenHarmony 6.1 ARM64 开发板，确认连接授权。解压实验包，在 **deploy.sh 所在目录**打开终端。以下命令在电脑的 Bash 或 Zsh 中执行，只有传给 `hdc shell` 的部分在板上运行。

```bash
python3 --version
hdc version
hdc list targets -v
hdc shell 'param get const.product.software.version; uname -m; cat /sys/devices/system/cpu/online; df -h /data/local/tmp' | tee device.log
```

确认只有一台在线设备，架构为 `aarch64`，建议可用存储至少 1 GiB。记录在线 CPU 编号。若 macOS 找不到 hdc，执行下行后重新检查，其他安装位置按实际 SDK 路径调整。

```bash
export PATH="/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains:$PATH"
```

### 02　部署模型并生成第一个答案

实验包内的 `llama-completion` 由 llama.cpp b13132 交叉编译得到。模型约有 6 亿个参数，GGUF 文件包含权重、分词器信息和模型元数据。Q8_0 用分块缩放和 8 位整数近似表示权重。运行时还要为计算缓冲区和注意力缓存分配内存。

如果目录中没有模型文件，先在电脑上下载一次。已有同名模型可直接执行部署命令。

```bash
curl -fL -o Qwen3-0.6B-Q8_0.gguf https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf
```

```bash
sh deploy.sh 2>&1 | tee deploy.log
```

脚本先校验模型 SHA-256，再把程序、模型和两个脚本发送到板端 `/data/local/tmp/llama_model`，覆盖该目录内的同名文件。确认末行是模型字节数 **639446688**。后续换题或调整参数无需重传模型。

```bash
cat smoke.sh
hdc shell 'cd /data/local/tmp/llama_model && sh smoke.sh; rc=$?; echo "BOARD_SMOKE_EXIT=$rc"; exit "$rc"' 2>&1 | tee smoke.log
```

找到问题 `What is 2 + 2?` 的答案。确认结果包含 4、两行推理统计以及 `BOARD_SMOKE_EXIT=0`。从日志中找到 `system_info`，核对 CPU 特性和线程数。解释如果断开电脑网络，模型权重从哪里读取、计算在哪里发生。

**换一道题。** 下面的命令用 Qwen 的角色标记拼接输入，用空的思考块引导模型直接作答。先确认答出 C305，再把记录中的房间改成 B207，保存第二次结果并检查答案是否跟随输入变化。

```bash
hdc shell '
  cd /data/local/tmp/llama_model || exit 1
  question="The board demo is in room C305. Which room hosts the demo? Reply with only the room code."
  prompt=$(printf "<|im_start|>user\\n%s<|im_end|>\\n<|im_start|>assistant\\n<think>\\n\\n</think>\\n\\n" "$question")
  ./llama-completion -m Qwen3-0.6B-Q8_0.gguf -no-cnv --no-display-prompt \
    -p "$prompt" -c 512 -n 96 -t 2 -tb 2 -ngl 0 --temp 0
' 2>&1 | tee custom.log
```

| 参数                            | 对本次实验的作用                               |
| ------------------------------- | ---------------------------------------------- |
| `-m`、`-p`                  | 指定权重文件和完整输入                         |
| `-no-cnv --no-display-prompt` | 使用已拼好的单轮提示词，隐藏输入回显           |
| `-c 512`                      | 上下文容量为 512 token，输入和生成共享空间     |
| `-n 96`                       | 最多生成 96 个新 token，遇到结束标记可提前停止 |
| `-t 2 -tb 2`                  | 生成和批量处理输入均使用两个线程               |
| `-ngl 0 --temp 0`             | GPU 卸载层数为零，采用贪心解码                 |

### 03　读懂速度指标

模型先把文本切成 token。**Prefill** 一次处理输入，建立后续生成要复用的键值缓存（KV cache），并给出预测第一个新 token 所需的分数。**Decode** 每步利用已有缓存和最新 token 继续预测。一个 token 可能对应一个字、词的一部分或标点。

以下两行取自板端短文生成日志，省略了日志前缀。

```text
prompt eval time = 1840.07 ms / 42 tokens (43.81 ms per token, 22.83 tokens per second)
       eval time = 7601.15 ms / 94 runs   (80.86 ms per token, 12.37 tokens per second)
```

- 输入吞吐量为 42 ÷ 1.84007 ≈ **22.83 token/s**。输入长度和输入吞吐量共同决定读完材料要多久。
- 解码吞吐量为 94 ÷ 7.60115 ≈ **12.37 token/s**，平均每步约 81 ms。看输出速度时读第二行。`runs` 是解码步数，首个 token 可从 prefill 结果采样，因此步数与可见输出 token 数可能不同。
- 两阶段计算时间约为 **9.44 秒**。它不包括完整的程序启动、加载和终端传输过程。首 token 延迟（TTFT）从提交请求计到首次收到生成内容，单靠这两行无法精确测得。

用自己的 `smoke.log` 复算两项吞吐量。若只生成几个 token，单步计时波动对结论有什么影响？

### 04　找出耗时最多的阶段

先读 `bench.sh` 中的四条任务，预测哪条任务读入最慢、哪条任务生成最久。运行期间保持供电和后台负载稳定，避免同板同时跑其他实验。

```bash
hdc shell 'sh /data/local/tmp/llama_model/bench.sh tasks' 2>&1 | tee tasks.log
python3 summarize.py tasks.log | tee tasks.csv
```

每项测试都重新启动进程。第 0 轮预热可减少文件缓存状态的影响，进程之间不共享 KV 缓存。确认日志末尾有 `BOARD_BENCH_DONE`。脚本跳过预热，对三轮分别按列取中位数。`compute_ms` 先逐轮相加再取中位数。`decode_min` 和 `decode_max` 给出三轮解码速度的范围。

| 任务          | 检查答案                                   | 分析重点                                      |
| ------------- | ------------------------------------------ | --------------------------------------------- |
| extract-short | 只返回 C305                                | 记录短输入的处理时间                          |
| extract-long  | 排除 A210 和 B104，仍返回 C305             | 算出输入长度和 prefill 耗时分别变为原来的几倍 |
| translate     | 译文保留六点闭馆、五点前还钥匙、归还至前台 | 检查事实是否完整                              |
| generate      | 解释为何能充电却无法调试，给出三项具体检查 | 记录解码占比、遗漏与截断                      |

在日志中按 `round=` 和 `task=` 查找原文。选同一轮，计算长提取和短文各自的解码占比，即解码耗时除以两阶段耗时之和。**假设解码吞吐量翻倍而输入处理不变，哪项任务能节省更多秒？** 写出预测值，再开始调参。

### 05　提高每秒生成速度

固定短文题目、模型、上下文和输出上限。同步改变 `-t` 与 `-tb`，对比 1、2、4 线程。三轮按不同顺序运行，减小持续升温对固定测试顺序的影响。

```bash
hdc shell 'sh /data/local/tmp/llama_model/bench.sh threads' 2>&1 | tee threads.log
python3 summarize.py threads.log | tee threads.csv
```

1. 在每组日志中核对 `n_threads` 和 `n_threads_batch`。检查输出是否完整，解码步数是否接近。用双线程作为基线。
2. 分别找出 prefill 和 decode 吞吐量最高的配置。用 **(候选解码速度 ÷ 双线程解码速度 − 1) × 100%** 计算变化率，负值也保留。
3. 若两组速度范围重叠，交换运行顺序复测并另存日志。讨论线程调度、内存带宽或温度可能带来的影响，区分已经观测到的变化与需要进一步验证的原因。

### 06　让用户更早拿到完整答案

保持双线程，依次测试 24、48、96 三种输出上限。运行前写下你的预测，减半上限能否让每秒生成速度翻倍？

```bash
hdc shell 'sh /data/local/tmp/llama_model/bench.sh budget' 2>&1 | tee budget.log
python3 summarize.py budget.log | tee budget.csv
```

逐轮给短文打分。指出充电线可能缺少数据线路得 1 分，每个独立、可操作的排查动作各得 1 分，最多 4 分。标记句子中断或列表未写完的情况。比较实际步数、解码吞吐量和计算时间。**仅在完整且得 4 分的答案中选最快方案。**

如果没有合格答案，修改本地 `bench.sh` 的 `writing`，要求先点明数据线路问题，再用三个短语列出检查动作。只重传脚本，复跑并保留原始对照。

```bash
hdc file send bench.sh /data/local/tmp/llama_model/bench.sh
hdc shell 'sh /data/local/tmp/llama_model/bench.sh budget' 2>&1 | tee revised.log
python3 summarize.py revised.log | tee revised.csv
```

改写会改变输入长度。报告中分开说明提示词和输出上限的影响。若仍无合格答案，指出缺失内容并给出下一项验证方案。

### 07　缩短输入，能省下多少等待时间？

回到教室号提取任务。先用 `tasks.csv` 估算收益上限。假设筛选后只剩下 `extract-short` 的输入量，两组 prefill 耗时相差多少毫秒？如果筛选本身就要花这么久，这个方案还值得做吗？

**做一次容易出错的测试。** 复制 `bench.sh` 为 `filter.sh`，在副本里把循环中的 `run_task extract-short` 那一行换成下面两行。保留 `extract-long` 原样，这样同一轮就能对照筛选前后的结果。

```sh
  selected=$(printf '%s\n' "$long_record" | tr '.' '\n' | grep -i 'board demo')
  run_task extract-short "$extract_question Record: $selected"
```

```bash
hdc file send filter.sh /data/local/tmp/llama_model/filter.sh
hdc shell 'sh /data/local/tmp/llama_model/filter.sh tasks' 2>&1 | tee filter.log
python3 summarize.py filter.log | tee filter.csv
```

这里沿用 `extract-short` 标签以便汇总。检查 `filter.log` 中两种输入的回答，再做两次变体测试。每次修改副本后重新发送，换一个日志名。

1. 把目标句移到开头，房间改为 B207，保留 A210、B104。筛选规则是否依赖答案的位置或编号？
2. 改写成 `The board demo has moved. It is now in room D402.`。先看筛选后还剩哪些词。怎样保留相邻句，或在证据不足时退回全文？

为每个版本记录输入 token 数、prefill 时间和正确率。脚本中筛选发生在模型启动之前，`compute_ms` 没有包含这笔开销。用 **原始 prefill 时间 − 筛选后 prefill 时间** 算出筛选最多可以花多久，再用整次请求计时验证。只要漏掉新房间号，就先修正规则。

### 08　输入和生成一定要用相同的线程数吗？

第 05 节同时改变了两个线程参数。假设四线程读材料最快、双线程写回答最快，怎样判断 `-tb 4 -t 2` 是否真的更好？先写下预测，再用同一份长通知和同一道短文题验证。

在电脑上从原始 `bench.sh` 生成实验副本。下面的命令只替换两个线程参数，其他设置保持不变。每一组都运行相同的四项任务，方便检查某项优化有没有拖慢另一项。

```bash
run_pair() {
  local t="$1" tb="$2" name="decode${1}-prefill${2}"
  sed 's/-t "$threads" -tb "$threads"/-t '"$t"' -tb '"$tb"'/' bench.sh > "$name.sh" || return 1
  hdc file send "$name.sh" "/data/local/tmp/llama_model/$name.sh" || return 1
  hdc shell "sh /data/local/tmp/llama_model/$name.sh tasks" 2>&1 | tee "$name.log"
  python3 summarize.py "$name.log" | tee "$name.csv"
}
run_pair 2 2
run_pair 2 4
run_pair 4 2
run_pair 4 4
```

- **横向比较同一任务。** 从 `2 2` 到 `2 4`，长通知的 prefill 时间变了多少？从 `2 2` 到 `4 2`，短文的解码速度变了多少？核对日志中的实际线程数。
- **检查组合效果。** 将 `4 4` 与两组单项改动比较。如果两处都加线程却没有继续提速，倒序复测，观察后跑的组是否总是较慢。另存日志，避免覆盖第一轮。
- **算清代价。** 若线程数翻倍只节省了很少时间，你会给一块还要同时处理触控和显示的板子选哪组？还需要测什么才能判断界面是否受影响？

### 09　组合优化，验证用户实际等了多久

给长通知和短文各选一个改进方案。长通知可以组合筛选规则与输入线程，短文可以组合精简提示词、输出上限与解码线程。保留原始双线程、上限 96 的版本作为对照。**先检查答案，再比较速度。**

1. **预测。** 从同一轮日志取出 prefill 和 decode 时间。假如两者分别为 2 秒和 8 秒，解码速度提高 25%，步数不变，预计总计算时间为 `2 + 8 ÷ 1.25 = 8.4` 秒。用自己的数据算一遍。若步数也变了，改用新步数除以新解码速度。
2. **复测。** 使用第 02 节的单题命令，分别填入基线和候选方案的题目及参数。把 `time` 放到 `hdc shell` 前，去掉末尾的管道，记录 `real` 所示的整次耗时。若有筛选步骤，把它放在计时范围内。每个方案预热一次，交替测三次，比较中位数。不要把整组四道题的计时与一道题的计算时间相减。
3. **解释。** 计算加速比 `基线耗时 ÷ 优化后耗时`。分别用两阶段计算时间和整次耗时算一遍。两者差距大时，列出程序启动、模型加载、数据传输等可能原因，设计一个能区分其中两项原因的对照。

**选做 · 连续服务。** 用相同顺序串行跑十条请求，以合格回答数除以总秒数。记录启动了几次进程。若可以让模型常驻内存，你预测哪类请求受益更大？说明如何验证，并考虑常驻时的内存开销。

## Part 2　思考题 · 如果把推理迁移到 NPU

目前缺少适配这块 OpenHarmony 开发板的后摩 XH2 SDK，本节只需简答，无需上板。

1. **需要哪些条件？** 从板卡、系统驱动、SDK 和运行时出发，你会怎样确认软硬件版本匹配，程序能调用 NPU？
2. **部署有何不同？** CPU 实验中的 GGUF 文件能直接用吗？如果 NPU 对算子或数值精度有限制，模型需要怎样转换？哪些工作可能仍由 CPU 完成？
3. **怎么证明加速了？** 选 Part 1 的一道题，说明如何确认 NPU 参与了计算。比较两种方案时，你会固定哪些条件，怎样把数据搬运耗时和答案质量考虑进去？

## 实验提交

提交一份报告和原始记录。保留 `device.log`、`deploy.log`、`smoke.log`、`custom.log`、三组基准日志与 CSV，以及改动过的脚本。附上输入筛选和线程组合的对照结果、两项任务的整次耗时，以及 Part 2 的简答。

报告先给出两条建议，分别说明长通知提取和短文生成应优先优化什么。再用下表整理测量结果，每个任务或配置填一行。

| 任务与配置 | 输入 token | 输入耗时(ms)与速度(token/s) | 解码步数 | 解码耗时(ms)与速度(token/s) | 两阶段合计 ms | 质量与截断 |
| ---------- | ---------: | --------------------------: | -------: | --------------------------: | ------------: | ---------- |
|            |            |                             |          |                             |               |            |

附一次手算、一次预测与实测对照、优化前后的回答原文和变化率。说明结论适用的条件。没有测到提速时，给出数据、可能原因和能验证该原因的下一组对照。

## 故障排查

| 现象                     | 处理方法                                                                         |
| ------------------------ | -------------------------------------------------------------------------------- |
| 设备列表为空或离线       | 核对供电、调试接口、数据线与授权，重新执行 `hdc list targets -v`               |
| 找不到程序或格式错误     | 确认使用包中的 OpenHarmony ARM64 程序，检查板端路径和 `chmod 755`              |
| 模型加载失败             | 对照部署日志的校验值和字节数，检查分区空间及 `/proc/meminfo` 中的 MemAvailable |
| 出现 no usable GPU found | 本实验使用 CPU，继续检查输出、性能统计和退出码                                   |
| CSV 缺少轮次             | 查看原始日志末尾，检查进程退出和 USB 连接，独立重跑该组                          |

[llama.cpp b13132](https://github.com/ggml-org/llama.cpp/releases/tag/b13132) · [Qwen3-0.6B 官方 GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/blob/main/Qwen3-0.6B-Q8_0.gguf) · [后摩 XH2 C++ 示例](https://github.com/houmo-ai/houmo-examples/tree/release_xh2_v1.5.0/models/llm/qwen3.5/cpp)
