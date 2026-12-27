# 《智能体与 Vibe Coding》PPT 总结

> 来源：`day4-智能体与VibeCoding.pdf`（共 118 页）
> 演讲人：冯二虎 ｜ 上海交通大学并行与分布式系统研究所（IPADS@SJTU）
> 备注：智能体 101 部分多引自桑基韬（北交大）的课程与知乎资料；部分页面为纯图片/截图，内容依据文字转写与图示标题整理。
> Agenda：① 智能体（Agent）101 ② Coding Agent 高级技巧 ③ 鸿蒙终端智能体系统 Mobi-Agent ④ 下午实战


上课发言内容总结：
1. AI的发展正从工具调用迈向自主规划阶段，未来只需给出高层目标，AI即可自动拆解任务、调用工具并完成端到端执行，实现“许愿式编程”。
2. AI能力提升依赖系统2的深度思考与多步推理，通过增加中间思考过程（如建模、运镜设计）和工具调用，使复杂任务如视频生成可达到接近真人水平。
3. 模型训练方式已从预设流程转向强化学习与轨迹蒸馏，国外模型通过自我探索和反馈优化能力，国内模型则通过复刻其高质量任务轨迹实现快速追赶。
4. AI需通过沙箱机制进行安全隔离，限制其对系统资源、敏感数据（如密钥）的访问权限，防止因自主行动导致的数据泄露或系统破坏。
5. 未来AI应用将基于弹性沙箱服务架构，支持动态创建、资源共享与负载均衡，确保多用户并发任务在隔离环境中高效、安全运行。 
---

## 一、智能体 101（第 3–41 页）

### 1. 智能化的演进与三级跳（第 4–8 页）

- 演进路线：专家系统（史前）→ 传统机器学习（远古）→ 深度学习（AlexNet，远古）→ 大模型（Transformer、ChatGPT）→ AI Agent（o1、Manus、Deep Research）（第 4 页）
- **Tool → CoPilot → AutoPilot（AI Agent）** 三级跳（第 5–7 页）：

| 阶段 | 能力特点 | 交互方式 |
|---|---|---|
| Tool | 专用任务 | 专业界面/指令 |
| Co-Pilot | 通用任务 | 自然语言 |
| Auto-Pilot（AI Agent） | 规划 + 工具 | 高层需求 |

- OpenAI 定义：Agent 是具备**自主理解、规划、记忆和工具调用能力**的系统，能自动化完成复杂任务；并区分 **Autonomous Agent（智能代理，被动式：人提需求 → 理解意图、规划决策、调用工具）** 与 **Generative Agent（智能体，主动式：具备类人格特征，是社会的新个体）**（第 7 页）；第 8 页以“养龙虾”为例讨论智能体是否真能具备类人特征。

### 2. 任务规划：系统一与系统二（第 9–17 页）

- **系统一（直觉）**：`p(A|Q)`，Input → Output 直出，占约 95% 的训练形态 `{Q, A}`；**系统二（推理 reasoning）**：`p(A|Q, C)`，占约 5%，带中间思考 `{Q, R1..Rn, A}`（第 9–10 页）。
- 系统二的实现之一：**基于提示词触发 XoT（thought）**——CoT、ToT 等，在输入中构造上下文 C（第 11–12 页）。
- 为什么提示词有效？因为自注意力机制能把 Q 拆成 `{q1..qk}` 并做关系建模（情感理解、代数运算、逻辑推理示例）（第 13 页）；但提示词不够好，因为推理链只是外部拼接的上下文，不是模型内部学到的能力（第 14 页）。
- 系统二的实现之二：**基于学习驱动**——授人以鱼（直接给答案）< 授人以渔（监督学习）< 让他尝到鱼的味道并保持饥饿（**强化学习**），对应 OpenAI o1（第 15–16 页）与 AlphaGo Move 37“从类人到超人”（第 17 页）。

### 3. 工具使用（第 18–26 页）

- **工具类型**（第 18–19 页）：
  - APIs（WebGPT 调搜索引擎）、Database & Knowledge Base（ChatDB 用 SQL）、External Models（HuggingGPT）；
  - 图形界面交互：广义工具使用，适用于无法 API 化的系统，Operator / Codex 操作电脑 / Mobi-agent 订机票 / 豆包手机全网比价。
- **实现方式**：
  - 预设流程硬编码：字节扣子（Coze）工作流是典型（第 20 页）；
  - 提示词触发：AutoGPT 式循环（第 21 页）；
  - **ReAct = Reasoning + Act**：思考与行动交替，解决“无法通过交互获得反馈、无法动态调整规划”的问题（第 22 页）；
  - **Reflexion**：从错误中反思学习，基于语言的在线强化学习（第 23 页）。
