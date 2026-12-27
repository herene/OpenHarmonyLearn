# 《OH 培训 Day 4》应用开发与分布式应用实践总结

> 来源：`day4.pdf`（69 页），上海交通大学 IPADS · 2026.12
> 主题：从 OpenHarmony 应用开发基础，走到设备发现、可信绑定与播放快照跨设备传递
> 定位：以 Hello World 和音乐播放器为现有代码，以“跨设备接续播放”和“自选分布式应用”为最终任务

## 一、课程主线：一条从“本机应用”到“跨设备应用”的链路

课程按六个阶段推进，每一步都以可观察的结果作为验收：

| 阶段 | 主要内容 | 完成结果 |
| --- | --- | --- |
| 01 开发环境 | 安装 DevEco、配置 SDK 与 Full-SDK、HDC 连接、投屏 | 能操作自己的开发板 |
| 02 应用基础 | 阅读 Hello World 工程，理解组件、状态与应用入口 | 理解 ArkTS/ArkUI 的基本运行方式 |
| 03 单机播放器 | 编译安装播放器，理解播放、后台与会话 | 能在板上选择歌曲并播放 |
| 04 设备互联 | 两人组队，完成发现、授权与绑定 | 两块开发板建立可信连接 |
| 05 快照传输 | 用 Want 发送歌曲索引和播放位置 | 对端应用收到并显示当前播放快照 |
| 06 开发任务 | 跨设备接续播放；自选一个分布式应用 | 完成可操作、可重复验证的原型 |

最终目标不是“把某个 API 调通”，而是走通一条完整链路：**应用可安装 → 本机可运行 → 设备可发现 → 目标可绑定 → 业务数据可传递 → 对端可继续执行**。

---

## 二、开发环境：保证工程能编译、安装和投屏

### 2.1 SDK 与工程准备

1. 在 DevEco 中打开 `oh-hello-world`，按提示进入 SDK 设置，SDK 路径放在课程目录的 `Sdk` 下。
2. 课程当前流程先安装 **API Version 26** 及五个组件，再卸载 26、安装 **API Version 23**。
3. 解压配套 Full-SDK，将 `ets`、`js`、`native`、`previewer`、`toolchains` 五个目录分别替换到 `Sdk\23` 下的对应目录，注意不要再套一层同名目录。
4. 源码通过 Git 获取，工程包括 `oh-hello-world`、`audio-player-demo`、`oh-scrcpy-tool` 等。

### 2.2 连接、唤醒与投屏

- 用 `hdc list targets` 查看设备，并用设备 ID 执行唤醒和延长亮屏：

```powershell
.\Sdk\23\toolchains\hdc.exe list targets
.\Sdk\23\toolchains\hdc.exe -t '设备ID' shell power-shell wakeup
.\Sdk\23\toolchains\hdc.exe -t '设备ID' shell power-shell timeout -o 1800000
```

- 投屏工具需要在 `oh-scrcpy-tool` 下创建 Python 3.12 虚拟环境并安装依赖；启动时指定 HDC、设备 ID、分辨率和端口。仅通过 USB 连接时使用 `--headless 720x1280`，有其他显示器时可省略 `--headless`。
- 投屏启动后保持该终端运行；安装 HAP 使用另一个终端窗口。

### 2.3 签名、构建与安装

- 工程的签名流程：项目结构 → 签名配置 → 自动生成签名文件。
- 构建流程：工具栏锤子图标 → 编译 Hap(s)/APP(s) → 编译 Hap(s)。
- 成功产物位于工程的 `entry\build\default\outputs\default\entry-default-signed.hap`。在工程目录通过 HDC 安装：

```powershell
cd .\OH-training-2026-12\oh-hello-world
..\Sdk\23\toolchains\hdc.exe -t '设备ID' install -r .\entry\build\default\outputs\default\entry-default-signed.hap
```

安装后回到投屏桌面，从图标打开应用。Hello World 和播放器是两个独立工程，切换案例时要重新打开对应工程、签名、编译和安装。

---

## 三、ArkUI 应用基础：组件、事件与状态

### 3.1 一个 OH 应用的入口

课程用 Hello World 工程说明几个关键位置：

