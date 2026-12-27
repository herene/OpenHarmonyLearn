# OH Day 4 作业提交：音频播放器完善 + 分布式井字棋

- **课程**：OpenHarmony 培训 · Day 4（2026-12-17）
- **二人组**：**田金艳、郝嘉煜**
- **协作说明**：本组配合组员**张一**完成其「阿澈井字棋」的展示与录屏；该项在 `03-协作材料-张一/` 单独列出。
- **提交形式**：代码 + 截图/录屏；HAP 作为可直接运行的构建产物一并提供。

## 一、提交内容总览

| 作业部分 | 代码 | 构建产物 | 截图/录屏 |
| --- | --- | --- | --- |
| 第一部分：音频播放器 | `01-音频播放器/源码/audio-player-demo/` | `01-音频播放器/HAP/audio-player-demo-signed-20261217.hap` | `01-音频播放器/截图/`（6 张） |
| 第二部分：分布式井字棋（本组） | `02-分布式井字棋/本组-双人井字棋/源码/distributed-tic-tac-toe/` | `02-分布式井字棋/本组-双人井字棋/HAP/distributed-tic-tac-toe-signed.hap` | `02-分布式井字棋/本组-双人井字棋/截图/`（2 张）+ `04-录屏/` 中的井字棋录屏 |
| 协作记录：张一「阿澈井字棋」 | `03-协作材料-张一/阿澈井字棋_源码与安装包(1).zip` | 包含在原始 zip 中 | `03-协作材料-张一/阿澈井字棋-界面.jpeg` + `04-录屏/` 中的协作录屏 |

> 二人组主提交为前两部分；`阿澈井字棋` 是配合张一完成展示、录屏的协作材料，单独存放，避免与本组主工程混淆。

## 二、第一部分：完善音频播放器

### 2.1 完成情况

在课程 `audio-player-demo` 基础上完成了：

- **Apple Music 风格 UI**：近黑背景、大封面、单一 Apple Music 红强调色、inset grouped 卡片、毛玻璃底部播放坞、自绘播控图标、深色系统栏。
- **播放模式**：顺序播放、单曲循环、随机播放，模式按钮循环切换；歌曲结束按所选模式自动处理，手动下一首在单曲循环下仍继续切歌。
- **可拖动进度条**：点击定位、拖动预览、松手 seek；进度与 `PlayerManager.currentTime` 同步。
- **收藏持久化**：封面和播放队列双入口 ♥/♡，使用 `Preferences` 保存，强制停止后重开仍保留。
- **睡眠定时**：15/30/60 分钟预设、剩余时间显示、关闭定时、到点自动暂停。
- **跨设备接续修复**：接收端按对方发来的 `playIndex + currentTime` 真正接续播放；修复热启动只收到信息不播放，以及冷启动时播放器尚未就绪导致播放失败的问题。
- **歌单**：内置 4 首歌，顺序为 Calm Piano、Emotional Piano、Twinkle Lullaby、Two Tigers。
- **应用图标**：紫色渐变 + 白色双音符，已同步桌面图标、分层图标和启动页图标。

主要源码入口：

- `entry/src/main/ets/pages/PlayerHome.ets`：页面、状态、收藏、睡眠、设备计数和接续入口
- `entry/src/main/ets/model/PlayerModel.ts`：AVPlayer、模式切换、seek、播放器就绪等待
- `entry/src/main/ets/view/ProgressBar.ets`：可拖动进度条
- `entry/src/main/ets/view/ControlBar.ets`：自绘播控、模式切换、Dock 收藏
- `entry/src/main/ets/view/SongList.ets`：队列与收藏
- `entry/src/main/ets/common/FavoriteStore.ts`：Preferences 持久化
- `entry/src/main/ets/common/MusicStyle.ets`：Apple 风格视觉令牌
- `entry/src/main/ets/common/Global.ts`：恢复播放通的全局回调
- `entry/src/main/ets/entryability/EntryAbility.ets`：接收 `onNewWant` 的恢复快照
- `entry/src/main/ets/model/RemoteDeviceModel.ts`：设备发现、绑定与远程 Want