- **提示词方法总结**（第 24–25 页）：系统一 `p(A|Q)`；系统二 `p(A|Q, C)`，其中 XoT 的 C=(thought)，ReAct 的 C={(thought_i, action_i, observation_i)}，Reflexion 在 ReAct 上再加 feedback。
- Manus = 预设流程 + 提示词（第 26 页），OpenAI o3 进一步演进（第 27 页）。

### 4. Agent 模型与 Agentic 工作流（第 28–31 页）

- **AutoCoA**：推理模型 CoT ≈“本科毕业生”的通用能力；Agent 模型 = CoT + 工具，在推理中自主决定何时用、如何用工具，**强化学习是关键技术**（第 28 页）。
- **Agentic 工作流 vs Agent 模型**（第 29–30 页）：

| 维度 | Agentic 工作流 | Agent 模型 |
|---|---|---|
| 实现 | 系统层预设流程 + 模型层提示词触发 | 基于推理模型端到端训练 |
| 特点 | 被动、局部；确定、准确、可靠 | 主动、全局；有随机性，灵活、泛化 |
| 适用 | 固定流程任务 | 开放任务 |

  二者可组合：模块化协作（工作流 + 模型）、用模型校验工作流结果。
- **工具自主性四级演进**（第 31 页）：预设流程（静态调用，Coze/manus）→ 提示词选工具（动态选用，AutoGPT）→ Agent 模型目标驱动（自主选用，o3）→ **全栈 Agent 按需在线编程生成工具**（按需创建，Devin / Claude Code / Trae）。

### 5. 应用形态分类（第 32–41 页）

- **两类应用**（第 32 页）：Action Agent / Computer Use Agent（“眼睛和手”，环境感知与行动执行，自动化操作密集型任务）与 Information Agent / Research Agent（“大脑”，思考规划与综合分析，智能化知识密集型任务）。
- **三种实现方式**（第 33 页）：GUI Agent（纯视觉像素级或 UI 树元素级，通用、可解释、跨平台）、API Agent（效率高、可访问高阶数据）、Multi-Agent（意图管理和分发，平衡通用性与效率）。
- GUI Agent 口号 **“fit AI to Human's world”**（第 34 页，数字世界与物理世界：openClaw、豆包手机、荣耀闪电、宇树 G1）；API Agent 是 **“a native world for AI”**（第 35 页，浏览器 Browserbase、搜索引擎 Exa、Google A2A）。
- 训练视角（第 36 页）：API Agent 可做较好的端到端强化学习（字节 ReTool 把代码解释器嵌入推理链、百川 ReCall 自选通用工具、阿里 ZeroSearch 用世界模型模拟工具反馈）；GUI Agent 的 RL 通常仅在单步等有限情况跑通（像素级截屏环节多难端到端、元素级可访问树有信息丢失）。
- Action Agent 分应用级 / 系统级 / 硬件级（第 37 页，微信元宝助手、华为鸿蒙小艺、华为 AI 眼镜）。
- Information Agent 演进（第 38 页）：Search → Smart Search → Deep Search → Deep Research（被动 `[搜索+思考]×N` → 主动）。
- **垂域 Agent**（第 39 页）：关注具体任务执行，实现方式有工作流触发、学习驱动（按任务目标设奖励）、以及**基于 Skill 设计垂域 Agent**的新探索。
- **Agent as a Service**（第 40–41 页）：模型推理能力超过阈值后，给出工具 + 受控环境内可验证的目标即可“action scaling”；从“生成内容”（ChatGPT/MidJourney/Sora）到“生成服务”（Cursor/Devin/Deep Research），本质是面向过程 → 面向目标，依赖长上下文推理、工具丰富度 + 环境、个性化数据飞轮。

## 二、沙箱：从经典隔离到 Agent 基础设施（第 42–54 页）

