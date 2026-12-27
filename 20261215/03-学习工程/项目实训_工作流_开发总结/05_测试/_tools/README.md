# 05_测试/_tools · 测试侧公共桩（测试子 Agent 编写）

本目录只服务于 `05_测试/` 下的独立测试脚本，**不是**交付物，也**不复用** `04_开发交付/_dev_selfcheck/` 的桩。

| 文件 | 用途 |
| --- | --- |
| `dom_sim.mjs` | 测试侧自写的最小 DOM 仿真（Node `vm`）：极简 HTML 解析 → 元素/属性/`classList`/`querySelector(All)`/`closest`/事件冒泡（含 document 级委托）/`innerHTML`/`textContent`/`form.elements`/`submit` 按钮/`<a download>` 记录；`localStorage`（正常 / 每次抛 `SecurityError` / 同实例跨"刷新"）；Canvas 2D 记录桩（记录 `clearRect/fillRect/beginPath/moveTo/lineTo/stroke/fill/arc` 等）；`window` 事件与 `setTimeout`/`requestAnimationFrame` 定时器桩；`loadPage()`（解析 HTML、执行内联 `<script>`、收集未捕获异常）、`readStatic()`（静态读源码）、`createRunner()`（PASS/FAIL 收集与落盘） |
| `smoke.mjs` | 桩自检用的小脚本（非交付测试，可忽略） |
| `debug_a3*.mjs` | 调试 A3 显示细节用的临时脚本（非交付测试，可忽略） |

约定与限制：

- 桩只实现测试用到的 DOM 子集（无真实布局/CSS/渲染/选择器引擎的完整语义、无真实事件时序、无真实 Canvas 像素）；任何基于它的"通过"在报告中都标为 **L2 DOM 仿真**，不写成"浏览器测试通过"。
- `loadPage(file, {localStorage?, webglStub?})`：`webglStub` 省略时 `canvas.getContext('webgl')` 返回 `null`（用于验证"无 WebGL 降级"）。
- 运行环境：Node v24（`vm`/`fs`/`path` 内建模块；无 npm 依赖）。
