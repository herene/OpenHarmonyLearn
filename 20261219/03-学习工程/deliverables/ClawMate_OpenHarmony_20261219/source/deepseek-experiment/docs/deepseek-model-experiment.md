# DeepSeek 换模对比实验记录

日期：2026-12-19（Asia/Shanghai）
状态：**已完成**（离线适配、真实 API 看图请求、板端真机 Qwen 对照与 DeepSeek 三次尝试）。

## 1. 隔离与结论摘要

| 项 | 值 |
| --- | --- |
| 稳定基线分支 | `oh-migration` @ `db0ebb8a3b3aa6ff23c0f856e267c858a41f7129` |
| 基线 tag | `tasks1-2-working-20261219-1520`（未移动） |
| 实验分支 | `experiment/deepseek-model` |
| 实验 worktree | `F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate-deepseek-exp` |
| 基线 release/checkpoints | 未修改；基线 release 的两个 HAP SHA-256 与提交前一致；未动 checkpoints；未 push |
| 实验签名 HAP SHA-256 | `55E27957C033F272DB1242D05ED31A4880F5DFBDE45906CAA85CE6C9E2BB55CD` |

**结论：不建议现在切换。** DeepSeek 官方 `deepseek-flash` 的接入、HTTPS、看图、文本 JSON 格式都真实可用，且模型本身响应明显更快、本次 3 次尝试零格式错误、零超时；但在 3 次真机备忘录任务中只有 1 次 App 自报 success，2 次在写完/准备写完时反复点错保存/退出控件并被防空转保护判为 failed；其中一次实际正文已保存但 App 误报失败，另一次新建出的笔记正文为空。当前 Qwen 在唯一一次同条件实验构建对照中 App success 且内容确实落盘。考虑到任务成功的稳定性比模型推理速度更重要，建议保持默认课堂 Qwen；DeepSeek 可保留为实验模式，先改进行为可靠性并扩大样本后再决定。

## 2. 隔离、Key 保护与实验环境

- 先核对基线 `oh-migration` HEAD = tag = `db0ebb8` 且工作区干净；从该 tag 用 `git worktree add -b experiment/deepseek-model ...` 创建实验目录。基线 worktree 全程保持干净，`release/` 两个 HAP 的 SHA-256 实验前后一致（`977732...FC31` / `51D25C...0F8`），checkpoints 未触碰。
- 实验 HAP 使用同一本机调试签名与包名 `com.clawmate.ohstarter`，只安装在开发板上做实验，未覆盖基线 [release/] 文件。实验结束后已把开发板恢复为基线签名 HAP 并清除实验期间的运行时模型设置（基线应用恢复默认 Qwen/DSH 配置可重新使用；外部备忘录内容不受影响）。
- Key 只从实验 worktree 下被 `.gitignore` 忽略的 `deepseek.local.key` 读取到进程/运行时内存，并经 `uitest` 输入 App 的密码框（界面仅显示 `*`）；未打印到聊天、日志或报告，未写入源码、提交或截图。实验结束时本地 key 文件仍为 ignored；已确认实际 Key 不在 Git 跟踪的改动/提交中。
- 实验 worktree 的 `signing-local/` 是本地从本人基线复制且 ignored 的签名材料，不进入提交。

模型与网络：

| 项 | 值 |
| --- | --- |
| Provider | DeepSeek 官方 API |
| Endpoint | `https://api.deepseek.com/chat/completions` |
| Model | `deepseek-flash` |
| 请求适配 | `thinking: {type:"disabled"}`；规划/动作/纠正请求附加 `response_format: {type:"json_object"}`；不带 `chat_template_kwargs` |
| 开发板/电脑 | `wlan0 10.88.100.133/24`；电脑 WLAN `10.88.100.104/24`，同一热点 |
| DSH/基线服务 | 未参与本实验比较；默认 Qwen 服务仍为课堂配置，未改 `TeacherDefaults.ets` |

## 3. 代码改动（仅实验 worktree）

保持原任务提示词、任务循环、Self-HDC、UI 结构不变，只在模型请求适配层和可选计时埋点改动：

- `entry/src/main/ets/core/ModelService.ets`
  - 新增 `isDeepSeekOfficial(settings)`：仅官方 `https://api.deepseek.com` 且模型 `deepseek-*` 命中；第三方代理不被误识别。
  - 每次请求重新组装 payload：DeepSeek 用 `thinking:{type:"disabled"}`，结构化调用加 `response_format:{type:"json_object"}`，从不带 `chat_template_kwargs`；Qwen 默认仍发原 `chat_template_kwargs:{enable_thinking:false}`，不带 DeepSeek 字段；其他模型不带两者。
  - `structuredModel` 调用标 `structured=true`；资料问答自然语言不强制 JSON。
  - 可选诊断回调仅传出超时重试事件，不记录 Key、请求头或图片。