- **沙箱前史**（第 42–44 页）：Unix Chroot（1979，文件系统视图隔离，现代沙箱雏形）→ FreeBSD Jails（2000，OS 级虚拟化）→ OpenVZ（2005）→ Cgroups（2006–2008，资源计量与限制）→ LXC（2008，namespaces + cgroups）→ Docker（2013，sandbox = container）→ Kubernetes（2014，Pod 调度）。
- **为什么 AI 需要沙箱**（第 45–48 页）：Security & Privacy（权限、隔离、数据安全）+ Usability（可回滚、可试错、降低用户授权负担）。
- **DSec：DeepSeek Elastic Compute**（第 49–54 页）：面向大规模 Agentic 训练的沙箱基础设施。
  - 统一入口、分层调度与执行；环境独立分层、数据按需加载；共享内存与 QoS 支撑高密度（virtio-pmem 文件页在 Guest OS 不残留、非 pmem 页动态回收）；训练被抢占时 rollout 无需重建。
  - 生产数据与实验收益：约 160 节点、约 300 万沙箱/日、峰值约 38 万；按需加载 8,192 容器突发从 >60 分钟降到约 35 分钟；环境分层 79→45 分钟；pmem+DAX 峰值内存 −40.2%；DAMON+FPR 累计内存 −21.2%；50% 混部负载下 CPU QoS 延迟膨胀 45.2%→17.3%。

## 三、Coding Agent 高级技巧：Claude Code / Codex（第 55–93 页）

> 这部分基于 Claude Code 泄露代码与 OpenCode 的实现来讲解，实际是“如何把 Coding Agent 用好”的操作手册。

### 1. 基本工作模型（第 55–59 页）

- 在项目目录运行 `claude`，写清目标与文件范围，完成后用 `/diff` 核对（第 56 页）；
- 会话上下文 = 项目规则 + 历史（第 57 页）；工具调用要经过“执行 → 结果反馈”闭环（第 58 页）；
- 斜杠命令管理会话（第 59 页）：`/clear` 新会话、`/resume` 恢复历史、`/diff` 查看差异、`/tasks` 看后台任务、`/context` 看上下文用量、`/compact` 压缩历史。

### 2. 项目规则、技能与子 Agent（第 60–67 页）