| 文件/目录 | 职责 |
| --- | --- |
| `AppScope/app.json5` | 应用身份、包名与显示信息 |
| `entry/src/main/module.json5` | 模块、入口页面、权限 |
| `entry/src/main/ets/entryability/` | `EntryAbility` 与窗口加载 |
| `entry/src/main/ets/pages/` | 页面代码、控件与状态 |
| `entry/src/main/ets/components/` | 自定义组件，如 `RenderingControlDemo` |
| `entry/src/main/resources/` | 文字、图片、页面配置等资源 |

### 3.2 声明式 UI 与响应式状态

- `@Entry` 标记页面入口，`@Component` 声明组件，`build()` 描述组件结构。
- `@State` 保存组件自己的界面状态；状态变化后 ArkUI 重新渲染相关 UI。
- 文本更新示例：`TextInput` 的输入先进入 `inputText`，点击按钮后才在 `onClick` 中更新 `text`；用 `onChange` 监听输入、用 `Toggle` 控制 `isBold`。
- 条件渲染：用 `if/else` 区分“列表隐藏”“歌单为空”“正常显示列表”三种分支。
- 循环渲染：`ForEach` 遍历 `playList`，并用歌曲 `id` 生成稳定标识。

### 3.3 状态的作用范围是理解示例的关键

| 机制 | 用途 | 课程中的例子 |
| --- | --- | --- |
| `@State` | 组件私有的界面状态 | `text`、`inputText`、`isBold` |
| `@Link` / `@Prop` | 父子组件间传值 | 组织组件间的数据关系 |
| `AppStorage` / `@StorageLink` | 应用内共享状态 | 父组件显示歌曲数量，子组件显示歌单 |
| `Preferences` | 本机保存简单设置 | 可用于收藏、偏好等 |
| `Want.parameters` | 向目标组件传递本次数据 | 分布式场景中发送播放快照 |

`AppStorage` 只是在**应用运行期间**共享数据；`@StorageLink` 是双向绑定，但它**不会自动落盘，也不会自动跨设备同步**。需要持久化或跨设备传递时，必须另外选择 `Preferences` 或 Want 等机制。

### 3.4 Stage 模型：入口、窗口和页面

```text
UIAbility（接收 Want、管理前后台）
  → WindowStage（创建窗口）
  → ArkUI 页面（组件树、状态、用户事件）
```

- `EntryAbility` 在 `onWindowStageCreate` 中调用 `stage.loadContent('pages/HomePage')` 加载页面。
- 首次启动经历 `onCreate` → `onWindowStageCreate` → `loadContent`；前后台切换由 `onBackground`、`onForeground` 承接。
- 页面负责交互展示，媒体播放、设备发现等业务逻辑可由独立的管理对象承接（如播放器案例中的 `PlayerManager`、`RemoteDeviceModel`）。
- 系统以 `Want` 作为组件启动和参数传递的统一描述，分布式启动仍沿用这一模型。

---

## 四、单机播放器：媒体生命周期、后台运行与系统会话

### 4.1 界面与业务的分工

播放器界面分为四部分：状态文本、歌单、进度条、播放控制栏。界面只负责显示状态和接收操作；播放逻辑由 `PlayerManager` 管理，页面通过状态同步展示。

### 4.2 AVPlayer 的状态机

核心状态变化可概括为：

```text
idle --设置 fdSrc--> initialized --prepare()--> prepared
prepared --play()--> playing --pause()--> paused
playing --播放结束--> completed
任意资源切换：先 reset() 回到 idle，再设置新资源
```

- 音频资源通过 `context.resourceManager.getRawFdSync(filePath)` 取得文件描述符，再赋给 `player.fdSrc`。
- `stateChange` 回调通知真实状态；应用应依据状态决定下一步操作和界面显示。
- 播放器创建、资源准备均为异步过程；`prepared` 之前不能直接开始播放。
- 生命周期结束后还要释放媒体对象、停止进度更新任务、移除监听，避免“界面状态”和“真实播放状态”不一致。

### 4.3 后台播放需要同时处理三件事

| 组件 | 职责 |
| --- | --- |
| `AVPlayer` | 读取音频资源，执行播放、暂停、定位，并报告状态 |
| 后台任务 | 通过 `audioPlayback` 模式和 `KEEP_BACKGROUND_RUNNING` 权限声明持续运行需求 |
| `AVSession` | 向系统媒体入口提供播放状态、歌曲信息和控制能力 |