### 2.2 接续播放修复说明

接续快照字段为 `RemoteRestoreInfo`：

```ts
class RemoteRestoreInfo {
  shouldContinue: boolean;
  playIndex: number;
  currentTime: number;
}
```

修复后的流程：

1. `onCreate`（冷启动）或 `onNewWant`（应用已在运行）收到 `restoreInfo`。
2. `EntryAbility` 将快照交给 `Global.receiveRestoreInfo()`，由全局接续回调立即通知当前页面；`EntryAbility` 不再只弹提示框。
3. 页面消费 `shouldContinue`，按收到的 `playIndex` 找到歌曲，并把收到的 `currentTime` 传给 `PlayerManager.playIndex()`。
4. 若冷启动时 AVPlayer 还没创建完成，播放请求先挂起，等播放器创建后再播放；在 `PREPARED` 状态先 seek 到 `currentTime`，再 `play()`。
5. 两端必须安装同一版 HAP，歌单顺序必须一致；否则 `playIndex` 无法对应到同一首歌。

### 2.3 构建与验证

- Hvigor 构建：`BUILD SUCCESSFUL`
- HAP 安装：设备 `510101...ac00` 安装成功
- 已验证：
  - 播放/暂停、回到开头、下一首
  - 顺序/单曲循环/随机播放切换
  - 进度条点击与拖动
  - 收藏在强制停止、重新打开后保留
  - 睡眠定时 15 分钟倒计时与关闭
  - 冷启动恢复：`index=2, currentTime=15000`，实际接到 Twinkle Lullaby 约 15 秒处
  - 热启动恢复：`index=3, currentTime=20000`，实际切到 Two Tigers 约 20 秒处
- 说明：端到端接续通过本机注入等价 `Want` 参数验证了冷/热两条路径；真实双机联调需要两端使用同一份四首歌 HAP。
- 说明：睡眠定时到期自动暂停逻辑已写入；实测了倒计时和关闭，未真实等待满 15 分钟。

HAP 信息：

```text
audio-player-demo-signed-20261217.hap
大小：12,240,403 字节
SHA256：9FA77042DA1322B3834C9C1C5DBC4C98A303DD42F75D959A3D03953A67A93C02
```

### 2.4 截图

![播放器主界面](01-音频播放器/截图/01-播放器主界面.jpeg)

![队列、跨设备与睡眠定时](01-音频播放器/截图/02-队列-跨设备-睡眠定时.jpeg)

其余截图：

- `01-音频播放器/截图/03-设备列表.jpeg`
- `01-音频播放器/截图/04-下一首状态.jpeg`
- `01-音频播放器/截图/05-冷启动接续-第3首约15秒.jpeg`
- `01-音频播放器/截图/06-热启动接续-第4首约20秒.jpeg`

## 三、第二部分：开发分布式井字棋

### 3.1 本组主工程

工程：`02-分布式井字棋/本组-双人井字棋/源码/distributed-tic-tac-toe`

- Bundle Name：`com.demo.tictactoe`
- 应用名：双人井字棋
- 两台设备连接同一 Wi-Fi、开启蓝牙并解锁，安装同一份 HAP，允许“多设备协同”权限。
- 通过附近设备列表搜索、绑定对方设备。
- 向已绑定设备发起邀请：邀请方执 `X` 并先手，接受方执 `O`。
- 落子通过远程 `Want` 在两台设备间同步，横/竖/斜三连判胜，满盘判平局。
- 支持再来一局、同步棋盘、离开对局等操作。

田金艳、郝嘉煜两人均完成井字棋部分的实现与双机演示；相关录屏见 `04-录屏/2026-12-17_165839_双人井字棋与音频联调.mp4`，约 `02:30` 起为双人井字棋画面。

HAP 信息：

```text
distributed-tic-tac-toe-signed.hap
大小：309,178 字节
SHA256：3E16364266C2363998CB20E4DE3C4FB5DDA9C954EFD52CFD62C886EA4426D8A4
```

截图：

![双人井字棋设备发现](02-分布式井字棋/本组-双人井字棋/截图/01-设备发现.jpeg)