- `CLAUDE.md` / `AGENTS.md` = 团队维护的规则与测试命令；**自动记忆** = Claude 自己沉淀的经验与偏好（第 60–61 页，`/memory` 查看已加载内容）。
- **SKILL.md 封装技能**（第 62 页）：`.claude/skills/check-tests/SKILL.md`，frontmatter 写 name / description，正文写操作说明，用 `/check-tests src/auth` 调用。
- **自定义子 Agent**（第 63 页）：`.claude/agents/reviewer.md` 定义只读审查 agent（tools: Read, Grep, Glob）；四种执行方式：主会话（共享上下文）、子代理（独立上下文，委派汇报）、后台子代理（主会话可继续）、Agent Teams（协作实验功能）。
- **Agent Teams**（第 64–67 页）：Team Lead 拆任务/指派/汇总，队友有独立上下文与 Claude Code / Open Code 会话；共享任务清单（pending → in progress → completed）与成员消息邮箱；示例是“一个 PR 的三路并行只读审查”（安全审查、性能审查、测试审查）再由负责人去重、交叉核对。
  - 开启方式：`~/.claude/settings.json` 设 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`，或终端 export；目前为实验特性；认领锁只防重复领取，不阻止两人改同一文件。

### 3. 工具接口与上下文管理（第 68–72 页）

- 工具定义结构（第 68–69 页）：name / prompt 描述工具，schema 约束输入输出；`validateInput`、`checkPermissions` 校验参数与权限；`call` 执行并映射为 ToolResultBlock；带只读、并发安全、破坏性等安全属性。
- `/context all` 定位会话膨胀来源（第 70 页）；`/compact` 把历史压成摘要但**不是完整备份、不改写项目文件**（第 71 页，压缩后 CLAUDE.md 重新注入、最多重读 5 个近期文件）。
- **长日志策略**（第 72 页）：原始输出重定向到 `test.log`，先用 `rg -n -m 10 'FAIL|Error' test.log` 定位首个失败，只读附近行与堆栈，不把整份日志塞进上下文。

### 4. Hooks、/goal、权限与后台任务（第 73–81 页）

- **Hooks**（第 73 页）：在 `.claude/settings.json` 配置，按 matcher 匹配 `Edit|Write`，从标准输入接收工具事件 JSON。
  - `PreToolUse`：可阻止调用——脚本向 stderr 写原因并 `exit 2`（示例：禁止修改 `.env`，第 74 页）；
  - `PostToolUse`：成功后处理——示例：编辑后对 js/ts/tsx 跑 prettier（第 75 页）。
- **/goal**（第 76–77 页）：写清可验证的完成条件（如“运行 pnpm test:auth 退出码为 0，只改认证模块”），每轮结束由独立模型读对话证据判定继续/结束；目标仅当前会话生效，不绕过工具授权；`/goal` 查看、`/goal clear` 清除、`/clear` 同时清除目标。
- **/permissions**（第 78 页）：模式 default / acceptEdits / plan / dontAsk / bypassPermissions（仅隔离环境）/ auto；规则 allow / deny（优先级最高）/ ask。
- **敏感路径与危险命令审查**（第 79 页）：先看敏感路径（.gitconfig、.bashrc/.zshrc、.mcp.json、.claude.json、.git/.vscode/.claude 等），再看命令风险（`rm -rf .`、`curl … | bash`、`echo token > ~/.bashrc`、`git config --global core.sshCommand`、`cat ~/.ssh/id_rsa`、命令替换 `timeout -k$(id) 10 ls`、`zmodload zsh/net/tcp` 等）；执行前识别、授权时控范围、完成后核对 /diff 与测试。
- **后台任务**（第 80–81 页）：`/background`、`/tasks`、`Ctrl+B`、`/batch`（分派到独立工作树）；完成后必须核查输出、diff 与测试。

### 5. Sandbox 模式（第 82–93 页）

- **Claude Code 沙箱**（第 83–85 页）：配置文件 `~/.claude/settings.json`，或命令行 `claude --settings '{"sandbox": {"enabled": true, "allowUnsandboxedCommands": false}}'`。关键项：
  - `sandbox.enabled`（默认 false）、`failIfUnavailable`（沙箱起不来就退出）、`autoAllowBashIfSandboxed`（默认 true，auto-allow 模式）；
  - `excludedCommands`（匹配的命令在沙箱外运行，如 `docker *`）、`allowUnsandboxedCommands=false` 即 Strict sandbox mode；
  - `filesystem.allowWrite/denyWrite` 在“CWD + --add-dir + temp”之外开放或封锁写入；`denyRead/allowRead` 默认全机可读（含 ~/.ssh、~/.aws/credentials），可收窄；
  - `network.allowedDomains`、`network.strictAllowlist`。
- **Codex 沙箱**（第 86–87 页）：三档 Read-only / workspace-write / danger-full-access，对读取、写入、工作区外文件、临时目录、联网、命令执行、审批逐项对比；更多选项在 `config.toml`。
- **Sandbox-Runtime（srt）**（第 88–91 页）：`srt -- claude` / `-- codex` / `--python agent.py`，默认读 `~/.srt-settings.json`，`srt --settings /path/to/setting.json command` 指定配置；`-d` 调试日志，`--control-fd` 让宿主通过已打开 fd 动态下发配置（如动态调整联网目标而不重启 Agent）。
- **Landrun**（第 92–93 页，Linux Landlock 工具）：`--ro` 只读、`--rw` 读写（不授予执行）、`--rox` 读+执行、`--rwx` 读+写+执行、`--add-exec`、`--ldd` 自动带动态库依赖；`--connect-tcp PORT` / `--bind-tcp PORT` 按端口控网；`--env` 转发环境变量；`--best-effort` 内核能力不足时降级；`--ignore-missing`；`--unix PATH`；`--unrestricted-filesystem/network/scoped` 关闭对应限制；`--log-level debug`。

## 四、鸿蒙终端智能体系统 Mobi-Agent（第 94–116 页）

- **定位**（第 95 页）：基于多模态大模型的**端侧 GUI 智能体**，“一个模型适配所有场景”（订机票、淘宝闪购、外卖、订火车票）。
- **总体架构**（第 96–98 页）：多智能体模型 + 工具调用 + 多层次经验。
  - **Planner 模型**（2/4B）：任务规划、拆分与重写，结合用户画像与任务经验；
  - **Decider 模型**（2/4B，轻量化 ReAct）：决策当前界面的动作；
  - **Grounder 模型**（可与 Decider 合并）：输出精确 UI 坐标、输入文字、滑动等；
  - **Latent Model（0.6B）**：记忆模型，三模型占位“一个模型三个角色”。
- **多层次记忆体**（第 99 页）：
  - 用户画像记忆体 **DisGraph**：喜好与个人信息（把检索时的 LLM 调用前移到存储时，权衡精度与检索效率，第 101 页）；
  - 经验记忆体 **Experience Template**：任务执行轨迹的自然语言模板，带 `{{模板变量}}`，可自进化更新（第 102–103 页）；
  - 加速记忆体 **Action Pool**：UI 状态转移图 / 动作树，动作复用。
- **各智能体细节**：
  - Planner（第 100、104 页）：多任务协同（自动确定任务间传递的消息）、任务-APP 选择、任务描述重写、注入用户画像（示例：“帮我订上海→长沙 9/26 机票” → 选携程、注入东航会员、重写为“航司东方航空、晚上出发”）；尾任务（Corner）经验适配（如“用淘宝复购升降桌”的四步模板）。
  - Decider（第 105 页）：端侧轻量化 ReAct——Reasoning 只做精简动作归因、单步推导；观察仅在复杂/较难场景（选错日期、地点）进行；反思仅针对异常/易错场景；限制 token 数减少响应时间。
  - Grounder（第 106 页）：定位文本/图标/输入框，XML 匹配（非模型）+ 输出动作与 bounding box，经 ADB/HDC 控制手机。
- **加速框架 AgentRR（Agent Record and Replay）**（第 107–112 页）：
  - 思路：用 Latent Model 判断两个任务是否相似、轨迹能否复用；第一次执行记录轨迹，第二次重放，学习人的“肌肉记忆”。
  - 方案一 **ActTree**（第 108–110 页）：节点记录页面/聚焦元素状态，边记录动作与任务集合，首次合并相同动作的边，再次执行无需模型介入；观察：相似任务共享相同动作前缀、任务描述蕴含任务规划；用 Embedding 模型输入任务描述 + ActTree 深度，输出“潜记忆”向量判断第 l 层能否复用。
  - 方案二 **基于 Experience Template 的 Action Pool**（第 111 页）：实例化动作若已存在且环境一致可直接复用，配轻量校验判断状态是否正确；支持前缀与后缀复用。
  - 收益：重放可复用动作、跳过模型推理，降低端到端时延（第 112 页）。
- **评测**（第 113–115 页）：
  - **MobiFlow** 真实世界在线评测集；对比 Gemini-2.5-pro、GPT-5、UI-TARS-1.5，MobiAgent 任务完成率更高、步数更少、时延更低，优势来自高质量数据 + 轻量化 ReAct。
  - 任务重放率：用户命令呈幂律分布（80% 命令落在 20% 任务中），动作复用率 60%–85%，带来 2–3× 加速。
- **开源**（第 116 页）：Repo `https://github.com/IPADS-SAI/MobiAgent`；模型 huggingface.co/IPADS-SAI/collections；APK 见 releases v1.0；论文 MobiAgent（arXiv 2509.00531）、MobiMem（arXiv 2512.15784）。还有 ClawMate。