- 模块配置中声明 `"backgroundModes": ["audioPlayback"]` 和 `ohos.permission.KEEP_BACKGROUND_RUNNING`。
- 进入播放状态后申请后台任务，暂停或停止时按业务规则结束后台任务。
- `AVSession` 只表达媒体状态，音乐本身仍由 `AVPlayer` 播放；两者需要保持一致。
- 课程示例还提示可扩展歌曲标题、封面或系统播放控制，让应用接入系统媒体入口。

---

## 五、设备互联：从“发现”到“可信绑定”

### 5.1 系统分工

- **应用**决定业务内容：传什么数据、如何组织快照、收到后怎样显示。
- **系统**负责基础协同：设备发现、信任关系、设备管理和远程组件启动、分布式软总线与连接。
- 课程使用设备发现、可信绑定、远程 Want 启动，将播放快照送到另一块开发板。

### 5.2 两块板的前置状态

1. 两人各用自己的电脑和开发板，两块板连接同一 Wi-Fi，开启蓝牙，并保持唤醒、解锁。
2. 为两块板设置可辨认的名称，例如 `g01-a`、`g01-b`；课程镜像可用配套脚本同步分布式发现名称，`--activate` 会重启设备，完成后需要重新连接投屏。
3. 两端安装同一份已签名的播放器 HAP。
4. 应用两端都要在系统授权提示中允许跨设备协同；工程声明并在运行时请求 `ohos.permission.DISTRIBUTED_DATASYNC`。

### 5.3 发现与绑定

- 应用通过 `distributedDeviceManager.createDeviceManager(bundleName)` 获取设备管理对象，订阅 `discoverSuccess` 回调并调用 `startDiscovering({ discoverTargetType: 1 })`。
- 回调中的 `DeviceBasicInfo` 会更新应用内设备列表；发现结果只代表“附近有这台设备”，不代表已经建立信任。
- 在设备列表选择目标并发起绑定，对端确认后，将对方本次显示的 **6 位连接码**输入发起端；完成后在 Bound 列表确认同伴设备出现。
- `Stop Discover` / `Discover devices` 可以重新开始发现。

### 5.4 必须区分三个标识

| 标识 | 用途 |
| --- | --- |
| HDC 目标 ID | 电脑连接自己的开发板，用于安装、投屏和设备操作 |
| `DeviceBasicInfo.deviceId` | 设备管理接口的目标标识，如绑定 |
| `DeviceBasicInfo.networkId` | 可用设备的网络标识，远程启动 Want 的 `deviceId` 使用它 |

设备显示名称只方便人辨认，程序调用要使用相应标识。绑定接口使用 `deviceId`，远程启动时 Want 的 `deviceId` 字段填目标的 `networkId`。

---

## 六、快照传输：跨设备传的是“业务状态”，不是音频文件

### 6.1 快照内容

由 `PlayerManager.exportRestoreInfo()` 导出，发送那一刻的播放状态：

| 字段 | 含义 | 示例 |
| --- | --- | --- |
| `playIndex` | 当前歌曲在歌单中的索引 | 0 表示第一首 |
| `currentTime` | 当前播放位置，单位毫秒 | 30000 表示 30 秒 |
| `shouldContinue` | 示例中的接续请求标记 | true 表示传入了一份快照 |

**音频文件不会随快照传输**；两端需要相同的歌单和音频资源。这一点决定了跨设备接续的语义边界：传的是“从哪里继续”的状态，而不是“把歌曲复制过去”。

### 6.2 用 Want 定位并启动远程应用

```ts
await context.startAbility({
  bundleName: 'com.demo.audioplayer',
  abilityName: 'EntryAbility',
  deviceId: device.networkId,
  parameters: { restoreInfo }
});
```

`Want` 同时描述了“在哪台设备、启动哪个组件、带什么数据”：`bundleName` 指定应用，`abilityName` 指定组件，`deviceId` 指定目标设备，`parameters.restoreInfo` 装入快照。

### 6.3 接收端如何拿到数据

- 应用尚未运行时，系统创建实例，`EntryAbility.onCreate` 收到 Want。
- 应用已有实例时，新请求通过 `EntryAbility.onNewWant` 到达。
- 现有逻辑统一调用 `tryToContinue(want, launchParam)`，从 `want.parameters` 中读取 `restoreInfo`，取得歌曲索引和播放位置。
- 界面可用后再展示收到的信息；同样的参数传递方式也可用于其他分布式应用。

### 6.4 端到端流程

