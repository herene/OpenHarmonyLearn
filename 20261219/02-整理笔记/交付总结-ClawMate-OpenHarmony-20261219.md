# ClawMate OpenHarmony 交付总结（脱敏打包版）

> **本地归档注记（2026-12-27）**：本文保留原始脱敏交付说明及其历史语境。当时提到的原工作区旧 Git 历史、checkpoints、HAP 与签名材料，现已从本地清除；原工作树源码中的默认模型密钥和签名口令也已改为 `xxxx`。目前本地保留的是脱敏后的源码快照及本文所在的交付记录。

日期：2026-12-19（Asia/Shanghai）  
交付包：`ClawMate_OpenHarmony_20261219/`（对应 ZIP：`ClawMate_OpenHarmony_20261219.zip`）  
默认交付版本：**`oh-migration` 的 UI 合并版 `e652123`**（不是 DeepSeek 实验分支）

---

## 1. 一页结论

- 完成了 HarmonyOS 起始工程到 OpenHarmony 的迁移，并在最终 `oh-migration` 上完成 **UI/Icon 改版合并**、构建签名、真机验收。
- 已验收链路：
  1. 任务一：App 通过本机 Self-HDC 真实操作系统备忘录新建、写入、保存，冷重开正文仍在；
  2. 任务二：DSH 正常任务成功返回；无效 launch token 显示 401 失败，不假成功；
  3. UI 改版：暖象牙白/深蓝文字/青绿主操作/珊瑚橙强调、Header 状态胶囊、分段模式切换、消息卡、徽章、深色日志、停止按钮、卡片笔记、编号设置卡、底部导航与新图标全部真机可见；发现并修复了长用户气泡文字右侧裁切。
- DeepSeek 换模作为**独立实验分支**完成，真实调用、看图、真机三次任务和 Qwen 对照均有数据；结论是当时**不建议切换**，保持 Qwen 默认。该分支**未合并**进默认交付。
- 本包进行了**凭据脱敏**：课程默认模型 Key 改为占位符 `xxxx`，本地 DeepSeek Key 已删除，DSH launch token 已替换为 `xxxx` 且旧 DSH Host 未再监听；签名私钥/密码不随包提供。旧验证 HAP/Git 历史/只读 checkpoints 不在包内，详见 §4。

---

## 2. 版本、分支、Fork 谱系（重点）

### 2.1 上游与本地分支关系

上游 `origin`：`https://gitcode.com/Ashley-Bai/HarmonyOS_naive_version.git`  
本机原工程目录：`F:\work\OpenHarmony\20261219\03-学习工程\HarmonyOS_naive_version`，当前 `main` @ `1b4e3fc2b58efd713daa4d4333ddd48879cac824`（跟踪 `origin/main`）。本次没有新建 GitCode 远程 fork，也没有 push；全部交付提交只在本地。

```text
origin/main / main / 1b4e3fc  HarmonyOS 起始工程（HarmonyOS_naive_version 工作树）
└── oh-migration
    ├── db0ebb8  checkpoint: verified task 1 and DSH task 2 working baseline
    │   ├── [tag tasks1-2-working-20261219-1520]
    │   ├── 548b7c8  experiment: adapt model requests for DeepSeek official API
    │   │   └── 78fa4d3  docs: record DeepSeek model comparison results
    │   │       [branch experiment/deepseek-model；独立实验 fork/分支，未合并]
    │   └── e652123  feat(ui): merge verified ClawMate UI and icon redesign
    │       [tag tasks1-2-ui-verified-20261219；oh-migration 当前 HEAD]
    └── feature/ui-redesign 也指向 e652123（UI worktree 快进合并后与 oh-migration 同一提交）
```

