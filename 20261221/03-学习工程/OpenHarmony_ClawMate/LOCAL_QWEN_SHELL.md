# ClawMate 本地 Qwen 壳（OpenHarmony 桌面 App）

本目录是 `F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate` 的完整副本（含源码、测试、签名材料和构建产物），并在副本上完成了「板载 `llama-completion` 本地问答」改造。原始 `20261219` 工程未被修改。
复制后已移除指向原 worktree 的 `.git` 文件，避免在副本里运行 git 时误操作原仓库；本副本不带独立 Git 历史。

## 1. 现在怎么用

1. 开发板桌面图标是 **`Qwen本地助手`**（橙色 ClawMate 图标；与板子上已有的蓝色 `ClawMate…` 图标区分）。
2. 打开后默认就是 **本地问答**：输入问题，点“发送”或键盘 Send。
3. 回答由板载 `/data/local/tmp/llama_model/llama-completion` 在开发板 CPU 上生成，不经过电脑、不联网。
4. 推理中可点“停止”；App 会取消 Self-HDC 请求并终止板端 `llama-completion` 子进程、清理临时文件。之后可直接继续问下一题。
5. 展开“日志”可看到 Self-HDC 启动、字符数、耗时、输出字数。
6. “设置 → 01 板载本地模型”可关闭“优先使用板载本地模型”，关闭后资料问答回退到原远程 HTTP 模型服务。设置保存在原 `clawmate-settings` preferences 中。
7. 保留原有笔记、DSH、设备任务、设置、远程模型、启动检查等功能；本次只改资料问答的默认后端与相关 UI。

## 2. 本地推理参数

- 模型目录：`/data/local/tmp/llama_model`
- 权重：`Qwen3-0.6B-Q8_0.gguf`（639,446,688 B，未复制进 HAP）
- 程序：`./llama-completion`
- 命令核心参数：`-no-cnv --no-display-prompt --no-escape -f <临时提示词文件> -c 2048 -n 256 -t 2 -tb 2 -ngl 0 --temp 0`
- Qwen3 prompt：`<|im_start|>user\n<问题><|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n`
- 输入最多 **1400 字符**（含文本资料），超过时 App 明确报错；只支持文字提问和 `.txt/.md` 文本资料，图片在本地模式会被拒绝（可关闭本地开关走远程视觉模型）。
- stdout 只取 `llama-completion` 的生成内容；日志走 stderr 并在命令里重定向到 `/dev/null`。App 去掉首尾空白和 `[end of text]` 结束标记后显示答案。
- 每次请求的临时提示词、PID 文件都在 `/data/local/tmp/clawmate_prompt_<nonce>.txt(.pid)`，路径由经过校验的 nonce 组成；正常结束或停止后清理。

## 3. 改动的源码（最小集）

| 文件 | 改动 |
| --- | --- |
| `entry/src/main/ets/core/LocalInference.ets` | 新增纯逻辑：Qwen3 prompt 构造、文本资料拼接、1400 字符校验、临时文件名/Base64 校验、stdout 解析（去 `[end of text]`） |
| `entry/src/main/ets/platform/LocalLlamaService.ets` | 新增 `completeLocal()`：用现有 `createHdcSelfHdcClient()` 连本机 `hdcd 127.0.0.1:8710`，把 prompt 经 Base64 写板端临时文件、后台启动 `llama-completion` 并记录 PID、读取退出码、解析答案；停止/超时后另一条短 Self-HDC 命令 kill 该 PID 并清理 |
| `entry/src/main/ets/core/Types.ets` | `Settings` 增加 `localModel: boolean`，`defaultSettings()` 默认 `true` |
| `entry/src/main/ets/platform/Repository.ets` | 读取/保存 `localModel`（不持久化 API Key 的既有规则不变） |
| `entry/src/main/ets/pages/Index.ets` | 资料问答默认走 `completeLocal()`；本地模式拒绝图片并提示；本地 RunScope 180 s；文案/空状态/输入框/标题适配；设置页新增“01 板载本地模型”开关与说明，原卡片顺延编号；启动提示与保存提示适配本地门面 |
| `entry/src/main/resources/base/element/string.json`、`AppScope/resources/base/element/string.json` | 桌面名 `Qwen本地助手`；模块描述更新 |
| `AppScope/app.json5` | versionName `1.1.0`、versionCode `1000001`（包名仍 `com.clawmate.ohstarter`） |
| `tests/localinference.test.cjs` | 新增 5 条 Node 测试（prompt、默认本地、长度、资料拼接、stdout 解析、Base64/临时名） |
| `tests/files.test.cjs` | 设置持久化测试补 `localModel:false` 并断言恢复 |