- `entry/src/main/ets/core/Domain.ets`：`https://api.deepseek.com` 根地址映射 `/chat/completions`，完整端点与 `/v1` 保持。
- `entry/src/main/ets/core/Types.ets`：新增可选 `ModelThinking`、`ModelResponseFormat`、`AppEvents.report?`。
- `entry/src/main/ets/core/StructuredModel.ets`：传 `structured=true`；可选记录每次“模型响应耗时：N ms（格式校验尝试 k）”。
- `entry/src/main/ets/platform/HttpJson.ets`：只对超时后的下一次尝试输出“模型请求超时，进行第 N 次尝试”，取消/HTTP 错误行为不变。
- `entry/src/main/ets/core/AgentRunner.ets`、`pages/Index.ets`：只记录“首个设备动作提交耗时”、“任务总耗时”到原可折叠日志；无任务提示词、上限、逻辑改动。
- 新增 `tests/deepseek.test.cjs`（5 条）验证 DeepSeek 看图请求 JSON、无 Qwen 参数、Qwen 旧路径、generic 模型隔离、非官方 URL 不误判、structured 标志与耗时上报。

Diff（代码+测试+文档+HAP）：13 files，322 insertions / 8 deletions；核心源码 7 files。实现提交为 `experiment/deepseek-model` 分支上包含本报告的最终提交；其父提交 `548b7c8` 是离线适配/离线 HAP 提交。

预期 DeepSeek 动作载荷（示意，不含 Key）：

```json
{
  "model": "deepseek-flash",
  "messages": [
    { "role": "system", "content": "..." },
    { "role": "user", "content": [
      { "type": "text", "text": "..." },
      { "type": "image_url", "image_url": { "url": "data:image/jpeg;base64,..." } }
    ] }
  ],
  "temperature": 0,
  "max_tokens": 500,
  "thinking": { "type": "disabled" },
  "response_format": { "type": "json_object" }
}
```

## 4. 真实 API 请求

### 4.1 电脑端真实请求（Python，仅 Key 进请求头，不打印）

| 请求 | HTTP | 耗时 | 返回摘要 |
| --- | --- | --- | --- |
| 文本：只回复 `DEEPSEEK_FLASH_READY` | 200 | 2.220 s | `DEEPSEEK_FLASH_READY`，completion_tokens 9 |
| 看图：`final-task1-c.jpeg`（31,963 B）data URL，内容识别 | 200 | 1.044 s | 返回包含 `标题`、`最终验收：手机 Agent 实验完成` 等截图文字；prompt 674 tokens、completion 38 tokens |

结论：Key 可调用 `deepseek-flash`，官方接口接受 base64 `image_url`，视觉识别内容与基线截图一致。原始结果保存在 ignored `reports/deepseek-pc-probe.json`。

### 4.2 板端连通性与真实请求

- 无 Key 裸探测：板端 `curl` 默认证书校验报 self-signed chain；`curl -k` 返回 401。该 CA 警告来自 curl 自带信任集合，不等同于 App 网络栈。
- **App 实测**：DeepSeek 运行时，`netstat` 显示板端 IPv6 到 `2409:8c28:203:1501::443` 的 TLS 连接 ESTABLISHED，三次真机任务均收到了 DeepSeek 实际内容（无 TLS 连接错误），故 `@ohos.net.http` HTTPS 链路在板上实际可用。未修改或绕过系统证书校验。
- 真实任务中的所有规划/看截图决策都走 DeepSeek 官方端点并成功返回可解析 JSON；模型观察到的截图是 App 自己缩小后发送的视觉输入。

## 5. 真机对比实测

所有实验均在开发板 SysLong RoboPi（OpenHarmony 6.1.0.35 / API 23）和实验签名 HAP 上执行，同一 WiFi、同一任务提示词/任务循环/Self-HDC、同一截图策略。为获得精确计时，Qwen 对照也在带可选埋点的同一实验 HAP 上跑（默认 Qwen 参数路径保持原样），避免用不同构建或旧网络条件比较。

计时定义：