- `1b4e3fc`：上游公共起始工程（HarmonyOS 原版），`TeacherDefaults.ets` 公开版为空默认 Key；本机未修改，本包不包含其源码，仅作为谱系基线记录。
- `db0ebb8`：本地迁移基线，加入 Self-HDC、DSH 接入，课程私有默认值（含原始默认模型 Key），已真机验证任务一和 DSH 任务二。旧基线 HAP 哈希 `977732…FC31`。
- `e652123`：在 `db0ebb8` 上合并 UI/Icon 与验收归档，仍基于 `db0ebb8` 的完整业务/DSH 逻辑。**这是默认交付版本**；本机原已验证签名 HAP 哈希 `EDC7…2223`。
- `experiment/deepseek-model`（`78fa4d3`）：从 `db0ebb8` 分出，不包含 UI 合并提交；只在运行时配置 DeepSeek 官方端点与 `deepseek-flash`，加请求字段适配、计时埋点和实验记录。**未合并回默认分支**，DeepSeek Key 未入源码/HAP。
- `feature/ui-redesign`（UI 集成 worktree）：从 `db0ebb8` 开始，手工移植 UI 的 `@Builder/build` 展示层、颜色、应用图标/启动图标/10 个图标，并修复长用户气泡换行，提交为 `e652123`；随后快进合并到 `oh-migration`，两分支当前指向同一提交。

### 2.2 本机 worktree 对照

| 目录 | 分支/HEAD | 说明 |
| --- | --- | --- |
| `HarmonyOS_naive_version` | `main` @ `1b4e3fc` | 上游 HarmonyOS 起始工程，未混入本次 OH 修改 |
| `OpenHarmony_ClawMate` | `oh-migration` @ `e652123` | 主交付工作区；含 UI 合并、验收记录与旧验证产物 |
| `OpenHarmony_ClawMate-ui` | `feature/ui-redesign` @ `e652123` | UI 集成工作树，与 oh-migration 同一 tree/commit |
| `OpenHarmony_ClawMate-deepseek-exp` | `experiment/deepseek-model` @ `78fa4d3` | DeepSeek 对比实验独立分支，未合并 |

### 2.3 Checkpoints 与版本快照

- `checkpoints/task1-working-20261219-150603`：较早的恢复快照，UI 改版的源副本来自这里。其 `source-snapshot` 是任务二编辑中途的混合快照，**不是干净 tag**；包含旧默认 Key 与本地签名材料，按约定只读，不进交付包。
- `checkpoints/tasks1-2-working-20261219-1520`：任务一+DSH 验证基线 `db0ebb8` 的时点备份，不进交付包。
- 交付包不是新的 Git 分支，而是对 `e652123` 与 `78fa4d3` 的**脱敏源码导出**（无 `.git`）。包内源码相对原提交只改了默认模型 Key 字面量与签名脚本密码占位；HAP 为脱敏源重新编译，旧验证 HAP 与新 HAP 哈希不同，原因见 §4、§6。

---

## 3. 交付包结构

```text
ClawMate_OpenHarmony_20261219/
├── 交付总结.md                      本文件
├── VERSION.json                     机器可读版本、提交、分支与发布哈希
├── MANIFEST.sha256                  包内全部文件校验和（不含自身与 ZIP）
├── source/
│   ├── oh-migration/                默认交付源码（e652123 导出，脱敏）
│   └── deepseek-experiment/         独立实验源码（78fa4d3 导出，脱敏）
├── release/
│   ├── ClawMate-OpenHarmony-ui-merged-sanitized-signed.hap
│   ├── ClawMate-OpenHarmony-ui-merged-sanitized-unsigned.hap
│   ├── ClawMate-OpenHarmony-deepseek-experiment-sanitized-signed.hap
│   ├── ClawMate-OpenHarmony-deepseek-experiment-sanitized-unsigned.hap
│   └── SHA256SUMS.txt
├── evidence/
│   ├── baseline/                    原基线的旧 UI 真机证据（任务一、DSH）
│   ├── ui-redesign/                 UI 合并版真机截图（12 张）
│   ├── deepseek/                    DeepSeek 实验日志、指标、看图 probe、截图
│   └── tests/                       脱敏源码测试日志与脱敏 HAP 校验
└── patches/                         版本差异的历史补丁（已脱敏，仅阅读/审计用）
```

