# audio-player-demo（提交源码）

OpenHarmony Day 4 音频播放器完善版。工程使用 ArkTS/ArkUI、API 23。

## 本次完善

- Apple Music 风格界面
- 顺序 / 单曲循环 / 随机播放
- 进度条点击和拖动
- 收藏持久化（Preferences）
- 睡眠定时（15/30/60 分钟）
- 跨设备接续播放修复：接收 `playIndex + currentTime`，支持冷启动与热启动
- 四首歌：Calm Piano、Emotional Piano、Twinkle Lullaby、Two Tigers

## 说明

- 提交包中的 `build-profile.json5` 已去掉本机签名配置，避免携带个人签名路径与密码。
- 重新编译前，在 DevEco Studio 中打开本目录，按课程步骤配置本机 SDK 与“自动生成签名”。
- 已签名 HAP 位于 `../../HAP/audio-player-demo-signed-20261217.hap`。
- 两首新增歌曲已放在 `entry/src/main/resources/rawfile/`，与原有歌曲相同位置。
- 横屏/竖屏界面见 `../../截图/`。
