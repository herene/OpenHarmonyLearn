# 04_开发交付 · 总说明

本目录由**开发子 Agent** 写入；主 Agent 只读验收，不在此改代码。

| 文件夹 | 题目 | 交付文件 |
| --- | --- | --- |
| `A1_随手白板/` | 可撤销的随手白板 | `白板.html`（核心）、`白板_重做版.html`（重做+PNG 导出）、`README.md` |
| `A2_便签墙/` | 可搜索的便签墙 | `便签墙.html`、`README.md` |
| `A3_计算器/` | 带历史记录的计算器 | `计算器.html`、`README.md` |
| `B1_曲线海报/` | 绘制李萨如曲线海报 | `相位之舞.svg`、`相位之舞_5x4.svg`、`make_svg.py`、`README.md` |
| `B2_实验汇报/` | 制作三页实验汇报 | `分形渲染实验汇报.pptx`、`分形渲染实验汇报_深色主题.pptx`、`make_pptx.py`、`README.md` |
| `B3_手机支架/` | 建立桌面手机支架模型 | `手机支架.html`、`支架渲染图.png`、`make_stand.py`、`README.md`（可选 `手机支架.stl`） |

## 为什么不是 `index.html` / `phase.svg`

课件的文件名（`index.html`、`phase.svg`、`stand.html`）是单题操作时的命名；本工作流把 6 题放在同一工作区内归档，同名会互相覆盖。因此按题目分文件夹并中文化命名，内容完全自包含；各题 README 会给出"如需按课件命名，重命名即可"的提示。

## 打开方式

- HTML/SVG：双击用 Edge/Chrome 打开（离线）。
- PPTX：PowerPoint / WPS 打开；也可用 python-pptx 重新读取验证。
- PNG：图片查看器打开。
- 生成脚本：`python make_svg.py` / `make_pptx.py` / `make_stand.py`（参数见各 README）。
