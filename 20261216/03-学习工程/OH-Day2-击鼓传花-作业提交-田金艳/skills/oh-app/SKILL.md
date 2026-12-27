---
name: oh-app
description: 编译打包课堂 ArkTS 应用并把同一份 HAP 安装到本组多台 OpenHarmony 设备。用于修改 .cache/my-flower、构建签名包、批量安装启动、截图并核对启动结果。
---

# oh-app

工作目录 `/home/stu05/eduoh`。学生工程 `.cache/my-flower`，包名 `com.eduoh.network`，入口 Ability `EntryAbility`。

## 开始前

- 确认工程路径、桥名和目标设备名单；设备不明确时先用 oh-lab 的 `vm list` 查清，仍不确定就询问用户。
- 只修改 `.cache/my-flower`，不要改 `source/`、`vibe-app/` 或其他组的资源。
- 只构建一次签名包，之后所有目标设备复用同一个 HAP。

## 构建（一次）

- 本实验使用工程内的构建脚本：
  `cd ~/eduoh/.cache/my-flower && python3 build.py`
  产物为 `dist/my-flower-signed.hap`。
- 如果当前版本的 `ohctl` 已实现 `app build`，也可使用
  `./ohctl app build .cache/my-flower`，并读取 `dist/build-info.json`。
- 编译失败就停止，先看 `logs/build.log` 的第一条错误；不要安装上一次的旧包。

## 部署（逐台）

- 使用当前环境实际提供的 HDC 目标（设备端口为 55555；主机转发目标和端口以本机隧道为准）。
  `export LD_LIBRARY_PATH=/opt/oh-lab`，HDC 可执行文件为 `/opt/oh-lab/hdc`。
- 逐台确认设备 IP 和实例对应关系后执行：

```bash
"$HDC" -t "$TARGET" install -r dist/my-flower-signed.hap
"$HDC" -t "$TARGET" shell "aa force-stop com.eduoh.network; aa start -a EntryAbility -b com.eduoh.network"
```

- 安装报错时保留现场，先查日志，不要自行卸载应用或删除虚拟机磁盘。

## 验收（逐台）

- 核对启动日志、应用进程和画面（可用 `snapshot_display` 截图或在 VNC 中查看）。
- 页面应显示本机 IP、轮次、持花人；只有持花设备可以点击。
- 在服务端日志确认该设备的 `GET /state` 请求；在服务端或 VNC 中核对点击后的状态变化。
- 逐台汇报设备名、IP、安装/启动结果、界面和日志；不能自动验证的项目要明确说明。
