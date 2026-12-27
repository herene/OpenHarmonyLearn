# my-flower

Day 2 击鼓传花 ArkTS 客户端。包名 `com.eduoh.network`，入口 Ability `EntryAbility`，标签 `击鼓传花`。

## 源码位置

课程要求学生工程位于 `~/eduoh/.cache/my-flower`。本包保留：

- `entry/src/main/ets/pages/Index.ets`：完整页面、轮询、传花与状态展示逻辑；
- `entry/src/main/ets/entryability/EntryAbility.ets`：入口 Ability；
- `entry/src/main/resources/`：应用图标、花图片与页面资源；
- `AppScope/`：包名、版本、应用级图标；
- `signature/`：本地签名所需的 profile 与证书链文件；
- `build.py`：课程 SDK / Hvigor 构建与签名脚本。

## 构建

在实验机的课程仓库中执行：

```bash
cd ~/eduoh/.cache/my-flower
python3 build.py
```

脚本会复用或准备课程预置的 Hvigor 依赖，使用 API 18 SDK、Hvigor 3.0.2 和课程签名材料，生成：

- `dist/my-flower-signed.hap`
- `dist/build-info.json`（提交包内根据实际产物补充）
- `logs/build.log`

本次产物：152830 字节，SHA-256
`ca4e401dc4bf94c5bdce1c3896d6b0cf6f57e56b92b5e292cf55a0446ac5b8e6`。

## 安装

使用当前实验环境提供的 HDC 目标，逐台执行（端口 55555 通常由主机隧道映射到 127.0.0.1:55556～55561）：

```bash
export LD_LIBRARY_PATH=/opt/oh-lab
/opt/oh-lab/hdc -t "$TARGET" install -r dist/my-flower-signed.hap
/opt/oh-lab/hdc -t "$TARGET" shell \
  "aa force-stop com.eduoh.network; aa start -a EntryAbility -b com.eduoh.network"
```

## 运行说明

- 页面默认服务地址是本组 VM1 上的 `http://192.168.122.11:8080`，可在“连接设置”中修改。
- 客户端每 800ms 请求一次 `GET /state`，并保持上一次请求未完成时不并发发送。
- 持花设备点击后会提交 `{session, round}` 到 `POST /pass`；`409` 会触发状态刷新。
- 服务端识别玩家身份使用的是请求源 IP，不是客户端在请求体里声明的 IP。