其他新增：`release/local-qwen/`（最终可安装 HAP + SHA256SUMS）、`reports/local-verify/`（最终验收截图与索引）。临时板端探针、构建调试日志和中间失败截图已在收尾时清理。

## 4. 签名与安装（当前板）

- 原签名 profile 只包含旧板 UDID `D798…48C7`；已用当前板实测 `bm get -u` 的 UDID `75376A9E4F666084BFE4BEF6607F5AD060FFC29DB7F14E0D2332B33BB5A20344` 更新 `signing-local/clawmate-profile.json`，并用 SDK `hap-sign-tool.jar` 重新签出 `clawmate-profile.p7b`（verify-profile 通过，`verifiedPassed: true`）。
- 旧 profile 备份：`signing-local/clawmate-profile.json.old-board.bak`、`clawmate-profile.p7b.old-board.bak`。当前 profile 的 `device-ids` 同时保留旧板与当前板两个 UDID。
- 复现命令（在工程根目录）：

```powershell
powershell -ExecutionPolicy Bypass -NoProfile -File .\scripts\build.ps1
powershell -ExecutionPolicy Bypass -NoProfile -File .\scripts\sign-local.ps1
D:\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe -t 51010144473658414bb2310050a3bc00 install -r .\entry\build\default\outputs\default\entry-default-signed.hap
```

- 最终签名 HAP：`release\local-qwen\QwenLocalAssistant-1.1.0-signed.hap`（1,058,285 B，SHA-256 `12041363e74b09dc9259be609ed782a465b60e94bf26a341210801385c44d430`；未签名版同目录）。
- 同一最终签名 HAP 也单独放在 `F:\work\OpenHarmony\20261221\QwenLocalAssistant-1.1.0-signed.hap`，方便直接取用。
- **凭据提醒**：本副本的 `signing-local/` 和 `TeacherDefaults.ets` 含本地签名材料/课程默认值，仅本机使用，不要对外分发；对外只发 `release/local-qwen` 中需要的 HAP 或脱敏包。

## 5. 已做真机验证（2026-12-21）

- 自动测试：`scripts/check.ps1` → Node **102/102 pass**，Python **20/20 OK**。
- Hvigor：修改后 `BUILD SUCCESSFUL`；签名 `sign-app success`。
- `hdc install -r` 当前板成功；安装后 bundle `com.clawmate.ohstarter`，versionName `1.1.0`，versionCode `1000001`，debug provision。
- 桌面截图见 `reports/local-verify/20-board-desktop-qwen-local.jpeg`，点击桌面图标启动见 `21-launched-from-desktop-icon.jpeg`。
- 经真实 App UI 输入英文问题并发送（ASCII 用 `uitest uiInput`，坐标交互与手工点击等价）：
  - `What is 2 + 2? Answer with one number.` → `The answer is 4.`（最终构建 `22-final-installed-answer.jpeg`、带日志 `23-final-answer-with-log.jpeg`；日志显示 `本地模型：通过 Self-HDC 启动 llama-completion（38 字符，上下文 2048，最多 256 token，线程 2/2）`，`本地推理完成：6888 ms，输出 16 字符`）。
  - 另一轮 `Name the capital of France. Reply with only the city name.` → `Paris`（`17-result-after-cancel-new-question.jpeg`）。说明取消后可以直接问下一题并再次得到本地推理答案。
- 停止/清理：发送长英文问题后 1.5 s 点“停止”（`14-long-running.jpeg`、`15-stopped-immediate.jpeg` 显示“已取消/任务已取消。”）；1 s 后 `ps -ef` 中无 `llama-completion`，`/data/local/tmp` 无 `clawmate_prompt_*` 残留；随后新问题正常（`17`）。
- 正常完成后同样确认无 `llama-completion` 残留、无临时文件残留。
- 新增设置页：`09-settings-local-model.jpeg`（开关默认开，模型路径、上下文/输出/线程/字符说明齐全）。

### 模型能力边界（不是壳的故障）

板载模型只有 0.6B，回答质量有限。本次一次措辞 `What is 2 + 2? Reply with only the number.` 曾返回 `2`，同一题改用原实验的 smoke 措辞即返回 `4`；板端命令行单独用 `-p`/`-f` 复核也是同样结果，说明是模型在该措辞下的预测，不是 App 或 llm 调用错误。UI 与日志已正常显示结果并标明由板载模型生成。需要更高质量时可关闭本地开关使用远程模型，或在后续版本给 Qwen3 开启显式思考模式（会增加数倍耗时，超出本次最小改动范围）。