- **首响应**：点击发送后第一条模型回复（planner）的 `模型响应耗时`。
- **首个设备动作**：发送到第一次 `click` 提交完成。
- **总耗时**：App 日志 `任务总耗时`（含规划、截图、动作、返回聊天）。
- **超时/重试**：日志中“模型请求超时，进行第 N 次尝试”的次数；**格式错误**：日志中“模型回复格式不符合约定”的次数。
- **最终成功**：同时记录 App 自报终态和冷重开目标 App 后正文是否仍在，不能只看 App。

### 5.1 逐次结果

| 实验 | 任务要求写入的文字 | App 终态 | 冷重开实际正文 | 首响应 | 首个设备动作 | 总耗时 | 模型请求次数/合计 | 超时重试 | 格式错误 |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 对照 | `Qwen对照实验：手机智能体操作成功` | **success** | **仍在，正文一致** | 1329 ms | 13010 ms | 43253 ms | 8 次 / 10984 ms | 0 | 2 |
| DeepSeek 尝试 1 | `DeepSeek换模实验：手机智能体操作成功` | failed（防空转保护） | **仍在，正文一致**（App 误报失败） | 444 ms | 11638 ms | 46290 ms | 7 次 / 6786 ms | 0 | 0 |
| DeepSeek 尝试 2 | `DeepSeek复测：手机智能体换模成功` | failed（防空转保护） | **空笔记，正文未保存** | 391 ms | 10686 ms | 49599 ms | 8 次 / 5803 ms | 0 | 0 |
| DeepSeek 尝试 3 | `DeepSeek实验成功` | **success** | **仍在，正文一致** | 521 ms | 11494 ms | 37630 ms | 6 次 / 5263 ms | 0 | 0 |

逐次模型响应耗时明细：

- Qwen：`[1329, 1404, 844, 1960, 1820, 1200, 1159, 1268] ms`；第 2 个和第 5 个动作请求各发生一次格式错误，下一次纠正成功。4 个设备执行动作后任务返回 success。
- DeepSeek 尝试 1：`[444, 1295, 520, 2585, 710, 723, 509] ms`；0 次格式错误/超时。完成新建、聚焦正文、input 22 字符成功（落盘），随后连续点同一错误像素 `(729,136)` 被第三次重复动作保护停止。实际保存成功但 App failed。
- DeepSeek 尝试 2：`[391, 705, 813, 1021, 706, 587, 597, 983] ms`；0 次格式错误/超时。input 20 字符回报已提交，但冷重开目标笔记正文为空；之后点错保存/退出位置并重复，App failed。
- DeepSeek 尝试 3：`[521, 1283, 631, 892, 1060, 876] ms`；0 次格式错误/超时。流程：点“+”新建 → 点正文区域 → input 12 字符成功 → 点顶栏保存/完成坐标 `(729,110)` → done；App success，冷重开正文 `DeepSeek实验成功` 完整保留。
- 另有一次 DeepSeek 预试（15:44）因测试准备失误，备忘录仍停留在我上次打开的旧 Qwen 笔记页，模型走了旧笔记编辑而非新建，被人工 stop 排除，不计入上表；其初步响应约 920/1249 ms 仅说明当时也已连通。

### 5.2 汇总与派生指标

| 指标 | Qwen（1 次有效对照） | DeepSeek（3 次尝试） |
| --- | --- | --- |
| 首响应耗时 | 1329 ms | 391–521 ms，均值约 **452 ms**（成功尝试 521 ms） |
| 首响应相对 Qwen | 基准 | 约 **−61%～−71%**（成功尝试 −60.8%） |
| 总耗时 | 43253 ms | 37630 / 46290 / 49599 ms；成功尝试 **37630 ms（−13.0%）**；三次均值 44506 ms（比 Qwen +2.9%） |
| 模型请求平均耗时 | 1373 ms/次 | 850 ms/次（三次共 21 次：17852 ms） |
| 模型请求总耗时（成功尝试） | 10984 ms | 5263 ms（约 −52%） |
| 首个设备动作耗时 | 13010 ms | 10686 / 11494 / 11638 ms（两组接近，主要开销是 HDC 截图/操作而非模型） |
| 超时/重试次数 | 0 | 0（三次合计） |
| 格式错误次数 | 2 | 0（三次合计） |
| App 自报 success | 1/1 | **1/3（33%）** |
| 冷重开实际正文仍在 | 1/1 | **2/3（67%）**；其中一次 App failed 但内容实际落盘，另一次 App failed 且为空 |

结论证据（均为实验目录 ignored `reports/` 中截图/布局日志）：