```text
设备 A：导出当前快照
  → 调用 startAbility，向设备 B 发送 Want
  → 系统框架把 Want 派发到设备 B 的应用组件
  → 设备 B 的 onCreate / onNewWant 读取 restoreInfo
  → 设备 B 显示快照，或进一步接入播放器执行接续
```

课程在快照传输阶段先完成“连接 + 收发 + 显示”；真正的“接收端从对应进度继续播放”留到任务一实现。

---

## 七、两个开发任务

### 7.1 任务一：在另一块开发板上接续播放

目标：A 播放到约 30 秒时发送，B 显示同一首歌，并约从 30 秒处继续播放；用进度条和声音确认。

实现路径：

1. **接收请求**：在 `EntryAbility` 的 `onCreate` / `onNewWant` 中读取新快照；收到新请求时也要处理，而不是只在首次启动时处理。
2. **接入业务状态**：`PlayerHome` 使用收到的歌曲索引和 `currentTime`，等待歌单与播放器可用。
3. **准备、定位、播放**：`PlayerModel` 准备对应歌曲，定位完成后播放；要把现有的自动播放和定位逻辑统一起来。
4. **更新可见状态**：歌曲名称、选中项、进度条与实际播放声音保持一致。

验收要求：重新编译安装后，改变歌曲或播放位置再次发送，接收端应依据新的歌曲和位置接续。课程列出的可选扩展包括润色 UI、随机/循环播放、拖动进度条、本机收藏、睡眠定时器。

### 7.2 任务二：自选一个分布式应用

参考示例工程 `distributed-tic-tac-toe`（双人井字棋）。示例展示的协作模式是：两端安装同一份签名 HAP，连接同一 Wi-Fi 并开启蓝牙，一端邀请、对端接受，随后把落子和结果同步到两端。

课程给出的选题方向：

| 选题 | 设备角色 | 传递的数据 |
| --- | --- | --- |
| 跨设备便签 | A 编辑，B 接收展示 | 标题、正文 |
| 阅读进度交接 | A 阅读，B 打开同一篇文章 | 文章 ID、位置 |
| 双屏点单 | A 选择菜品，B 显示订单 | 菜品、数量 |
| 双人答题 | A 发题，B 作答 | 题目、选项 |
| 任务卡派发 | A 创建任务，B 查看处理 | 标题、状态 |

课程强调用 **vibe coding** 完成原型，但给 AI 的要求必须具体：写清目标页面、已有代码与数据、要传递的字段、完成标准；要求 AI 先列出修改文件，再分步实现并保持工程可编译。以“跨设备便签”为例，应说明 A 输入标题和正文、选择已绑定设备后发送、B 打开应用显示，并用“修改正文后再次发送”验证内容会更新。

### 7.3 最终交付与验收

- 两端使用**同一版本、同一签名**的 HAP，分别安装到自己的开发板，并按示例完成权限与设备绑定。
- 任务一需要能重复接收新的歌曲或播放位置；任务二需要能更新内容，并通过界面和实际行为确认。
- 提交源码、可安装的 HAP 和简短使用说明，讲清用户操作、传递的数据和最终结果。

---

## 八、本课的关键结论

1. **应用模型先于分布式协议。** `UIAbility`、`WindowStage`、页面状态和 Want 构成了应用入口与数据传递的基础；分布式启动只是 Want 的使用场景扩展。
2. **状态有明确边界。** `@State`、`@Link`、`AppStorage`、`Preferences`、`Want.parameters` 分别解决组件内、父子间、应用内、落盘和单次跨组件传递，不能混为一谈。
3. **异步状态必须反映到界面。** AVPlayer 的创建、准备、播放、暂停、结束都是不同状态；界面按钮是否可用、进度是否更新，都应服从真实媒体状态。
4. **分布式协作是“系统能力 + 应用语义”的组合。** 系统提供发现、绑定、软总线和远程启动，应用决定歌曲索引、播放进度等业务数据的含义。
5. **跨设备传递的是状态。** 播放快照不是音频文件传输；接收端要能在本地已有资源的条件下，把状态转换为可播放行为。
6. **验收强调可重复。** 发送后要改变歌曲或进度再次发送，观察接收端是否更新；不能只演示一次偶发成功的画面。

---

## 相关链接

- [[2026-12-17]]
- [[学习进度看板]]
- [[OH培训Day4-渲染服务与分布式能力总结]]
- [[OH培训Day2-课程流程总结]]
