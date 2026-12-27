# A2 可搜索的便签墙 —— 交付说明

> PRD：`03_PRD/A2_便签墙/PRD-A2.md`　提示词：`02_提示词/A2_提示词.md`　题目来源：PPT 第 62 页

## 1. 文件清单与用途

| 文件 | 用途 |
| --- | --- |
| `便签墙.html` | 单文件离线便签墙：新增 / 编辑 / 删除 + localStorage 持久化 + 搜索 + 最近修改栏 |
| `README.md` | 本说明 |

`便签墙.html` 为**单文件、内联 CSS/JS、无外链**（无 `http://`/`https://`、无外部 `<script src>`/`<link href>`、无 CDN、无网络字体），`file://` 双击即可打开。

## 2. 打开方式

- 直接双击 `便签墙.html`（Chrome / Edge 推荐）。
- 若浏览器在 `file://` 下禁用 `localStorage`，页面仍可正常使用（内存中维持数据），顶部会出现黄色提示条"本次不会保存（刷新后会丢失）"。要稳定持久化，建议用本地预览（VS Code Live Server 等）或任意静态服务器打开；详见第 7 节。

## 3. 操作说明

1. **新建**：点右上角 `+ 新建便签` → 在弹层表单中填标题、正文 → 点 `保存`（或回车）→ 新便签卡片出现在列表。表单为**新增与编辑共用**（`#note-form`），隐藏域 `input[name=id]` 为空 = 新增。
2. **编辑**：点某张便签卡片上的 `编辑` → 表单回填该条内容 → 修改后 `保存`。按 `id` 定位，**即使有两条同名便签，也只改被点的那一条**。
3. **删除**：点卡片上的 `删除` → 该条从列表和存储中移除，其余不变。删除最后一条后列表为空并显示空态。
4. **搜索**：在顶部搜索框输入关键字，实时过滤（标题 **或** 正文包含关键字即显示，不区分大小写）；清空关键字恢复显示全部；无结果时显示"没有找到匹配的便签…"。
5. **最近修改栏**：右侧按 `updatedAt` 倒序列出最近 3 条（标题 + 正文摘要，摘要截断至 40 字）；不足 3 条时有几条列几条；新建 / 编辑 / 删除后自动同步。
6. **点击"最近修改"摘要**：定位并高亮对应便签卡片（滚动到可视 + 橙色高亮 1.6 秒），**同时打开该条的编辑框**（可取消）。若该便签正被搜索过滤隐藏，会先清空搜索再定位。
7. **取消**：表单内 `取消` 或点击弹层外的遮罩关闭表单，不改数据。

## 4. 核心 / 拓展区分

| 能力 | 类别 | 说明 |
| --- | --- | --- |
| 新增 / 编辑 / 删除 | 核心 | AC-A2-02/03/04 |
| localStorage 持久化、刷新恢复 | 额外要求 | AC-A2-05 |
| 按标题或正文搜索 | 额外要求 | AC-A2-06 |
| 唯一 id、同名只改选中那条 | 额外要求 | AC-A2-07 |
| 最近修改栏（最新 3 条） | 拓展 | AC-A2-08/10 |
| 点击摘要定位 / 打开原文 | 拓展 | AC-A2-09 |

## 5. localStorage 约定（NFR-A2-02）

- **键名固定：`noteWall.v1`**（源码常量 `STORAGE_KEY = 'noteWall.v1'`）。
- 存储值为 **JSON 数组**，每个元素：

```json
{
  "id": "n-m0x1abc-1-k3f9zq",
  "title": "灵感",
  "body": "甲",
  "createdAt": 1765770000123,
  "updatedAt": 1765770000124,
  "color": "#fff7c2"
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | string | 唯一 id：`n-` + 时间戳(36 进制) + 序号 + 随机串；编辑/删除/最近修改一律按 `id` 定位 |
| `title` | string | 标题（可为空字符串） |
| `body` | string | 正文（可为空字符串） |
| `createdAt` | number | 首次创建时间（ms 时间戳，单调递增，保证"最近修改"排序稳定） |
| `updatedAt` | number | 最后修改时间（ms 时间戳）；每次保存刷新 |
| `color` | string | 卡片底色（`#rrggbb`，按 id 散列自动分配，不是用户输入） |

- **加载兼容**：除 JSON 数组外，也兼容被包装成 `{"notes":[...]}` 或单个对象的旧数据；缺 `id` 的条目会被补发新 id，缺 `title/body` 的按空字符串处理，坏数据整体被忽略而不报错。
- **写入**：每次新增/编辑/删除后 `JSON.stringify(notes)` 写回 `noteWall.v1`。

## 6. DOM 约定（与 PRD 第 6 节一致）

| 元素 | 选择器 | 说明 |
| --- | --- | --- |
| 新建按钮 | `#btn-new` | 文本 `+ 新建便签` |
| 搜索框 | `#search-input` | `input[type=search]`，监听 `input` 实时过滤 |
| 最近修改容器 | `#recent-list` | `<ul>`；每项为 `li > button.recent-item[data-id]`，内含 `.recent-title`、`.recent-snippet` |
| 便签容器 | `#note-list` | 每张卡片为 `article.note-card[data-id]`，内含 `.note-title`、`.note-body` |
| 编辑 / 删除 | `.btn-edit` / `.btn-delete` | 每张卡片各一个，均带 `data-id`；点击由 `#note-list` 事件委托处理 |
| 表单 | `#note-form` | `<form>`，含 `input[name=title]`、`textarea[name=body]`、隐藏域 `input[name=id]`、`button#btn-save[type=submit]`（文本"保存"）、`button#btn-cancel`（文本"取消"） |
| 表单弹层（遮罩） | `#note-form-backdrop` | 打开时加 `.show` 类（`display:flex`）；点击遮罩空白处关闭 |
| 表单标题 | `#form-title` | 新增时"新建便签"，编辑时"编辑便签" |
| 表单错误提示 | `#form-error` | 标题与正文都为空时显示"请至少填写标题或正文中的一项。" |
| 空态 | `#empty-state` / `#search-empty` | 无便签 / 搜索无结果；无内容时加 `.hidden` 类 |
| 计数 | `#note-count` | 便签总数 |
| 存储降级提示 | `#storage-banner` | localStorage 不可用时加 `.show` 显示 |
| 最近修改空态 | `#recent-empty` | 无记录时显示 |

