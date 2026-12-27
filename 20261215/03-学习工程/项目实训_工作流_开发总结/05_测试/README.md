# 05_测试 · 总说明

本目录由**测试子 Agent** 写入（与开发子 Agent 是不同角色/会话）。测试对象是 `04_开发交付/` 的交付物，测试基准是 `03_PRD/` 的 AC。

| 文件夹 | 题目 | 预期产物 |
| --- | --- | --- |
| `A1_随手白板/` | 可撤销的随手白板 | `测试用例.md`、`测试报告.md`、`证据/`、`run-tests.mjs`（或 .py） |
| `A2_便签墙/` | 可搜索的便签墙 | 同上 |
| `A3_计算器/` | 带历史记录的计算器 | 同上 |
| `B1_曲线海报/` | 绘制李萨如曲线海报 | 同上 |
| `B2_实验汇报/` | 制作三页实验汇报 | 同上 |
| `B3_手机支架/` | 建立桌面手机支架模型 | 同上 |

## 测试环境约束（务必遵守）

- 沙箱内**无法**运行真实浏览器 headless / CDP（Chrome/Edge 被命名管道权限拦截）。不要尝试用 `--headless`、`--dump-dom`、`--screenshot` 或 CDP 端口来测；会失败。
- 可用：Node v24（`vm`、`fs` 等内建模块，**不可用 npm 安装依赖**，也没有 jsdom/playwright）、Python 3.12（python-pptx、Pillow、numpy、lxml）。
- 交互逻辑用 **Node `vm` + 最小 DOM 仿真**：把 HTML 里的内联 `<script>` 抽出，在 `vm` 上下文里用桩对象模拟 `document`（`getElementById`/`querySelector`/`createElement`/`addEventListener`）、`window`、`localStorage`、`Canvas` 2D 上下文（记录调用）、`requestAnimationFrame` 等，直接调用实现注册的事件处理器与暴露的状态函数。若实现没有暴露测试钩子，可通过派发事件后读取 DOM 文本/DOM 属性来断言。
- 视觉：`office_render` 可用于 PPTX 页渲染；SVG 可用 `office_convert`→PDF→渲染或直接作为图片文件用 `read_image` 查看（若工具可用）；B3 用开发侧离线渲染的 `支架渲染图.png`。
- 报告必须如实写"未在真实浏览器验证"及原因，不得把 DOM 仿真结果写成"浏览器测试通过"。

## 交付格式

每题目录：
- `测试用例.md`：用例编号、覆盖 AC、前置、步骤、预期、层级（L1 静态/L2 DOM 仿真/L3 数据/L4 视觉/L5 真机）。
- `测试报告.md`：环境说明 → 执行汇总 → 逐条结果（通过/失败/受阻）→ 证据路径 → 未验证项 → 缺陷清单 → 结论。
- `证据/`：脚本输出、检查日志、渲染图等。
- 复跑脚本：`run-tests.mjs`/`run-tests.py`，在题目目录里 `node run-tests.mjs` 即可复跑并打印 PASS/FAIL。

## 原则

- 用例从 AC 反推，不照代码写；每条 AC 至少 1 条用例；边界/异常单独列。
- 缺陷只记录、不改 `04_`；在报告中给出复现步骤与证据，由 Lead 决定是否打回开发。
- 数字以课件/PRD 为准（如 2.03/4.14/2.11、3.75°、82/96/17/14/20、648/684）。