- Qwen：`exp-qwen-result.jpeg`（success）；`exp-qwen-persisted.jpeg`（冷重开正文）；`exp-qwen-log.txt`。
- DeepSeek 1：`exp-ds-result.jpeg`（App failed）；`exp-ds-persisted1.jpeg`（冷重开正文仍在）；`exp-ds-log.txt`。
- DeepSeek 2：`exp-ds-trial2-result.jpeg`（App failed）；`exp-ds-trial2-list.jpeg` 显示新建了最新记录；`exp-ds-trial2-persisted.jpeg` 打开后为空；`exp-ds-trial2-log.txt`。
- DeepSeek 3：`exp-ds-trial3-result.jpeg`（App success）；`exp-ds-trial3-persisted.jpeg`（冷重开正文仍在）；`exp-ds-trial3-log.txt`。
- 机器可读汇总：`reports/deepseek-experiment-metrics.json`（由捕获的日志解析，不含 Key）。

## 6. 是否值得切换与风险

**当前建议：不直接切换，默认继续使用 Qwen。**

支持试用的正面证据：

- 真实官方 API/看图/HTTPS 在板端全部打通，零超时、零格式错误；模型输出 JSON 遵循比 Qwen 本次更好（Qwen 有一次格式问题出现 2 次错误）。
- 模型响应明显更快：首响应约 0.4–0.5 s（Qwen 1.33 s），成功尝试总耗时 37.6 s 比 Qwen 43.3 s 快约 13%，模型合计耗时少约 52%。
- 成功尝试的正文完整保留，冷重开可核对。

不能忽略的风险：

1. **界面接地/收尾可靠性差**：3 次只有 1 次 App success；另外 2 次在写入后反复点错顶栏保存/退出位置，被本系统已有的“连续三次相同动作且画面没有推进”保护停止。不是 API/格式错误。
2. **状态不一致/假失败**：尝试 1 实际正文已落盘，但 App 最终 failed；用户按提示重试会创建重复记录。
3. **内容丢失**：尝试 2 报告 input 已提交，但冷重开后新建记录正文为空；回执不等于保存证据。
4. **样本量小**：Qwen 只有 1 次同条件埋点，DeepSeek 3 次；不能当统计定论。但一票 success 的 Qwen 对照相对 1/3 的 DeepSeek 已足以触发保守决策。
5. 其他运营风险：官方 Key 成本/配额与轮换、依赖外网和 `deepseek-flash` 可用性；当前会话的 Key 只在本机 ignored 文件和进程内存，未入库。
6. 板端 `curl` 默认 CA 警告虽不影响 App HTTPS 实测，但若以后换用 curl/其他网络库需单独处理信任；不能把 `-k` 用于验收。

后续若要考虑切换，建议先做行为可靠性改造再扩大样本：例如在模型说要保存/退出时优先使用实测按钮 target id、给 DeepSeek 提示顶栏保存/返回按钮布局的明确坐标/等待键盘收起、对“input 已提交但目标正文没有新增文字”的截图/文本证据做确定性校验并重试，然后至少跑 10 次同类任务比较成功率。本轮按用户要求不合并回 `oh-migration`，等待确认。

## 7. 交付物与构建校验

| 项 | 值 |
| --- | --- |
| Node 全量测试（含原 97 + DeepSeek 5） | **102/102 pass，0 fail** |
| Python 原测试 | **20/20，OK（退出码 0）** |
| OH 构建 | **BUILD SUCCESSFUL**，OH SDK 23 / min API 18 配置 |
| 签名 | `sign-app success` |
| 实验签名 HAP | `release-deepseek/ClawMate-OpenHarmony-deepseek-exp-signed.hap`，1,743,842 bytes |
| 签名 HAP SHA-256 | `55E27957C033F272DB1242D05ED31A4880F5DFBDE45906CAA85CE6C9E2BB55CD` |
| 实验未签名 HAP | `release-deepseek/ClawMate-OpenHarmony-deepseek-exp-unsigned.hap`，1,708,840 bytes |
| 未签名 HAP SHA-256 | `DEB38B90133385AC7846DF1354145F90AA7BC85A603CE88E96DA41D677BB0184` |

复现构建：

```powershell
cd F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate-deepseek-exp
$env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
& 'D:\Huawei\DevEco Studio\tools\node\node.exe' --test tests/*.test.cjs
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1 -Sign
```

运行时配置：`DSH` 与本机模型是独立模式；实验的 `设备任务` 分支选择的模型配置为 URL `https://api.deepseek.com/chat/completions`、模型 `deepseek-flash`。Key 仅从 ignored `deepseek.local.key` 进运行时密码框，不进入源码/构建/提交。实验结束后 HAP 文件保留，开发板已恢复基线 HAP 与课堂默认 Qwen 配置。
