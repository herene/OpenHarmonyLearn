# 阿澈井字棋

一款蓝白磨砂风格的 OpenHarmony 双模式井字棋，包名 `com.demo.tictactoe`。

## 功能

- 单机对练：玩家执 X 先手，电脑执 O；端侧极大极小搜索与 α-β 剪枝，即时取胜、堵截、设伏，终局高亮获胜连线。
- 附近对战：同一 Wi-Fi、打开蓝牙，搜索并绑定附近同伴，邀请与接受、落子自动同步、胜负同步、再来一局与离开。
- 状态带版本信息（round、revision、moveCount），只接受更新的状态，支持同步 / 重试。
- 蓝白半透明玻璃卡片、磨砂棋盘与自绘棋子；两套品牌图标均使用先生的个人标识。

## 源码入口

- 用 DevEco Studio 打开 `源码/distributed-tic-tac-toe`。
- 界面：`entry/src/main/ets/pages/Index.ets`。
- 单机 AI：`entry/src/main/ets/model/SoloEngine.ets`。
- 对局规则：`entry/src/main/ets/model/GameEngine.ets`。
- 附近设备与对局协议：`entry/src/main/ets/model/NearbyDeviceManager.ets`、`model/GameBridge.ets`、`common/Constants.ets`。


## 编译产物

- 文件：`编译产物/阿澈井字棋-1.0.0-signed.hap`
- 大小：585,172 字节
- SHA-256：`f24b2e8c8a78814984433590a549c63d6337bfbb016bfcb7cb72f6deecfc37d3`
- 这是最终签名后的 HAP，可直接用 hdc 或开发板上的安装工具安装；安装命令示例：`hdc install -r 阿澈井字棋-1.0.0-signed.hap`。
- 安装包的原始输出名为 `entry-default-signed.hap`，收录时为了方便区分改成了上面的名字，文件内容没有改动。

## 打包说明

- 保留了源码、资源、测试代码、工程配置和依赖锁定文件。
- 没有收录 `.git`、`.hvigor`、`build`、`oh_modules` 目录和本机专用的 `local.properties`。
- 源码中的本机调试签名配置已经剔除，重新编译前请在 DevEco Studio 中配置自己的签名。
- 开发环境：OpenHarmony 6.1 LTS，工程 SDK 版本见 `源码/distributed-tic-tac-toe/build-profile.json5`。
