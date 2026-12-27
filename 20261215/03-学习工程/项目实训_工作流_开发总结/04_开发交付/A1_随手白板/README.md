# A1 可撤销的随手白板 —— 交付说明

> PRD：`03_PRD/A1_随手白板/PRD-A1.md`　提示词：`02_提示词/A1_提示词.md`　题目来源：PPT 第 61 页

## 1. 文件清单与用途

| 文件 | 用途 | 覆盖 AC |
| --- | --- | --- |
| `白板.html` | **核心版**：单文件离线白板（画布绘制 / 三色画笔 / 撤销一笔 / 清空白板） | AC-A1-01 ~ AC-A1-07 |
| `白板_重做版.html` | **拓展版**：核心版全部行为 + 重做 + 导出 PNG（另存，不改核心版） | AC-A1-01 ~ AC-A1-09 |
| `README.md` | 本说明 | — |

两个 HTML 文件均为**单文件、内联 CSS/JS、无外链**（源码中无 `http://`/`https://`、无外部 `<script src>`/`<link href>`、无 CDN、无网络字体），可直接双击用浏览器打开（`file://` 离线可用）。

## 2. 打开方式

- 直接双击 `白板.html` 或 `白板_重做版.html`（Windows 上默认浏览器 / Chrome / Edge 均可）。
- 无需本地服务器、无需构建、无需联网。

## 3. 操作说明

**核心版 `白板.html`**

1. 顶部工具栏显示标题"随手白板"、三个颜色圆点（蓝 `blue` / 绿 `green` / 橙 `orange`，选中态为白色描边 + 外圈高亮）、`撤销`、`清空白板` 按钮。
2. 在画布上**按住鼠标左键拖动**开始画线，移动时连线，**松开鼠标**结束当前这一笔（在画布外松开也会结束，`mouseup` 监听挂在 `window` 上）。
3. 点颜色圆点切换画笔颜色；新画的笔使用当前颜色，已画的笔颜色不变。
4. 点 `撤销`：每次撤掉**最后一整笔**（不是擦掉一个点）；撤销后剩余笔画按原色整笔重绘。
5. 点 `清空白板`：清空笔画列表并重绘为白底空画布，之后可继续画。
6. 右上角"笔画数：N"实时显示当前笔画数量；无笔画时 `撤销` 按钮置灰（但点击也无副作用）。

**拓展版 `白板_重做版.html`**

- 在核心版基础上多出 `重做` 与 `导出 PNG` 两个按钮。
- `重做`：恢复最近一次被撤销的整笔（可连续重做）；无重做记录时按钮置灰。
- `导出 PNG`：把画布当前画面（含白色背景）导出为 `白板.png` 下载。
- 其余（三色、按笔撤销、相交完整、清空）与核心版完全一致。

**键盘/触控**：未做专门键盘快捷键（PRD"不做"清单未涉及键盘）；`pointerdown/pointermove/pointerup` 也已监听，触屏/手写笔可用，但未做移动端专项优化。

## 4. 核心 / 拓展区分

| 能力 | 核心版 | 重做版 |
| --- | --- | --- |
| 按下画 / 松开停 | ✅ | ✅ |
| 三色画笔（蓝/绿/橙） | ✅ | ✅ |
| 撤销一笔（相交处先画线完整） | ✅ | ✅ |
| 清空白板 | ✅ | ✅ |
| 重做 | ❌ | ✅ |
| 导出 PNG | ❌ | ✅ |

## 5. DOM 约定（与 PRD 一致）

| 元素 | 选择器 | 说明 |
| --- | --- | --- |
| 画布 | `canvas#board` | 另带 `data-testid="whiteboard-canvas"` |
| 颜色按钮 | `.swatch[data-color="blue|green|orange"]` | 选中时加 `.selected` 类、`aria-pressed="true"`；共 3 个 |
| 撤销 | `#btn-undo` | 两版都有 |
| 清空 | `#btn-clear` | 两版都有 |
| 重做 | `#btn-redo` | 仅重做版 |
| 导出 PNG | `#btn-export` | 仅重做版 |
| 笔画数显示 | `#stroke-count` | 文本形如 `笔画数：3` |

**事件约定（与 PRD 第 6 节一致，鼠标事件可被测试直接派发）**

- `canvas#board` 上监听 `mousedown`、`mousemove`（同时在 `window` 上监听 `mousemove` 以支持画布外移动）；`window` 上监听 `mouseup` 结束当前笔。
- 同时监听 `pointerdown/pointermove/pointerup/pointercancel`（与鼠标事件共用同一套逻辑，`isDrawing` 互斥，同一操作不会重复成笔）。
- 坐标换算：`x = ev.clientX - canvas.getBoundingClientRect().left`，`y` 同理。**测试派发 `MouseEvent` 时请设置合理的 `clientX/clientY`**（例如 120,120 → 220,220），否则所有点会落在画布同一点。
- 派发的事件对象即使没有 `button` 属性（缺省为 `undefined`）也会被当作左键处理；`button === 2` 等非左键会被忽略。

**可选测试钩子（非必须，PRD 第 7 节建议）**

`window.__app`：

| 成员 | 说明 |
| --- | --- |
| `getStrokes()` | 返回笔画数组 `[{color, points:[{x,y},…]}]`（引用，只读使用） |
| `getStrokeCount()` | 当前笔画数 |
| `getCurrentColor()` / `selectColor(color)` | 当前/设置画笔颜色，`color ∈ blue|green|orange` |
| `undo()` / `clear()` / `redraw()` | 与按钮等价 |
| `getRedoStack()` / `redo()` / `exportPNG()` | 仅重做版：重做栈（整笔数组）、重做、导出并返回 data URL |
| `hasRedo` | 核心版 `false`，重做版 `true` |