包内 `source/*/docs/` 含原工程文档、`迁移与验收记录.md` 第 7 节 UI 验收、DeepSeek 实验报告以及 UI HAP 资源核对记录；`evidence/ui-redesign` 与源码内截图相同，方便直接查看。

---

## 4. 凭据清理 / 脱敏记录

### 4.1 已处理

| 凭据 | 原位置 | 处理 |
| --- | --- | --- |
| DeepSeek API Key（35 B） | `OpenHarmony_ClawMate-deepseek-exp/deepseek.local.key`（ignored） | **已删除原文件**。全盘精确值扫描显示原值只存在该文件；实验运行时仅进 App 内存密码框，不写源码、日志、截图、报告或 HAP。 |
| DSH launch token（43 B） | `OpenHarmony_ClawMate/reports/dsh-web/stdout.log` | 启动 URL 中 `token=` 值已替换为 **`xxxx`**；原 Host 已不在 3080 监听（`3080 closed`），旧 token 不可再用。全盘精确值扫描未发现第二个副本。 |
| 课程默认模型 Key（Qwen 教师默认值） | `TeacherDefaults.ets`、由它编译出的 `modules.abc`/缓存/HAP、旧 checkpoints 等经扫描共 48 个文件 | 本包的两份源码都将 `DEFAULT_MODEL_KEY` 改为 **`'xxxx'`**，并改为脱敏分发注释；所有旧 HAP/构建缓存/checkpoints 不纳入包。脱敏 HAP 在**改 Key 后**重新编译，扫描确认 `abc` 中不再含原 Key、含占位符。 |
| 本地签名私钥/证书/keystore 密码 | 原 worktree ignored `signing-local/`、`scripts/sign-local.ps1` 的 `-keystorePwd` | `signing-local/`（`.p12` 等）**不随包提供**；包内两份源码的签名脚本密码均改为 **`xxxx`**。脱敏 HAP 是在临时提供本机签名材料、改密码之前完成签名，随后材料已从交付 staging 删除。 |
| 其他看似 token 的内容 | `docs/dsh-integration-research.md`、`tests/` 等 | 均为 `token=xxxx` 占位、测试用假 token 或字段名/错误信息，不是真实凭据；未改业务/测试逻辑。 |

补充：原 `OpenHarmony_ClawMate/reports/model_probe*.py` 中的课程默认 Key 也已在本机改为 `xxxx`；这些 ignored 报告不进入包。

### 4.2 必须知道的边界

- **只保证本交付包是脱敏的**。原工作区的 Git 历史、旧 `release/` HAP、只读 checkpoints 仍保留原始课程默认 Key（用于证明历史验证与回退），本次没有重写历史或改动只读备份。**不要把原始 `.git`、旧 HAP、checkpoints 或未整理的 `reports/` 直接分发**；只分发本包/ZIP 即可。
- 本包不包含 `.git`、`signing-local/`、`reports/`、`entry/build/`、`oh_modules/`、`.hvigor/`。`source/*/scripts/sign-local.ps1` 的密码占位符和缺失的本地签名材料意味着：在另一台机器重新签名前，需自行配置 DevEco 签名或恢复本地签名材料并替换密码占位。
- 脱敏后的默认模型 Key 是 `xxxx`：直接安装本包签名 HAP 后，资料问答/设备任务在填写真实 Key 前会认证失败；请在 App「设置 → 模型服务 → API Key」输入自己的 Key（仅内存），或在本地自行修改源码默认值后重编译。
- DSH 新 Host 启动后会产生**新的** launch token；本包无任何可用 token，需在设置中仅内存输入新 token。

---

## 5. 验证与实测摘要

