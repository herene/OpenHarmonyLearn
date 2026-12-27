# 双人井字棋（distributed-tic-tac-toe）

OpenHarmony 两台设备上的分布式双人井字棋示例，对应 `day4.pdf` 第 62–65 页。

## 已实现

- 设备发现、绑定与设备列表
- 向已绑定设备发起邀请；邀请方执 `X` 并先手，接受方执 `O`
- 落子通过远程 `Want` 在两台设备之间同步
- 横、竖、斜线三连判胜，棋盘填满判平局
- 获胜整行高亮，并按本机视角显示胜负
- 邀请方可以“再来一局”，接受方等待新一局
- “同步棋盘”“离开对局”和设备重绑入口

## 工程信息

- Bundle Name：`com.demo.tictactoe`
- 入口页面：`entry/src/main/ets/pages/GameHome.ets`
- 设备管理：`entry/src/main/ets/model/RemoteDeviceManager.ets`
- 应用图标为本工程生成的井字棋图标

## 本次生成的 HAP

```text
entry/build/default/outputs/default/entry-default-signed.hap
```

- 大小：309178 字节
- SHA-256：`3E16364266C2363998CB20E4DE3C4FB5DDA9C954EFD52CFD62C886EA4426D8A4`
- 签名：使用 OpenHarmony SDK 的本地调试证书链与 `com.demo.tictactoe` 的 profile 签名
- 两台设备必须安装**同一份** HAP，才能真正互相拉起并同步

## 使用步骤

1. 两台开发板连接同一 Wi-Fi、开启蓝牙并解锁。
2. 两台设备安装该 HAP，打开“双人井字棋”，允许“多设备协同”权限。
3. 在设备列表中搜索并绑定对方设备。
4. 在“已绑定”中选择对方并点击“邀请”。
5. 对方接受邀请后，邀请方执 X 先落子。
6. 对局结束后，邀请方可点击“再来一局”。

## 重新构建

命令行构建使用 DevEco Studio 自带的 hvigor 和 JBR：

```powershell
cd F:\work\OpenHarmony\20261217\OH-training-2026-12\distributed-tic-tac-toe
$env:JAVA_HOME = 'D:\Huawei\DevEco Studio\jbr'
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
& 'D:\Huawei\DevEco Studio\tools\hvigor\bin\hvigorw.bat' assembleHap `
  --mode module -p product=default -p module=entry@default `
  -p buildMode=debug --no-daemon
```

当前 `build-profile.json5` 不包含签名配置，所以 hvigor 会生成 `entry-default-unsigned.hap`。
本次签好名的 HAP 已保存在 `entry-default-signed.hap`。

签名材料位于 `.signing/`，其中 `signing.p12` 来自 SDK 调试证书链，`profile.p7b` 是本工程 `com.demo.tictactoe` 专用 profile。

> 提交包说明：为避免携带个人调试签名材料，本提交包未收录 `.signing/`。已签名的 HAP 已单独放在 `../../HAP/distributed-tic-tac-toe-signed.hap`；重新编译时请在 DevEco Studio 中配置自己的签名。