## 6. 实现要点（对照 AC）

- **AC-A1-02**：`mousedown` 创建一笔（`strokes.push`），`mousemove` 仅在 `isDrawing && currentStroke` 时追加点；`mouseup` 置 `isDrawing=false`、`currentStroke=null`，此后 `mousemove` 不再追加线段。一笔 = 一个 `{color, points[]}`，撤销/重做都以整笔为单位。
- **AC-A1-03**：`COLORS = {blue:'#3b82f6', green:'#22c55e', orange:'#f97316'}`；`selectColor()` 同步 `.selected` 类与 `aria-pressed`；新笔记录所选 `color`。
- **AC-A1-04**：`undo()` 执行 `redoStack.push(strokes.pop())`（核心版直接 `strokes.pop()`），随后 `redraw()`。
- **AC-A1-05**：`redraw()` = `clearRect` 整张画布 → 填充白底 → 按 `strokes` 顺序逐笔 `stroke()`。**不做任何局部擦除**（源码中无 `destination-out`、无局部 `clearRect`），因此先画的线在交点处始终完整、颜色正确。
- **AC-A1-06**：`clearAll()` 清空 `strokes`、`redoStack`（重做版）、`currentStroke`、`isDrawing` 后 `redraw()`。
- **AC-A1-07**：空画布点撤销 → `strokes.length === 0` 直接 `redraw()` 并返回 `false`，无异常。
- **AC-A1-09（重做版）**：`exportPNG()` 调用 `canvas.toDataURL('image/png')`，创建 `<a download="白板.png" href=dataURL>` 插入 `document.body` 并 `click()`，随后移除；空画布也会导出白底 PNG，不报错。
- **NFR-A1-03**：`canvas.width = cssWidth * dpr`、`canvas.height = cssHeight * dpr`，`ctx.setTransform(dpr,0,0,dpr,0,0)` 后按 CSS 像素坐标绘制；`resize` 时重算尺寸并 `redraw()`，笔画按逻辑坐标保存不会错位。

### 数据模型

```js
strokes = [
  { color: 'blue', points: [ {x: 12.5, y: 40}, {x: 13.1, y: 42.3}, ... ] },
  ...
]
```

坐标是画布 CSS 像素（相对画布左上角）。每笔点数不限；只点一下不移动会记录 1 个点，重绘时画成一个圆点（仍算一笔）。

## 7. 设计取舍与已知限制

1. **重做栈在"撤销后新画一笔"时清空**（PRD 第 5 节要求）：`startStroke()` 里执行 `redoStack = []`。这是常见线性撤销栈语义：一旦撤销后另起新笔，被撤销的分支即不可再重做。
2. **清空也清空重做栈**：`清空白板` 后不能重做回清空前的笔画（清空是不可撤销操作）。
3. **只在 `mouseup` 结束笔画**：鼠标移出画布（`mouseleave`）不结束当前笔，移回后继续连线；在画布外松开（`window` 监听）同样结束。这是为了支持"拖出画布再拖回"的连续笔画；对应 PRD 第 5 节"mouseup 在画布外发生也应结束当前笔"。
4. **右键/中键不画**：`mousedown` 中 `button !== 0` 直接返回（`button` 为 `undefined` 时按左键处理，便于仿真派发）。
5. **无笔宽/笔压调节、无云同步、无移动端专项优化**（PRD"不做"清单）。
6. **导出 PNG 的背景**：导出的是画布当前位图（白底 + 笔画），与屏幕看到的一致；dp 下导出分辨率即 `canvas.width × canvas.height`（含 devicePixelRatio）。
7. **`toDataURL` 在个别浏览器对超大画布可能抛异常**：本实现未捕获（画布由 CSS 尺寸 × dpr 决定，正常桌面尺寸安全）；空画布导出已验证不报错。
8. **未在真实浏览器中做自动化交互验证**（本次交付环境无头浏览器不可用）：本目录行为通过静态源码检查 + 逻辑复核，界面效果建议按下方"手工验收步骤"在 Chrome/Edge 中过一遍。

## 8. 手工验收步骤（对应 PRD 第 3 节 AC）

1. 打开 `白板.html`：可见标题"随手白板"、三色圆点、撤销/清空按钮、白色画布（AC-A1-01）。
2. 按住鼠标画一笔并松开；再画一笔：笔画数依次为 1、2（AC-A1-02）。
3. 选绿色画一条与蓝色线相交的线 → 交点处蓝线完整无缺口（AC-A1-05）。
4. 点 `撤销`：绿色整笔消失、蓝线完整；再点一次：蓝线消失、画布为空（AC-A1-04/05）。
5. 空画布继续点 `撤销`：按钮置灰、无报错（AC-A1-07）。
6. 画 3 笔 → `清空白板` → 画布为空 → 再画一笔正常（AC-A1-06）。
7. 打开 `白板_重做版.html`：画 3 笔 → 撤销 2 次（剩 1 笔）→ 重做 1 次（回到 2 笔）；再撤销 1 次后新画一笔，`重做` 按钮置灰（重做栈清空）（AC-A1-08）。
8. 点 `导出 PNG`：浏览器下载 `白板.png`，打开与屏幕一致（AC-A1-09）。

## 9. 回退 / 重生成

- 本目录交付物为手写静态 HTML，无生成脚本；回退 = 用版本库（如 git）恢复上一版文件，或按本 README 第 6 节实现要点重写。
- 自检：运行 `python 04_开发交付/_dev_selfcheck/selfcheck.py`（会重新检查两个 HTML 的无外链与关键选择器）。