## 五、下午实战（第 117 页）

- **任务 1**：用 Vibe Coding 方式把 MobiAgent 从鸿蒙手机迁移到 **OpenHarmony 开发板**——“争取不要手写一行代码，纯手写不可能完成”。
- **任务 2**：让 OH 上的 MobiAgent 连接到 **DeepSeek Harness（DSH）**，例如 MobiAgent 读取手机照片，交给 DSH 完成 PPT。

---

## 核心主线

- **Agent 的两种能力来源**：提示词触发的 Agentic 工作流（确定性、可控）与端到端训练的 Agent 模型（灵活、泛化），工程上多组合使用；工具自主性从“静态调用”走向“按需在线编程造工具”。
- **Agent 需要沙箱**：安全隐私 + 可用性双重驱动；经典容器技术（chroot → cgroups → Docker/K8s）是基础，DSec 把它做成支持百万级并发训练的弹性平台。
- **Coding Agent 的工程化要点**：规则（CLAUDE.md/SKILL.md/子 Agent）→ 上下文治理（/context、/compact、日志定向检索）→ 自动化护栏（Hooks、/goal、/permissions）→ 隔离（Claude Code/Codex/srt/Landrun 沙箱）→ 并行（Agent Teams、后台任务），用验收证据（diff、测试、退出码）而非“自我宣称”收口。
- **端侧 GUI Agent**（MobiAgent）的落地思路：小参数多模型分工（Planner/Decider/Grounder + 0.6B Latent）+ 多层记忆（画像/经验/动作池）+ 录制回放加速，在端侧算力受限条件下用“复用”换时延。

## 延伸思考方向

- 把 Claude Code 的 `PreToolUse` Hook 思路迁移到 MobiAgent / OpenDesk 的端侧安全管控：在动作执行前按“路径 + 命令”双维度拦截，落地成本远低于做完整 OS 沙箱；
- AgentRR 的 ActTree 与 OpenDesk 的“经验/Skill”机制可对照：前者复用动作轨迹，后者复用技能描述，二者都在解决“不要每步都调模型”；
- DSec 的弹性沙箱数据（160 节点 / 300 万沙箱/日）适合作为“Agent 训练基础设施”的参考指标，与 OpenDesk 面向终端单机的用户态 libc hook 沙箱形成云端 vs 端侧两条路线的对照。