![双人井字棋棋盘](02-分布式井字棋/本组-双人井字棋/截图/02-棋盘.jpeg)

### 3.2 协作记录：张一的「阿澈井字棋」

- 按小组说明，本组配合组员张一完成其「阿澈井字棋」的界面展示和录屏。
- 原始源码与安装包：`03-协作材料-张一/阿澈井字棋_源码与安装包(1).zip`
- 界面截图：`03-协作材料-张一/阿澈井字棋-界面.jpeg`
- 协作录屏：`04-录屏/2026-12-17_170227_阿澈井字棋-配合张一展示.mp4`，约 `02:10` 起为“阿澈井字棋”画面。

![阿澈井字棋界面](03-协作材料-张一/阿澈井字棋-界面.jpeg)

## 四、录屏文件说明

| 文件 | 时长 | 内容说明 |
| --- | --- | --- |
| `04-录屏/2026-12-17_165839_双人井字棋与音频联调.mp4` | 约 3:23 | 前段为音频播放器联调；约 `02:30` 起进入绿色界面的双人井字棋 |
| `04-录屏/2026-12-17_170227_阿澈井字棋-配合张一展示.mp4` | 约 2:25 | 前段包含音频播放器和 Hello World；约 `02:10` 起为“阿澈井字棋”协作展示 |

> 录屏为 Windows 屏幕录制原片，未剪裁；如需提交体积更小的版本，可只截取上表标注的时间段。

## 五、安装与编译

已签名 HAP 可直接安装（设备需要先开启 USB 调试并连接电脑）：

```cmd
hdc -t 设备ID install "01-音频播放器\HAP\audio-player-demo-signed-20261217.hap"
hdc -t 设备ID install "02-分布式井字棋\本组-双人井字棋\HAP\distributed-tic-tac-toe-signed.hap"
```

若设备上已有同一包名但签名不同的旧版本，`install` 会提示签名不一致，此时先卸载：

```cmd
hdc -t 设备ID uninstall com.demo.audioplayer
hdc -t 设备ID uninstall com.demo.tictactoe
```

再重新安装。卸载会清除旧应用数据、收藏和授权状态。

源码重新编译：在 DevEco Studio 中打开对应工程，配置本机 SDK 与自动签名后构建。提交包中的音频播放器源码已剔除本机签名配置；井字棋源码未携带 `.signing/` 签名材料，HAP 已单独提供。

## 六、目录结构

```text
OH-Day4-作业提交-田金艳-郝嘉煜/
├─ README.md
├─ 01-音频播放器/
│  ├─ 源码/audio-player-demo/
│  ├─ HAP/audio-player-demo-signed-20261217.hap
│  └─ 截图/                          6 张最终界面与接续验证截图
├─ 02-分布式井字棋/
│  └─ 本组-双人井字棋/
│     ├─ 源码/distributed-tic-tac-toe/
│     ├─ HAP/distributed-tic-tac-toe-signed.hap
│     └─ 截图/                      2 张
├─ 03-协作材料-张一/
│  ├─ 阿澈井字棋_源码与安装包(1).zip
│  └─ 阿澈井字棋-界面.jpeg
├─ 04-录屏/
│  ├─ 2026-12-17_165839_双人井字棋与音频联调.mp4
│  └─ 2026-12-17_170227_阿澈井字棋-配合张一展示.mp4
└─ SHA256SUMS.txt                    主要产物与中间材料校验值
```

## 七、其他资料

- 课程学习笔记与总结：`F:\work\OpenHarmony\鸿蒙培训学习\`
- 播放器 UI 设计图：`F:\work\OpenHarmony\鸿蒙培训学习\OH培训Day4-播放器UI优化设计图.canvas`
- 课程 PDF：`F:\work\OpenHarmony\20261217\day4.pdf`、`开源鸿蒙培训班 Day4-分布式与渲染-v4.pdf`

**提交标注：本次作业二人组为田金艳、郝嘉煜。** 张一作为协作组员，其「阿澈井字棋」展示与录屏单列在协作材料中。
