# ohctl（本组 fork）

这是本组实现的课堂实验 VM 自动化 CLI，走受限 helper 完成需要 root 的网桥、TAP、DHCP 和 QEMU 操作，避免把账号密码交给 Agent。

## 文件对应

- `ohctl`：学生侧 CLI；
- `ohctl-helper`：受限特权 helper；
- `scripts/install-ohctl-helper.sh`：安装 helper 并写入专用 sudoers 规则；
- `skills/oh-lab/SKILL.md`：配合 ohctl 使用的 oh-lab Skill。

## 安装

在实验账号下，将本目录的三项文件放回课程仓库对应位置，然后执行：

```bash
chmod +x ohctl ohctl-helper scripts/install-ohctl-helper.sh
sudo bash scripts/install-ohctl-helper.sh
./ohctl --help
```

安装脚本原设计面向 `stu01`～`stu08`，会安装 `/usr/local/sbin/ohctl-helper` 并添加专用免密规则。不要在非本组账号或非实验机上执行。

## 已实现范围

本快照支持 `net`、`dhcp`、`tap`、`vm` 子命令（创建/检查网桥、预留地址、创建 TAP、启动并等待 VM、检查 VM 状态）。它**不包含** `device/app` 子命令；应用构建与部署在本包中使用 `.cache/my-flower/build.py` 和 HDC，见 `skills/oh-app/SKILL.md`。如提交环境要求使用 `ohctl app build/install/launch`，需要在当前 fork 中补齐这些命令。