### 5.1 原交付版本（脱敏前 `e652123` HAP，真机已验收）

- Node **97/97 pass**，Python **20/20 OK**，OH 构建成功、签名成功。
- 任务一：`UI修复复测：手机智能体操作成功`，App success，冷重开系统备忘录正文仍在（`evidence/ui-redesign/08-task-success.jpeg`、`09-note-persisted-cold-reopen.jpeg`）。
- UI 页面/运行中/深色日志/卡片笔记实机截图：`evidence/ui-redesign/01…12`。
- DSH 成功：长任务回复 `UI_FIX_LONG_OK_20261219`，长用户气泡已完整换行（`11-dsh-success-long-message-wrap.jpeg`）。
- DSH 无效 token：显示 401 失败卡片，无假成功（`12-dsh-invalid-token.jpeg`）。
- 原始已验证 HAP 哈希仅作历史记录（**不随包**）：
  - 基线签名 HAP `977732CB8C9BD87FA7EC9A9B2AB969F8017D5E2FA74094FB8659051CFB20FC31`，1,743,130 B；
  - UI 合并版签名 HAP `EDC7FBAC85F4A8E27FD01C5753989E0C765316752547EADDF41B5D4A5B492223`，1,027,167 B。

### 5.2 脱敏后源码/HAP 的离线验证

| 项 | 默认交付 `oh-migration` 脱敏快照 | DeepSeek 实验脱敏快照 |
| --- | --- | --- |
| Node | **97/97 pass** | **102/102 pass**（97 原 + 5 DeepSeek） |
| Python | **20/20 OK** | **20/20 OK** |
| 构建/签名 | BUILD SUCCESSFUL，签名成功 | BUILD SUCCESSFUL，签名成功 |
| 脱敏签名 HAP | `release/ClawMate-OpenHarmony-ui-merged-sanitized-signed.hap`，**1,027,179 B**，SHA-256 `88EE8523D4DD7D32C9240A1C2119173FC9C191CC291D032BE97C43BB8D60E5BC` | `release/ClawMate-OpenHarmony-deepseek-experiment-sanitized-signed.hap`，**1,743,851 B**，SHA-256 `00652477226B8CF1C2383C0673656B86E5AA6819F9C0A6EF9EB085CD3E5D9409` |
| 脱敏未签名 HAP | 987,349 B；`570F8945CAAFF4D272CECCB542610161166BF5EC2EC287515A7E26FE4722F6EF` | 1,708,832 B；`65A030D575E92F6D5F0E6B40B8FE12391DE045AF35D3515B4AE4A82155AFA4ED` |
| HAP 关键扫描 | 12 个图标哈希与源码一致；`abc` 无原 Key、含 `xxxx`；新 UI 文案在 | `abc` 无原 Key、含 `xxxx`；含 DeepSeek 端点适配 |

- 脱敏 HAP **仅做离线重建、测试与包内容扫描，没有再次上板端到端**：因为默认 Key 已置为 `xxxx`，要复测需先在真机输入有效 Key。真机行为证据来自脱敏前的原验证构建；两版逻辑相同，仅凭据字面量和注释不同。
- 完整日志：`evidence/tests/node-tests-oh-migration.txt`、`python-tests-oh-migration.txt`、`node-tests-deepseek-experiment.txt`、`python-tests-deepseek-experiment.txt`、`sanitized-hap-check.txt`。

### 5.3 DeepSeek 实验结论（独立分支，不合并）

| 实验 | App 终态 | 冷重开真实落盘 | 首响应 | 总耗时 | 超时重试 | 格式错误 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Qwen 对照 | success | 正文仍在 | 1329 ms | 43253 ms | 0 | 2 |
| DeepSeek 尝试 1 | failed（防空转保护） | 实际已保存（App 误报失败） | 444 ms | 46290 ms | 0 | 0 |
| DeepSeek 尝试 2 | failed（防空转保护） | 空笔记/未保存 | 391 ms | 49599 ms | 0 | 0 |
| DeepSeek 尝试 3 | success | 正文仍在 `DeepSeek实验成功` | 521 ms | 37630 ms | 0 | 0 |