**交互要点（便于测试用仿真 DOM 驱动）**

- **新增与编辑走同一个表单**：先点 `#btn-new`（或 `.btn-edit`）→ 填 `#note-form input[name=title]` / `textarea[name=body]` 的值 → 派发 `submit`（或点 `#btn-save`）→ 保存后表单关闭、列表与最近修改同步重渲染。
- 表单 `submit` 事件里调用了 `preventDefault()`，所以直接 `form.dispatchEvent(new Event('submit'))` 或 `requestSubmit()` 均可。
- 列表/最近修改均用**事件委托**绑定在容器上，重渲染后无需重新绑定；`.btn-edit` / `.btn-delete` 的点击通过 `closest()` 定位所属便签的 `data-id`。
- `DOMContentLoaded`（若文档已加载完则立即）读取 `noteWall.v1` 并渲染 —— 重新加载脚本 / 刷新页面都会从存储恢复。
- 可选钩子 `window.__app`：`getNotes()`、`addNote(title, body)`、`editNote(id, title, body)`、`deleteNote(id)`、`openForm(id|null)`、`closeForm()`、`render()`、`reload()`（重新从 localStorage 读取）、`STORAGE_KEY`。

## 7. 边界与错误处理

- **空标题 / 空正文**：允许只填其一保存（另一项显示为空）；两者都为**空**时拒绝保存并在 `#form-error` 提示"请至少填写标题或正文中的一项。"，不崩溃。
- **同名便签**：编辑始终按 `data-id` / 隐藏域 `id` 定位，不按标题查找。
- **搜索**：空字符串显示全部；无命中显示空态；关键字前导/尾随空格会被 `trim()`。
- **localStorage 降级**：`loadNotes()` / `saveNotes()` 都包在 `try/catch` 中；页面初始化用 `probeStorage()` 探测（写一个临时键再删掉），不可用时 `#storage-banner.show`、`localStorageAvailable=false`，数据仅保存在内存（当次会话有效）。不抛未捕获异常。
- **删除最后一条**：`#note-list` 为空、`#empty-state` 显示、`#recent-list` 清空并显示"暂无记录"。
- **`file://` 限制**：部分浏览器/隐私模式对 `file://` 页面禁用 `localStorage`（抛出 `SecurityError`）——已按上述降级处理；建议用本地服务器验证持久化（AC-A2-05）。

## 8. 已知限制

1. 未做多用户云同步、富文本、拖拽排序、标签分类（PRD"不做"）。
2. 卡片宽度固定 220px 自动换行排列，不是瀑布流；长正文卡片内截断 4 行（鼠标悬停可看 `.note-body` 的完整 `textContent`，数据本身完整）。
3. `updatedAt` 用 `Date.now()` 并做单调递增修正，极端情况下同一毫秒内连续修改的先后顺序以写入顺序为准。
4. 搜索为简单的 `indexOf` 子串匹配，不懂拼音/模糊匹配。
5. "点击最近修改"同时做"滚动高亮 + 打开编辑框"；`scrollIntoView` 在部分旧环境不支持 `{behavior}` 对象时退化为默认滚动（不会报错）。
6. **未在真实浏览器中做自动化交互验证**（本次交付环境无头浏览器不可用）；行为经静态源码检查与逻辑复核，建议按第 10 节手工过一遍。

## 9. 手工验收步骤（对应 PRD 第 3 节 AC）

1. 打开 `便签墙.html`：可见标题、搜索框、`+ 新建便签`、空态提示（AC-A2-01）。
2. 点 `+ 新建便签`，标题"灵感"，正文"甲"，保存 → 列表出现该卡片（AC-A2-02）。
3. 再建一条标题"灵感"、正文"乙"（AC-A2-07 前置）；再建一条"购物清单"。
4. 点"甲"那条的 `编辑`，把正文改为"甲-已修改"，保存 → 只有"甲"变了，"乙"不变，其余不变（AC-A2-03/07）。
5. 刷新页面（F5）→ 便签集合与内容不变（AC-A2-05；若顶部出现黄色提示条，说明当前浏览器 `file://` 禁用 localStorage，请换本地服务器/Chrome 再试）。
6. 搜索框输入"甲" → 只显示命中的便签；输入"不存在" → 空态提示；清空 → 全部恢复（AC-A2-06）。
7. 右侧"最近修改"首条应为最后修改的那条，共最多 3 条；点第 2 条 → 对应卡片高亮并打开编辑框（AC-A2-08/09）；新建/编辑/删除后立即更新（AC-A2-10）。
8. 点某条 `删除` → 该条消失且最近修改同步；删光后显示空态（AC-A2-04）。

## 10. 回退 / 重生成

- 本目录交付物为手写静态 HTML，无生成脚本；回退 = 用版本库恢复上一版 `便签墙.html`。
- 自检：运行 `python 04_开发交付/_dev_selfcheck/selfcheck.py`（检查无外链、关键 id/class、`noteWall.v1` 键等）。
- 清空数据：在浏览器控制台执行 `localStorage.removeItem('noteWall.v1')` 后刷新。
