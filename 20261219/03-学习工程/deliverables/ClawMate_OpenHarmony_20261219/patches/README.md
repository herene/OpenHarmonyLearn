# 历史差异补丁（脱敏、只读审计用）

这些文件由本机 Git 历史生成，用于说明版本/fork 的改动范围，**不是可直接 `git apply` 的交付补丁**：

- 原始课程默认模型 Key、签名脚本密码已替换为 `xxxx`；
- 二进制资源、旧 HAP、截图等已排除，仅保留文本源码/文档差异；
- 脱敏后的 `source/` 与原始提交的差异见根目录 `交付总结.md` §2、§4。

| 文件 | 范围 |
| --- | --- |
| `01-upstream-main-to-baseline.patch` | 上游 `1b4e3fc` → 交付基线 `db0ebb8`（OH 迁移 + DSH 接入） |
| `02-baseline-to-ui-merged.patch` | `db0ebb8` → UI 合并版 `e652123`（文本代码/文档差异；图标/HAP 见 `release/` 与 `evidence/ui-redesign/`） |
| `03-baseline-to-deepseek-experiment.patch` | `db0ebb8` → DeepSeek 实验分支 `78fa4d3`（独立、未合并） |

精确提交谱系见 `VERSION.json` 与 `交付总结.md`。