- DeepSeek 官方 API/看图/HTTPS/JSON 接入真实可用，响应更快、格式错误更少；但 App 成功率仅 1/3、实际落盘 2/3，出现假失败和内容为空。**结论：不切换，默认保留 Qwen**；该实验分支只作为独立对比证据保留。
- 指标源文件：`evidence/deepseek/deepseek-experiment-metrics.json`；详细报告：`source/deepseek-experiment/docs/deepseek-model-experiment.md`。

---

## 6. 使用说明

1. 解压 ZIP，先读本文件；核对 `MANIFEST.sha256`（`sha256sum -c` 或 PowerShell 逐项比对）。ZIP 自身 hash 在外部 `.sha256` 旁挂文件。
2. 安装默认交付 HAP：`release/ClawMate-OpenHarmony-ui-merged-sanitized-signed.hap`（当前开发板调试签名 profile 范围）。打开后在「设置」填入自己的模型 Key 再使用资料问答/设备任务；默认模型 URL/名称保留原有课堂配置，不含可用 Key。
3. DSH：自行在电脑启动 `dsh web --host <PC-LAN-IP> --port 3080 --no-open`，从新启动输出取 launch token，在 App 设置仅内存填入；不要写入文件/报告。本包没有运行中的 Host 或可用 token。
4. 代码复现测试：
   ```powershell
   $env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
   & 'D:\Huawei\DevEco Studio\tools\node\node.exe' --test tests/*.test.cjs
   python -m unittest discover -s tests -p 'test_*.py'
   ```
5. 重新签名构建：自行提供 `signing-local/` 与本地签名密码（包内脚本密码为 `xxxx` 占位）；本包 HAP 的签名只证明原开发板实验可用，不是可公开发布的正式发布签名。

---

## 7. 遗留风险与限制

- **历史本地仓库仍含旧课程默认 Key**：原始 Git 历史、旧 HAP、checkpoints 未重写/删除（按只读备份约定）；请勿分发它们，仅分发本包。若后续要公开整个仓库，需另行做 Git 历史清洗和旧产物销毁/重签。
- 脱敏后的重建 HAP 未再上板端到端；原真机验收的 HAP 哈希与新 HAP 不同（默认 Key 字符串改变及重新构建）。源码逻辑未变、测试与扫描通过。
- 新 HAP 使用相同本机调试签名；其他设备/UDID、正式分发前需按自身签名配置重新签名；API18 真机仍未验证。
- UI 桌面 AppIcon 更新已确认在 HAP 资源中，系统启动器旧图标缓存未独立验证；长中文气泡修复已真机验证，但极长无空格 URL/英文串等边界未穷举。
- DSH token 只适合本机热点/受控局域网实验；停止 Host 后旧 token 与 API Cookie 失效，需要重新启动获取新 token；本包不包含 DSH Web Host 程序。
- DeepSeek 实验仅有 1 次 Qwen 埋点对照 vs 3 次 DeepSeek 尝试，不是统计显著结论；记录为当时决策依据。DeepSeek Key 不可恢复，本包不含实验 Key；实验 HAP 仅用于离线审计/研究。
- `patches/` 是脱敏后的阅读用历史 diff，不是可直接 apply 的补丁（原始 Key/密码已替换、二进制被排除）；重建以 `source/` + 当前仓库提交为准。

---

## 8. 归档校验

- 逐文件 SHA-256：`MANIFEST.sha256`（相对包根目录路径）。
- HAP 校验：`release/SHA256SUMS.txt`；详细扫描 `evidence/tests/sanitized-hap-check.txt`。
- ZIP 校验：`ClawMate_OpenHarmony_20261219.zip.sha256`（与 ZIP 同级）。
