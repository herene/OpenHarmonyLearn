# OpenHarmony 平台兼容审计（HarmonyOS starter → OH 5.1 / API 18）

- 审计角色：`oh-compat`（只读审计；唯一写入本文件）
- 审计时间：2026-12-19 14:24–14:42（CST）；源码快照约 **14:40** 的工作树（`hdc-protocol` 的 transport 在 14:36–14:37 落地，已纳入 §6.2）。
- 审计范围：`entry/src/main/ets/**` 全部源码与 `entry/src/main/module.json5`、`build-profile.json5`、`AppScope/app.json5`、`oh-package.json5`；对照本机 OpenHarmony SDK 23 的 `.d.ts`、工具链 schema、实际构建日志；实机只读探测；OpenHarmony 官方文档 5.1 分支与 master。
- 未改源码/配置/profile；未运行构建、安装、`param set`、清数据等命令。实机只读命令只用了 `hdc list targets`、`param get`、`bm dump`、`cat`、`ls`。
- 快照提醒：主 Agent 与 `hdc-protocol` 正在并行修改源码。本文行号以 14:40 快照为准（`Runtime.ets` 已被主 Agent 按早期反馈改过一版；`Index.ets` 外层期限已改为 600000 ms；`HttpJson.ets` 已改为 90s；`hdc/` 已从 HdcProtocol 扩到含 TCP transport/index）。**平台结论不受行号漂移影响**；下文对“已修复”和“仍存在”分别标明。
- 简写：`SDK23` = `C:\Users\63558\AppData\Local\OpenHarmony\Sdk\23`；`repo` = `F:\work\OpenHarmony\20261219\OpenHarmony_ClawMate`。

---

## 0. 结论速览（按执行优先级）

### P0 — 必须先处理/必须如实表述

1. **这块实测板是 API 23，不是 API 18。** `const.ohos.apiversion=23`、`const.ohos.fullname=OpenHarmony-6.1.0.35`、`const.product.model=SysLong RoboPi`、`const.product.devicetype=default`。`compatibleSdkVersion/targetSdkVersion=18` 是构建声明与 README 契约；**本板跑通不能证明 API 18 兼容**。最终报告必须写“真机 API 23 / 声明最低 API 18 / API 18 真机未验证”。
2. **API 20 的 `getTransientTaskInfo` 已从当前 `Runtime.ets` 移除**（14:35 版）。当前源码不再有 `@since > 18` 的已调用 SDK API。若想保留额度诊断：API 18 用 `backgroundTaskManager.getRemainingDelayTime(requestId)`（since 9）；API 20+ 的 `getTransientTaskInfo()` 只能做 `canIUse`/`typeof` 特性检测后调用（具体代码见 §4.4）。**不要再无条件调用 `getTransientTaskInfo`**。
3. **短时后台任务（唯一合规路径）**：当前 `Runtime` 已经做到“用系统返回的 `actualDelayTime` 限时 + 到期回调内 `cancelSuspendDelay` + suspend 态”。仍需补：`onBackground` 开头释放旧请求（避免重复 onBackground 漏取消）、`getRemainingDelayTime` 诊断、能力守卫。**不要申请 DATA_TRANSFER/AUDIO_PLAYBACK 等持续任务来为 GUI 自动化保活**：OH 5.1 文档明确没有匹配类型，业务与申请类型不一致会被系统挂起/终止；当前 `module.json5` 没有 `KEEP_BACKGROUND_RUNNING`/`backgroundModes` 是正确的（详见 §4）。
4. **外层任务期限已从 120 s 改为 600 s**（`Index.ets:155`，`mode===1 ? 600000 : 90000`）。这仅表示“任务总预算 10 分钟”；后台单次真实额度仍受系统短时任务约束（一般单次≤3 分钟、每日默认约 10 分钟，以 `actualDelayTime` 为准），到额度必须 suspended，不能宣称 10 分钟持续保活。
5. **图片列表预览 URL 是确认的写法错误（待真机 UI 复核）**：`Index.ets:287` 的 `Image('file://' + a.preview)` 生成 `file:///data/storage/...`；按 OH 官方 Image/FAQ 必须传 `fileUri.getUriFromPath(a.preview)`（→ `file://<bundleName>/data/storage/...`）。不阻塞模型发送（`Files.imageData` 直接读沙箱文件），但预览很可能空白。详见 §3.5。
6. **明文 HTTP 不需要 `network_config`，也不需要额外权限**：`ohos.permission.INTERNET` 已在 `module.json5`；OH 5.1 的 HTTP 文档只要求该权限；OH master 文档明确 Network Kit 自 API 18 默认支持明文 HTTP。可选项：未来若要显式策略，可加 `resources/base/profile/network_config.json` 的 `base-config.cleartextTrafficPermitted: true`（不要加 module.json5 metadata）。详见 §5。
7. **签名/安装**：`build-profile.json5` 的 `signingConfigs: []` 仍是未签名构建；本地 `scripts/sign-local.ps1` 已产出 `entry-default-signed.hap`，`bm dump` 已确认本板安装了 `com.clawmate.ohstarter`（编译版本 6.1.0.32）。教师设备需匹配教师提供的包名/签名；不要把本机 `signing-local/` 当交付物。详见 §6.1。

### P1 — 建议改（提高可诊断性/避免真机坑）

- `Runtime.ets`：`onBackground` 开头 `releaseDelay()`；`requestSuspendDelay` 后可选调用 `getRemainingDelayTime(requestId)` 报告本次剩余；`canIUse('SystemCapability.ResourceSchedule.BackgroundTaskManager.TransientTask')` 明确报“设备不支持短时后台任务”；API 20 的 `getTransientTaskInfo` 用 `typeof` 守卫后可选保留。给出代码骨架见 §4.4。
- Picker：两块 Picker 的 URI 都是**临时只读权限**；OH 5.1《选择用户文件》明确“退出应用后台后临时权限失效”。现有“先存 `pendingUri`、回来点确认导入”若中途切后台，可能 `fs.open` 失败；需要捕获并提示“请重新选择”，不要当作文件损坏。见 §3.3。
- 其他 5.1 板可能没有图库（`com.ohos.photos`）或文件选择器（`com.ohos.filepicker`）；本板两者均安装。建议保留失败提示，必要时给图片选择增加 `DocumentViewPicker` 作为备选通道（不改协议/数据结构）。见 §3.3。
- 自测补齐：`tests/runtime.test.cjs` 增加“无 `getTransientTaskInfo` 的 API 18 替身”“到期回调取消 requestId”“连续两次 onBackground 不泄漏旧 requestId”。见 §4.5。

### P2 — 可选/健壮性

- `Index.ets:139-145 showLatest()` 里 `showToast` 被编译器警告可能抛异常；它在 `send()` 的 `try` 之前调用，若抛异常会卡在 `running=true`。建议包 try/catch 或把 `showLatest` 放进主 try。不是平台特有，但真机值得防。
- `EntryAbility.onWindowStageDestroy()` 只 `Runtime.stop()`；若窗口销毁而 Ability 未立刻销毁，短时请求要到 `onDestroy` 的 `Runtime.finish()` 才取消。可改为 `Runtime.stop(); Runtime.finish();`。
- 不要把 `pasteboard.getData`/`getDataSync` 加入输入链路：自 API 12 起读取需 `ohos.permission.READ_PASTEBOARD`（system_basic，普通应用不能当常规权限申请）。当前只写 `setData`/`clearData`，**无需任何权限**。见 §6.3。

---

## 1. 环境与事实基线（已确认）

### 1.1 声明 vs 实测

| 项 | 值 | 依据 |
|---|---|---|
| 构建声明 | `compileSdkVersion: 23`，`compatibleSdkVersion: 18`，`targetSdkVersion: 18`，`runtimeOS: "OpenHarmony"` | `repo/build-profile.json5:8-11`（当前） |
| README 目标 | 最低兼容 OpenHarmony 5.1 / API 18；可用 API 23 编译 | `repo/README.md:26-27,66,200` |
| 本机编译 SDK | **OpenHarmony 6.1.0.32，API 23**（Release） | `SDK23/ets/oh-uni-package.json`（`apiVersion: "23"`, `version: "6.1.0.32"`）；`.hvigor/outputs/build-logs/build.log:587` `sdkInfo: 'true:23:6.1.0.32:Release'`、`:372` `Change app compile API version with '6.1.0.32'` |
| 实测设备 | **SysLong RoboPi，OpenHarmony 6.1.0.35，API 23，deviceType=default，arm64-v8a** | 只读 `hdc -t 51010144473658414bb200498149ac00 shell param get ...`（2026-12-19 14:33）：`const.ohos.apiversion=23`、`const.ohos.fullname=OpenHarmony-6.1.0.35`、`const.product.software.version=OpenHarmony 6.1.0.35`、`const.product.model=SysLong RoboPi`、`const.product.devicetype=default`、`const.product.cpu.abilist=arm64-v8a` |
| 已安装本 App | `com.clawmate.ohstarter`，`compileSdkVersion 6.1.0.32` | `bm dump -a` / `bm dump -n com.clawmate.ohstarter`（同一 hdc 会话） |
| 当前 HAP | `entry-default-unsigned.hap`（14:26:17）、`entry-default-signed.hap`（14:28:06，1,413,924 B） | `repo/entry/build/default/outputs/default/` |

> **注意（版本号差异）**：任务描述里的“OpenHarmony 6.1.0.35 API23”是**板子系统版本**（`const.ohos.fullname`）与设备行为；本机可用的 `OpenHarmony\Sdk\23` 实际是 **6.1.0.32**。两者 API level 都是 23，不影响 @since 结论，但报告里请分开写，别混写。

**关键推论**：本机没有 API 18 设备/模拟器，也没有 API 18 SDK 目录（`C:\Users\63558\AppData\Local\OpenHarmony\Sdk` 下只有 `23` 与空壳 `26.0.0`）。`getTransientTaskInfo`（@since 20）在这块 API 23 板上**存在**；API 18 缺失只能由 `@since` 契约 + 兼容设计保证，不能用本板跑通背书。

### 1.2 本板 syscap 与相关系统应用（只读探测）

`hdc shell cat /system/etc/syscap.json` 中已确认存在：

- `SystemCapability.ResourceSchedule.BackgroundTaskManager.TransientTask`、`...ContinuousTask`、`...EfficiencyResourcesApply`
- `SystemCapability.FileManagement.PhotoAccessHelper.Core`、`...UserFileService`、`...UserFileService.FolderSelection`、`AppFileService`、`FileIO`
- `SystemCapability.Multimedia.Image.Core/ImageSource/ImagePacker`
- `SystemCapability.MiscServices.Pasteboard`、`SystemCapability.Communication.NetStack`、`...NetManager.Core`
- `SystemCapability.DistributedDataManager.Preferences.Core`

`bm dump -a` 确认已安装：`com.ohos.photos`（图库）、`com.ohos.filepicker`、`com.ohos.note`、`meow.liny.browser.cat.uwu`、`ohos.samples.distributedcalc`、`com.clawmate.ohstarter`。

→ 这块板上 `PhotoViewPicker`/`DocumentViewPicker`、`backgroundTaskManager`、`pasteboard` 的**系统前提具备**（但不等于调用一定成功，见各节“待实测”）。

### 1.3 构建日志（14:26 快照）与 warnings

`.hvigor/outputs/build-logs/build.log`（14:26:17，早于 14:28 之后的 `TeacherDefaults`/`DeviceView`/`OpenHarmonySelfHdcExecutor`/`Runtime` 改动）：

- `:849` `BUILD SUCCESSFUL in 34 s 15 ms`；`:770` `Finished :entry:default@CompileArkTS`；`:844` `SignHap`。
- 产物：`entry/build/default/outputs/default/entry-default-unsigned.hap`（14:26:17）。
- ArkTS warnings（均非 error）：
  - `Runtime.ets:16:7`、`Runtime.ets:30:19`、`Runtime.ets:53:13`：`The system capacity of this api 'backgroundTaskManager' is not supported on all devices`（对应当时的 `getTransientTaskInfo`、`requestSuspendDelay`、`cancelSuspendDelay`；当前 Runtime 行号已变为 23/46/55 附近，且 `getTransientTaskInfo` 已删除）。
  - `Files.ets` 多个 fs/picker 调用、`Repository.ets` 多处、`Index.ets:140:5`：`Function may throw exceptions. Special handling is required.`（提示性警告）。
- **没有**出现 `getTransientTaskInfo` @since 20 与 compatibleSdk 18 的编译错误，也没有任何 ArkTS:ERROR。
- 构建日志/产物是 14:26–14:28 的；**当前源码（含 `OpenHarmonySelfHdcExecutor.ets`、`hdc/`）需要重新构建**。`platform/hdc/` 在 14:36–14:37 已补齐 `index.ets`、`HdcTcpTransport.ets`、`HdcShellClient.ets`、`HdcSelfHdc.ets`、`HdcTransport.ets`（14:36–14:37 文件时间），`./hdc` 导入在 14:40 快照已可解析；但这些新文件尚未进入任何一次成功构建日志，需重建验证（见 §6.2）。

---

## 2. `@kit` 导入与 API 18 可用性

### 2.1 结论

- 当前源码 imports 的 **11 个 `@kit.*` 全部存在于 OH SDK 23 的 `SDK23/ets/kits/`**；所有被导入的命名空间/符号均在该 SDK 中存在，无一属于 HMS/HarmonyOS-only kit（未使用 AccountKit/PushKit 等）。
- 被调用 API 的最低 `@since`：**除历史版本里的 `backgroundTaskManager.getTransientTaskInfo`（20，已从当前源码移除）外，全部 ≤ 18**。
- 因此：**14:26 实构建已证**（当时源码不含后来新增的 hdc 文件）以 OH SDK 23 + compatibleSdk 18 编译没有 API 版本错误；对 14:40 快照新增的 `HdcTcpTransport.ets`（`@kit.NetworkKit` 的 `socket`）也已逐 API 核对（见 §2.2 与 §6.2），**按 @since 均在 API 18 可用**，但仍需一次最新构建确认。若换用真正的 API 18 SDK 编译，旧版 `Runtime.ets` 的 `getTransientTaskInfo` 会是第一个报错点（已在 14:35 版删除），而不是任何 `@kit` 导入。
- 运行时：`.d.ts` 的 `@since` 是“最早可用 API”。本板 API 23 上 `@since 20` 的接口存在；**API 18 设备上不存在**（且无该 API 的降级桩），这就是必须做特性检测/移除的原因。
- 源码不直接 `import '@ohos.xxx'`，全部走 `@kit` barrel；`@kit` 是编译期聚合，最终映射到 `@ohos.*` 模块。OH 5.1 官方文档示例同样使用这些 `@kit` 导入（如 `@kit.CoreFileKit`、`@kit.MediaLibraryKit`、`@kit.BackgroundTasksKit`、`@kit.NetworkKit`），故 `@kit` 本身在 API 18 可用。

### 2.2 逐 kit 矩阵（@since 为 23 SDK `.d.ts` 的声明值；按最早标注取最小值）

| 源码导入（文件:行） | 主要符号/调用 | 最低 @since（证据文件） | API 18 | 说明 |
|---|---|---|---|---|
| `Files.ets:1`、`Repository.ets:1`、`Runtime.ets:1`、`EntryAbility.ets:1` `@kit.AbilityKit` | `common.UIAbilityContext`、`UIAbility` | 6/9 起（UIAbility 生命周期 9；`common` 接口 9） | ✅ | `EntryAbility` 覆写 `onCreate/onWindowStageCreate/onForeground/onBackground/onDestroy/onWindowStageDestroy` 均为 since 9 |
| `EntryAbility.ets:2` `@kit.ArkUI` | `window.WindowStage`、`loadContent(path, callback)` | WindowStage/loadContent = 7/9（SDK `@ohos.window.d.ts:5128` 收集到 7,11） | ✅ | 仅作为类型和加载页面，无高版本 UI API |
| `EntryAbility.ets:3` `@kit.PerformanceAnalysisKit` | `hilog.error` | 7 | ✅ | 无权限 |
| `Files.ets:2` `@kit.CoreFileKit` | `fileIo as fs`（open/stat/read/write/close/unlink/access/rename）；`fileUri.FileUri`、`.name`；`picker.DocumentViewPicker/Options` | fs 全部 9 起；`open` 的 URI 支持文档标 11；`FileUri(.name)` 10；`DocumentViewPicker` 9；`constructor(context)` 12；`fileSuffixFilters/maxSelectNumber` 10 | ✅ | 见 §3 |
| `Files.ets:3` `@kit.MediaLibraryKit` | `photoAccessHelper.PhotoViewPicker`、`PhotoSelectOptions`、`PhotoViewMIMETypes.IMAGE_TYPE` | 10（`PhotoViewPicker`/`PhotoSelectOptions`/`photoUris`/`select` 均 10） | ✅ | 公开 API，无 `@systemapi`、无 `@permission`；需要系统图库（本板有 `com.ohos.photos`） |
| `Files.ets:4` `@kit.ImageKit` | `image.createImageSource(ArrayBuffer)`、`getImageInfo`、`createPixelMap({desiredSize})`、`createImagePacker`、`packToData(PixelMap, {format,quality})`、`release` | 6–7 起；**`packToData(PixelMap)` = 13**；`desiredSize` = 7 | ✅（13≤18） | `packToData(ImageSource)` 是另一重载；本源码用的是 PixelMap 版，最低 13 |
| `Files.ets:5`、`Repository.ets:4`、`OpenHarmonySelfHdcExecutor.ets:2` `@kit.ArkTS` | `util.Base64Helper().encodeToStringSync/decodeSync`、`util.TextEncoder().encodeInto`、`util.TextDecoder().decodeWithStream` | TextEncoder 7 / encodeInto 9；Base64Helper 9 / encodeToStringSync 9 / decodeSync 8；TextDecoder 7–10 / decodeWithStream 10 | ✅ | 新 executor 的 `decodeSync`(8/11)、`new TextDecoder()`(7/9)、`decodeWithStream`(10/11) 均 ≤18 |
| `Repository.ets:2` `@kit.ArkData` | `preferences.getPreferences(context,{name})`、`get`/`put`/`flush` | Options/getPreferences = 10/11；get/put/flush = 9 | ✅ | 仅应用私有首选项，无权限 |
| `HttpJson.ets:1` `@kit.NetworkKit` | `http.createHttp`、`request`、`destroy`；`RequestMethod.POST`、`HttpDataType.STRING`、`HttpRequestOptions` | createHttp/request/destroy = 6；`expectDataType` 9；`connectTimeout/readTimeout/header` 6；`maxLimit` 11（SDK 部分文档标 12） | ✅ | `request` 只要求 `ohos.permission.INTERNET`（已在 module.json5）；见 §5 |
| `Runtime.ets:2` `@kit.BackgroundTasksKit` | `backgroundTaskManager.requestSuspendDelay/cancelSuspendDelay`（当前版本）；`getTransientTaskInfo`（旧版已删） | request/cancel = 9；`getTransientTaskInfo` = **20**；`startBackgroundRunning` 9/12；`getRemainingDelayTime` 9 | ✅/⚠️ | 只余 since 9 的短时任务 API；`getTransientTaskInfo` 旧版 > 18，已删。详见 §4 |
| `hdc/HdcTcpTransport.ets:15` `@kit.NetworkKit`（新） | `socket.constructTCPSocketInstance()`；`tcp.bind/connect/send/close`；`tcp.on('message'/'close'/'error')`、`off(...)`；`socket.TCPSocket`、`socket.SocketMessageInfo` | constructTCPSocketInstance 7；bind/connect/send/close 7；on('message') 7（SocketMessageInfo 10）；on('connect'/'close') 7；on('error') 7；off(...) 7；**全部要求 `ohos.permission.INTERNET`** | ✅ | 本机预审通过；TCP 仅用于 `127.0.0.1:8710`；详见 §6.2。`@kit.NetworkKit` 同时导出 `http` 与 `socket` |
| `Runtime.ets:4`、`OpenHarmonySelfHdcExecutor.ets:1` `@kit.BasicServicesKit` | `BusinessError`；`pasteboard.getSystemPasteboard/createData/MIMETYPE_TEXT_PLAIN/setData/clearData` | BusinessError 7 起；getSystemPasteboard 6/9；createData 6/9；MIMETYPE_TEXT_PLAIN 7；setData 9；clearData 9 | ✅ | `pasteboard` 写入/清空**无 @permission**；读取才要 `READ_PASTEBOARD`（12+，system_basic）。见 §6.3 |

> 表中“最低 @since”由脚本回扫各声明前的 JSDoc 块并取最小值，行号/值均可在 `SDK23/ets/api/` 核对；`@since` 同时列出多个（如 `9,10,11`）表示同一 API 在不同文档修订中重复标注，最小值代表最早可用版本。

### 2.3 编译与 warning 的具体判断

- `backgroundTaskManager` 的 3 条 syscap warning 来自 `deviceTypes: ["default"]` 的通用设备集不含背景任务 syscap 声明；**运行时本板 syscap 实际存在**。这类 warning 不阻止 HAP，但提示“换一块 `default` 板可能没有该能力”，所以建议 `canIUse(...)` 守卫（`canIUse(syscap)` 全局函数 since 10/11，SDK `apis/@internal/full/global.d.ts:727`；OH 5.1 可用）。
- `Function may throw exceptions...` 是 ArkTS 对 `@throws` 声明的提示；`Files`/`Repository`/`Index` 已有上层 try/catch 或让错误向上抛，**不是阻塞**。`showToast` 位于 `send()` 主 try 之前是唯一值得顺手加保护的点。
- **当前源码（14:40）若重新构建**：预期 `Runtime.ets` 的 `requestSuspendDelay`（23 行）/`cancelSuspendDelay`（46、55 行）仍触发 syscap warning；不会报 `@since` error；`hdc/index` 已在 14:36–14:37 补齐，`./hdc` 可解析，但新增的 `HdcTcpTransport.ets` 等尚未经构建验证（若 socket 类型/重载有笔误，会在这次构建暴露；`socket` 导入名已确认由 `@kit.NetworkKit` 导出）。

---

## 3. `Files.ets` / Picker / 文件/图片/首选项审计

### 3.1 逐调用对照

| 源码位置 | API | 最低 @since | OH 等价/结论 |
|---|---|---|---|
| `Files.ets:14-15` | `new photoAccessHelper.PhotoSelectOptions()`；`.MIMEType = PhotoViewMIMETypes.IMAGE_TYPE`；`.maxSelectNumber = 1` | 10（class/字段 10；MIMEType/maxSelectNumber 在 10 起） | ✅ OH 公开 API；无需存储权限 |
| `Files.ets:17` | `new photoAccessHelper.PhotoViewPicker().select(options)` → `PhotoSelectResult.photoUris` | PhotoViewPicker/select/photoUris 10 | ✅ API 18；运行时依赖系统图库/Picker；OH 文档要求界面 UIAbility、首选返回后再用 URI 读取（本代码正是“选择后存 `pendingUri`，确认导入再读”） |
| `Files.ets:22-25` | `new picker.DocumentSelectOptions()`；`.fileSuffixFilters`（`文本` 描述 + `.txt,.md` 后缀）；`.maxSelectNumber = 1`；`new picker.DocumentViewPicker(this.context).select(options)` | Options 9；字段 10；ViewPicker 9；ctor(context) 12；select 9 | ✅ API 18；无需权限；依赖 `com.ohos.filepicker`（本板有）。`fileSuffixFilters` 是“描述 + 竖线 + 后缀”格式，多后缀用逗号，写法合法；**过滤只是 UI 提示，仍靠 `importSelected` 的后缀校验兜底** |
| `Files.ets:30,32,38,45` | `fs.open(uri, READ_ONLY)`、`fs.stat(file.fd)`、`fs.read(fd, buffer)`、`fs.close(file)` | 9；`open` 文档明确支持 URI 自 11 | ✅ API 18；5.1 官方示例即 `fs.openSync(uri, READ_ONLY)` 读取 Picker URI（见 §3.2） |
| `Files.ets:49,53,57` | `fs.open(path, CREATE / READ_WRITE / TRUNC)`、`fs.write(fd, ArrayBuffer)`、`fs.close` | 9 | ✅ 沙箱路径，无权限 |
| `Files.ets:62` | `new fileUri.FileUri(uri).name` | 10 | ✅ 支持 `file://docs/...`、`file://media/...`、沙箱 URI；对 `FileUri.name` 的异常（14300002）会被调用方 catch |
| `Files.ets:68` | `this.context.filesDir + '/asset-...'` | `filesDir` 9 | ✅ 应用沙箱目录，可读可写 |
| `Files.ets:72,83,99` | `writeAll`；`image` 编解码（见 3.1 上表）；`new util.Base64Helper().encodeToStringSync(bytes)` | 见 §2.2 | ✅ `packToData(PixelMap)` 13 ≤ 18 |
| `Files.ets:104` | `fs.unlink(path)`（失败吞掉） | 9 | ✅ |
| `Repository.ets:16-33` | `preferences.getPreferences`/`get`/`put`/`flush` | 9–11 | ✅ |
| `Repository.ets:38-63` | `fs.access`、`fs.rename`、`TextEncoder().encodeInto`、`files.readBounded` | 9 | ✅ |
| `HttpJson.ets` | 见 §5 | 6–12 | ✅ |
| `OpenHarmonySelfHdcExecutor.ets:103,115-116,134` | `Base64Helper.decodeSync`、`TextDecoder().decodeWithStream`、`encodeToStringSync` | 8–11 | ✅ |

### 3.2 Picker 的官方约束与真机注意点（已确认，来自 OH 5.1 文档）

来源（OpenHarmony 5.1.0-Release 文档）：
- `zh-cn/application-dev/file-management/select-user-file.md`（选择用户文件）
- `zh-cn/application-dev/media/medialibrary/photoAccessHelper-photoviewpicker.md`（使用 Picker 选择媒体库资源）
- `SDK23/ets/api/@ohos.file.photoAccessHelper.d.ts:5260-5398`、`SDK23/ets/api/@ohos.file.picker.d.ts:565-941`

要点：

1. **无需申请任何存储/相册权限**。DocumentViewPicker/PhotoViewPicker 接口本身不需要权限；通过 Picker 选择即可临时读取。**不要**为 Picker 加 `ohos.permission.READ_IMAGEVIDEO`/`READ_MEDIA` 等（本板 syscap 与权限有限，增加还会引入 user_grant/ACL 问题）。
2. **PhotoViewPicker 走 MediaLibraryKit 是正确选择**；`picker.PhotoViewPicker`（CoreFileKit 旧入口）自 API 12 废弃且不再演进。源码用的是 `photoAccessHelper.PhotoViewPicker`，无需改。
3. `photoAccessHelper.PhotoViewPicker` 文档说明“此接口本身无需申请权限，目前适用于界面 UIAbility，使用窗口组件触发”。当前在页面按钮回调里发起（`Index.select()`），符合。
4. **URI 是临时只读授权**：OH 5.1《选择用户文件》明确“select() 返回的 URI 权限是临时只读权限，待退出应用后台后，获取的临时权限就会失效”。PhotoViewPicker 文档要求：select 的 URI 具有只读权限，**不能在 picker 回调里直接打开**，应先用全局变量保存 URI、待界面返回后再用 `fs.open`（本代码将 `pendingUri` 存在组件状态，等用户点“确认导入”才读 —— 方向正确）。
5. **本代码的时序风险**：`Index.select()` 成功后只存 `pendingUri`；若用户在这一步切后台/切 App，按 5.1 文档临时授权可能失效，回来点“确认导入”会 `fs.open` 抛 13900012/13900002。建议：`importSelected` 抛错时给“选择已失效，请重新选择文件/图片”的可操作提示（现有 `导入失败：<message>` 也可接受）；若想消除该风险，必须在 picker 返回后立即复制到沙箱（但这会改变“确认导入前不读取”的既定产品语义，需主 Agent 决策）。
6. **运行时依赖**：PhotoViewPicker 需要系统图库（本板 `com.ohos.photos` 已装、`PhotoAccessHelper.Core` syscap 有）；DocumentViewPicker 需要 `com.ohos.filepicker`（本板已装、`UserFileService` syscap 有）。其他“课程同类开发板”可能没有这两者 → 调用会抛错/无响应；建议错误文案明确“当前设备没有可用的系统图库/文件选择器”，并在必要时为图片选择提供 DocumentViewPicker 备选（同样可以选到图片文件；但当前 `importSelected` 对 image 只校验非空，不校验后缀，DocumentViewPicker 可配 `'图片|.jpg,.jpeg,.png,...'`）。
7. `fileSuffixFilters: ['文本|.txt,.md']`：5.1 文档示例为 `'图片(.png, .jpg)|.png,.jpg'` / `'文档|.txt'`。当前写法合法（描述可任意，`.txt,.md` 逗号分隔）。注意它只是选择器过滤，用户仍可能选到其他文件；`importSelected` 的 `/\.(txt|md)$/i` 校验必须保留。
8. 这两块 Picker **未在本板实际跑过**（主 Agent 14:37 回报：冷启动/中文输入已试，Picker 尚未跑）；本报告只确认“API 与系统前提具备”，实机行为标“待实测”。

### 3.3 文件读写/编码（已确认）

- `fs.open(uri)` 支持 URI 是 OH API 11+ 的文档能力（`SDK23/ets/api/@ohos.file.fs.d.ts:5008-5010`：“This API supports the use of a URI… Application sandbox path or URI of the file”）。OH 5.1 文档《使用 Picker 选择媒体库资源》/《选择用户文件》都示范 `fs.openSync(uri, READ_ONLY)` 后 `readSync`，因此 `Files.readBounded` 走 `fs.open(uri)` 在 OH 18 等价可行。
- `fs.open` 的 URI 临时权限来自 Picker；沙箱文件用绝对路径（`context.filesDir + '/asset-...'`）即可，无需 `fileUri` 转换。
- `fs.stat(file.fd)`、`fs.read(fd, ArrayBuffer)`、`fs.write(fd, ArrayBuffer)` 的 Promise 版本均 since 9；`fs.close` 同时接受 `number | File`。`Files` 中 finally 关闭路径、大小上限逻辑与平台无关，保持不变。
- `image.createImageSource(bytes.buffer as ArrayBuffer)`：`readBounded` 返回 `output.slice(0, used)` 的精确长度 `Uint8Array`，buffer 不会夹带多余字节（平台无关逻辑已审）。`packToData` 用 `{format:'image/jpeg', quality:85}`，`PackingOption`/`format`/`quality` 均 since 6；`ImagePacker.release()`/`ImageSource.release()`/`PixelMap.release()` 均 since 6–7。**API 18 上没有图片编码 API 缺口**（唯一的 13 是 `packToData(PixelMap)`，13≤18）。
- `new util.TextEncoder().encodeInto(text)`（9）返回 `Uint8Array`；`Repository.saveNotes` 把它 `.buffer as ArrayBuffer` 直接给 `writeAll` —— 这不是平台差异（真机基本不会触发），若后续发现 notes-v1.json 末尾多余 0 字节可检查 `encodeInto` 精确长度；本次不作为 OH 兼容项。
- `@Entry` 图片预览：见 §3.5。

### 3.4 建议的最小改动（不改也可运行）

- `importSelected` 的 catch 中，对 Picker URI 读取失败给出“请重新选择”的提示（产品层，非必须）。
- 可选：`Files.selectPhoto` 失败时（图库不存在/拉起失败）提示可改用“文件”选择图片；或用 `DocumentViewPicker` 配图片后缀作为 fallback。需另定 UX，不属于 OH API 适配。
- 保留 `pendingUri` “返回后再读”的原则，不要改成 picker 回调里直接 `fs.open`（5.1 文档明确不建议/不可靠）。

### 3.5 已确认的 UI 缺陷：图片预览 URL（`Index.ets:287`）

现状：

```ts
// Index.ets:287
if (a.kind === 'image') { Image('file://' + a.preview).width(64).height(64).objectFit(ImageFit.Contain) }
```

`a.preview` = `context.filesDir + '/asset-<id>-preview.jpg'`（`Files.ets:68,69`），通常为 `/data/storage/el2/base/haps/entry/files/asset-...-preview.jpg`。于是 `'file://' + a.preview` 得到 `file:///data/storage/el2/...`。

依据：

- OH 文档/FAQ（显示图片、Image 加载沙箱图片）：**Image 不能直接传沙箱路径**；沙箱文件应使用**应用沙箱 URI** `file://<bundleName>/<sandboxPath>`，并“使用 `fileUri.getUriFromPath(path)` 方法将路径转换为应用沙箱 URI 后再传入显示”。
- OH 5.1 `@ohos.file.fileuri` 文档：`fileUri.getUriFromPath(path)` 示例返回 `file://<packageName>/data/storage/el2/base/haps/entry/files/test`；`FileUri` 支持的 URI 形态也是 `file://<bundleName>/<sandboxPath>`、`file://docs/...`、`file://media/...`。

结论：应按以下任一方式改（择一即可）：

```ts
// 方案 A（推荐，最小改动）：渲染时转换
import { fileUri } from '@kit.CoreFileKit';
// ...
Image(fileUri.getUriFromPath(a.preview)).width(64).height(64).objectFit(ImageFit.Contain)

// 方案 B：importSelected 时额外存 previewUri 字段，渲染直接用（需改 Types/Attachment 与 Files）
```

- `fileUri.getUriFromPath` since 9（API 18 可用），无需权限。
- 影响面：只影响附件列表小图预览；`Files.imageData()`（`Files.ets:97-100`）直接读沙箱 `a.preview` 并转 base64 给模型，**不经过 Image 组件**，因此模型视觉请求不受此 bug 影响。
- 状态：**已确认（文档 + 源码推导）；未在本板做图片导入 UI 验证**（主 Agent 尚未跑 Picker）。建议主 Agent 在真机做一次“图片选择→确认导入→看缩略图/发送”即可确认。

---

## 4. `Runtime.ets` / 后台任务：可用性、额度、权限与兼容策略

### 4.1 当前实现（14:35 版，已被主 Agent 修正）

`repo/entry/src/main/ets/platform/Runtime.ets` 现在：

- `begin()`（12-15）：只记 `active`/`report`，**不再调用 `getTransientTaskInfo`**。
- `onBackground()`（20-38）：`requestSuspendDelay(reason, callback)`；保存 `delayId`；报告 `actualDelayTime`；`active.limit(max(0, actualDelayTime - 1000))`；自设 `expiryTimer` 于 `actualDelayTime - 1000` 调用 `expire()`；catch 时报告 `code/message` 并 `active.stop('suspended', ...)`。
- `foreground()`（17-19）→ `releaseDelay()`：清 timer、`cancelSuspendDelay(delayId)`、`delayId=-1`。
- `finish(scope)`（39-42）：仅当 `active===scope` 才清空并 `releaseDelay`；避免旧任务迟到清理污染新任务。
- `expire(requestId, message)`（50-57）：先校验 `requestId === delayId`；清 `delayId`/timer；**在系统回调里调用 `cancelSuspendDelay`**；然后 `active.stop('suspended', message)`。

对比旧版（14:24）的改进（已修复）：移除了 API 20 的 `getTransientTaskInfo`；到期回调内取消短时任务；`delayId` 归属校验；`Index.ets:155` 外层 `RunScope` 从 120000 改为 600000；`HttpJson` 请求超时从 30s 提升到 90s（max 90s，connect 15s）。这些与 5.1 文档建议一致。

### 4.2 短时任务：最低 API、权限、真实额度/回调（已确认）

SDK 证据（`SDK23/ets/api/@ohos.resourceschedule.backgroundTaskManager.d.ts`）：

| API | 签名/字段 | 最低 @since | 权限 | 备注 |
|---|---|---|---|---|
| `requestSuspendDelay(reason, callback)` | 返回 `DelaySuspendInfo{requestId, actualDelayTime}` | **9** | 无 @permission | `actualDelayTime` 单位 ms，系统实际授予值 |
| `cancelSuspendDelay(requestId)` | `void` | **9** | 无 | 任务完成或到期回调必须调用 |
| `getRemainingDelayTime(requestId)` | `Promise<number>` | **9** | 无 | 本次请求剩余时间（ms），**API 18 可用于诊断** |
| `getTransientTaskInfo()` | `Promise<TransientTaskInfo{remainingQuota, transientTasks}>` | **20** | 无 | 当日总剩余配额 + 现有短时任务列表；**API 18 不存在** |
| `startBackgroundRunning(context, bgMode: BackgroundMode, wantAgent)` | `Promise<void>` | 9（12+ 为 atomicservice 版本） | `ohos.permission.KEEP_BACKGROUND_RUNNING` | 长时任务 |
| `startBackgroundRunning(context, bgModes: string[], wantAgent)` | `Promise<ContinuousTaskNotification>` | **12** | 同上 | UIAbility 申请；字符串模式名 |
| `stopBackgroundRunning(context)` | `Promise<void>` | 9 | 无 @permission（但需已申请） | 结束长时任务 |
| `BackgroundMode` | DATA_TRANSFER=1, AUDIO_PLAYBACK=2, AUDIO_RECORDING=3, LOCATION=4, BLUETOOTH_INTERACTION=5, MULTI_DEVICE_CONNECTION=6, VOIP=8(13+), TASK_KEEPING=9 | 9（VOIP 13） | — | 没有 GUI 自动化/通用常驻模式 |

OH 5.1 `task-management/transient-task.md` 的约束（与 SDK 一致）：

- **申请时机**：必须在前台或 `onBackground` 回调内申请，否则会失败。当前 `EntryAbility.onBackground → Runtime.onBackground` 符合。
- **数量**：同一应用同一时刻最多 **3 个** 短时任务。
- **配额**：单日（24h）配额**默认约 10 分钟**（受系统状态/用户习惯调整）；**单次配额最大 3 分钟**；低电量时单次默认 **1 分钟**；配额耗尽后不允许再申请。**以系统返回的 `actualDelayTime` 为准**，不要硬编码 180000。
- **何时计时**：仅应用在后台时计时；同一应用同一时间段的任务不重复计时；前台不计时。任务结束需主动 `cancelSuspendDelay`，否则耗当日配额。
- **超时**：即将超时时系统回调应用，**应用必须在回调内取消短时任务**；如果超时不取消，系统会终止对应应用进程。OH 5.1 文档只写“即将超时”；HarmonyOS 文档写“一般提前约 6 秒”，OpenHarmony 请勿依赖固定提前量，应按实际回调处理。
- **失败真实样例**：原 HarmonyOS 工程 `docs/07-browser-integration.md:171-177` 记录过 `getTransientTaskInfo` 剩余额度 `14925 ms`、申请返回 **9900002 remaining time insufficient**；“额度不足”是真实会发生的失败类型。当前 catch 记录 `code/message` 并 suspended 的处理符合要求。

### 4.3 长时任务（`startBackgroundRunning`）在 OH 5.1 为什么不适合本场景（已确认）

OH 5.1 `task-management/continuous-task.md`：

- Stage 模型**仅 UIAbility 可申请**；一个 UIAbility 同一时刻仅 1 个长时任务；申请成功后整个应用进程不会被挂起。
- 使用前必须：`module.json5` 的 `abilities[].backgroundModes` 声明匹配类型 + `requestPermissions` 声明 **`ohos.permission.KEEP_BACKGROUND_RUNNING`**；调用时还需要 `WantAgent`（点击通知回到 Ability）；结束时 `stopBackgroundRunning(context)`。
- 支持类型（5.1）：`DATA_TRANSFER`、`AUDIO_PLAYBACK`、`AUDIO_RECORDING`、`LOCATION`、`BLUETOOTH_INTERACTION`、`MULTI_DEVICE_CONNECTION`、`WIFI_INTERACTION`（仅系统应用）、`VOIP`（13+）、`TASK_KEEPING`（**仅 2in1 设备**）。**没有“GUI 自动化/跨应用代操作/通用常驻”类型。**
- 运行限制：系统会校验“申请类型与实际业务是否一致”；若未执行对应业务、类型不一致、业务已结束，或进程后台负载持续高于该类型典型负载，系统会挂起/终止应用。
- 本板 `const.product.devicetype=default`、`module.json5: deviceTypes:["default"]`，不是 2in1；`TASK_KEEPING` 不可用；`VOIP` 需 13+；`WIFI_INTERACTION` 仅系统应用；`DATA_TRANSFER`/`AUDIO_PLAYBACK` 等均与“助手后台通过 HDC + 模型跨 App 操作”不符，属于不合规的保活。
- 实际 schema 中 `backgroundModes` 还列有 `avPlaybackAndRecord`、`specialScenarioProcessing` 等（`SDK23/toolchains/modulecheck/module.json`），但 5.1 文档未把它们列为可用类型/需更高版本（`specialScenarioProcessing` 在 SDK 23 中是 API 22+ 的 `ContinuousTaskRequest`/用户授权能力，API 18 不存在）。不要据此假定 API 18 可用。

**结论**：
- 当前 `module.json5` **没有** `KEEP_BACKGROUND_RUNNING`、**没有** `backgroundModes` —— 对“只用短时任务”的方案是正确的，不需要加。
- 不应为了“10 分钟持续任务”去申请不匹配的长时类型；`docs/HDC_SELF_CONTROL.md:147-148` 中“优先 `KEEP_BACKGROUND_RUNNING` + `startBackgroundRunning`”的通用建议，在 OH 5.1 + 本场景要按本节修正为：**没有合规类型时不要申请；以短时任务为准，到期 suspended**。
- 若教师明确确认某设备/场景支持合规长时任务（例如 2in1 上的 `taskKeeping` 且教师同意），才可按上文清单实现“持续优先、失败回退短时”；对本板（default）不成立。**待教师/设备确认，默认不做。**

### 4.4 具体可实现的兼容策略（建议代码骨架；当前已实现大部分）

目标：**API 18 可运行、API 23 不浪费能力、任何“API 不存在/许可不足/被拒绝/额度不足”都可诊断且不影响终态**。

1. **只用 since 9 的短时 API 作为基线**（当前已做到：`requestSuspendDelay`/`cancelSuspendDelay`）。
2. **API 18 的剩余额度诊断用 `getRemainingDelayTime(requestId)`**；不要用 `getTransientTaskInfo` 作为主路径：

```ts
// Runtime.onBackground() 内，requestSuspendDelay 成功后（requestId 为本次 requestId）
if (Runtime.report !== null) {
  Runtime.report('已获准短时后台运行：' + delay.actualDelayTime + ' ms');
}
// API 9+：查询本次申请剩余时间；不依赖 API 20
backgroundTaskManager.getRemainingDelayTime(delay.requestId).then((ms: number): void => {
  if (Runtime.active === scope && Runtime.report !== null) {
    Runtime.report('本次短时后台剩余：' + ms + ' ms');
  }
}).catch((): void => { /* 查询失败不改变业务结果 */ });
```

3. **可选保留 API 20 的“当日总配额”诊断**（只做增强，不做依赖）：

```ts
// 仅 API 20+ 存在；当前板 API 23 会走这里，API 18 自动跳过
if (typeof backgroundTaskManager.getTransientTaskInfo === 'function') {
  backgroundTaskManager.getTransientTaskInfo().then((info): void => {
    if (Runtime.active === scope && Runtime.report !== null) {
      Runtime.report('系统短时后台今日剩余额度：' + info.remainingQuota + ' ms；现有申请：' + info.transientTasks.length);
    }
  }).catch((): void => { /* 诊断失败不影响业务 */ });
}
```

> `getTransientTaskInfo` 的 `remainingQuota` 是**当日总配额**，不等于本次可用时长；本次仍以 `actualDelayTime` / `getRemainingDelayTime` 为准。API 18 上该函数不存在，`typeof` 为 `'undefined'`，不调用即安全（不要保留无条件调用；旧版 try/catch 虽能吞同步 TypeError，但无诊断且语义误导）。

4. **能力守卫 + 旧请求清理**（建议补到当前 `onBackground` 开头；`canIUse` since 10/11）：

```ts
static onBackground(): void {
  if (Runtime.active === null) { return; }
  Runtime.releaseDelay(); // 重复 onBackground 时先取消上一次 requestId，避免泄漏
  if (!canIUse('SystemCapability.ResourceSchedule.BackgroundTaskManager.TransientTask')) {
    if (Runtime.report !== null) { Runtime.report('当前设备不支持短时后台任务（TransientTask syscap 缺失）。'); }
    Runtime.active.stop('suspended', '系统不支持短时后台任务，请保持 App 在前台运行。');
    return;
  }
  let requestId: number = -1;
  try {
    let delay = backgroundTaskManager.requestSuspendDelay('完成当前用户发起的短时任务', (): void => {
      Runtime.expire(requestId, '系统后台额度到期，请返回 App 后重新发起任务。');
    });
    requestId = delay.requestId;
    Runtime.delayId = requestId;
    // ... 报告 actualDelayTime / getRemainingDelayTime / 可选 getTransientTaskInfo ...
    let milliseconds = Math.max(0, delay.actualDelayTime - 1000);
    Runtime.active.limit(milliseconds);
    Runtime.expiryTimer = setTimeout((): void => { Runtime.expire(requestId, '后台运行额度到期。'); }, milliseconds);
  } catch (e) {
    let error = e as BusinessError;
    if (Runtime.report !== null) { Runtime.report('短时后台申请失败，code=' + error.code + '，message=' + error.message); }
    Runtime.active.stop('suspended', '系统未授予短时后台运行额度，任务已暂停。');
  }
}
```

说明：当前 `Runtime.ets:23-25` 在回调里用 `delay.requestId` 闭包；改为局部 `requestId` 更清晰，也能避免“请求返回前回调”这种极端情况。`expire()` 继续在回调内 `cancelSuspendDelay`（当前 `:55` 已做），且用 `requestId === Runtime.delayId` 防串扰（当前 `:51` 已做）。

5. **外层期限**：`Index.ets:155` 已为 600000 ms（10 分钟，符合提示词“任务上限 10 分钟”）。注意：
   - 它只是“总预算”，不是后台额度承诺；
   - 后台单次 `actualDelayTime` 通常 ≤ 180000 ms（低电量约 60000）；`RunScope.limit()` 会取更小值；到点 `expire()` → `suspended`；
   - 若用户中途回前台，`foreground()` 取消短时任务（前台不计配额），总 deadline 继续走；再次后台重新申请；
   - UI/报告措辞建议：“任务最长 10 分钟；切后台后以系统短时额度为准，到期暂停”。
6. **所有终态释放**：`Index.send` finally 的 `Runtime.finish(scope)` 已释放；`EntryAbility.onDestroy` 已 `Runtime.stop(); Runtime.finish();`。建议 `onWindowStageDestroy` 也补 `Runtime.finish()`（当前只 `stop()`，短时请求要到 onDestroy 才取消）。
7. **可选的“前台续跑”**：若因额度不足 suspended，用户回到 App 重新发起是当前产品语义（不自动续跑）。若产品要支持“回前台继续”，需要在任务层保留 history/状态并从当前步骤续跑；这不属于平台 API 兼容，且提示词未强制。
8. **测试**（`tests/runtime.test.cjs` 当前 5 个用例）：建议补/保持：
   - harness 不提供 `getTransientTaskInfo`（模拟 API 18）→ `begin/onBackground/finish` 全程不抛错；当前 Runtime 已不调用它，应通过；
   - `expire()` 后 `cancelled` 恰为 `[requestId]`，且 `RunScope` 为 suspended；
   - 连续 `onBackground()` 两次（无 foreground）：旧 requestId 被 cancel，不泄漏（若加 `releaseDelay()` 开头）；
   - 若加 `getRemainingDelayTime`：mock 它并断言日志包含剩余时间、mock 抛错不影响业务；
   - 现有用例 `harness` 只 mock `requestSuspendDelay/cancelSuspendDelay`，对新 `expire()` 是兼容的（到期取消一次，`finish` 时 `delayId=-1` 不重复）；如改 `onBackground` 开头 `releaseDelay()`，首个 `releaseDelay` 时 `delayId=-1` 无副作用。

### 4.5 待实测的后台项（本板 API 23）

- 真实切后台（例如启动浏览器后）是否触发 `onBackground`、`requestSuspendDelay` 返回的 `actualDelayTime` 实际数值；
- 系统回调时机、回调内取消是否让进程保持存活并回到 `suspended` 文案；
- 当日额度用尽时 `getTransientTaskInfo().remainingQuota` 与 `requestSuspendDelay` 错误码（可能 9900002）；
- 反复切前后台（onBackground 多次）是否泄漏 requestId；
- 现有 `Runtime` 修改后的真实构建与真机行为（14:26 日志早于修改）。
- API 18 真机：本机没有，全部 API 18 运行行为**未实测**（尤其 `getTransientTaskInfo` 缺失、短时额度/回调策略）。不要把本板结果写成“API 18 已验证”。

---

## 5. 明文 HTTP（`http://123.60.91.241:9003`）

### 5.1 结论

**在 OH 5.1 / API 18 上不需要 `network_config`，也不需要额外的模块配置或权限；只保留 `ohos.permission.INTERNET` 即可。** 当前 `entry/src/main/module.json5:5` 已声明该权限（system_grant、normal 级别，安装即授予，无需运行时弹窗）。`TeacherDefaults.ets:2` 当前默认模型地址为 `http://123.60.91.241:9003`；`HttpJson.ets:23-28` 直接 `http.request`，无 HTTPS 强制。

### 5.2 证据

1. **SDK 23 的 `http` 接口**：`SDK23/ets/api/@ohos.net.http.d.ts:1718` 的 `request(...)` 只标 `@permission ohos.permission.INTERNET`；`createHttp`(84)、`destroy`(2241)、`RequestMethod`(2573)、`HttpDataType`(3527) 均 since 6/9/11；`maxLimit`（HTTP 512）since 11（部分文档标 12）；无任何“明文拦截/开关”API。`@ohos.net.networkSecurity.d.ts` 仅证书校验/证书锁定内容，无 cleartext 开关。
2. **SDK 工具链**：在 `SDK23/toolchains` 中搜索 `cleartextTraffic|network_config|network-security`，唯一命中是 `toolchains/configcheck/configSchema_rich.json:269-334` 的 **legacy FA `config.json`** 的 `deviceConfig.network.cleartextTraffic`（schema 要求 `app/deviceConfig/module`，是 FA 的 `config.json`，不是 Stage `app.json5`/`module.json5`）。Stage 的 module schema（`toolchains/modulecheck/module.json`）里没有网络明文/`network_config` 字段。→ **Stage 模型没有通过 module.json5 配置明文的入口**。
3. **OH 5.1.0-Release `network/http-request.md`**（官方文档）：Http 访问“需要使用 `ohos.permission.INTERNET` 权限”；该分支的 `network_config.json` 只用于**证书锁定/预置证书**（`trust-anchors`/`pin-set`），**没有** `cleartextTrafficPermitted` 的明文拦截说明。5.1 的 `photoAccessHelper`/`file-picker` 文档也均未把明文 HTTP 作为额外配置项。
4. **OH master `network/http-request.md`**（更新版本，含“明文HTTP访问权限配置说明”）：
   - `Network Kit 从 API version 18 开始默认支持明文 HTTP 功能，不可配置；从 API version 20 开始支持配置开启或关闭明文 HTTP 功能。…默认为 true。`
   - `base-config.cleartextTrafficPermitted` 可选，自 API 18 开始支持，**默认 true**；`component-config` 自 API 20 起。
   → 即：API 18 上默认允许明文；**不需要显式配置**。配置方式是把 `network_config.json` 放在 `src/main/resources/base/profile/` 由系统按固定路径加载，**没有** module.json5 metadata 引用步骤（文档也未见 `ohos.network_security_config` 之类的 metadata）。
5. **实际连通性**：主 Agent 14:37 回报“电脑端实测文本和截图视觉请求 HTTP 200；板端 curl 可到模型（无 key 返回 401）”。这证明**本板网络可达 + 明文服务端可用**；App→模型尚未跑（待实测）。若 App 请求失败，优先查路由/DNS/WiFi 或请求字段，而不是先加 `network_config`。

### 5.3 可选加固（非必需，不做也不影响 API 18）

- 如果希望显式表达“允许明文”并对未来更高版本（API 20+ 可关闭）保持稳定，可新增 `entry/src/main/resources/base/profile/network_config.json`：

```json
{
  "network-security-config": {
    "base-config": { "cleartextTrafficPermitted": true }
  }
}
```

- 注意：
  - 按 master 文档，此文件在 `resources/base/profile/` 下按固定路径自动加载，**不要**在 module.json5 里加 metadata 引用（没有这个官方机制）；
  - 目标地址是 **IP 字面量** `123.60.91.241`，不是域名；若要写 `domain-config` 的 `domains.name`，IP 不一定按域名规则匹配（文档要求“配置主域名”），最稳妥的是只写 `base-config`；
  - 该配置在 5.1 的 HTTP 文档里未出现（5.1 分支只提到证书锁定用的 `network_config.json`）；是否会被 5.1/API18 设备读取未实测。**因此标记为“可选、待实测”，不要把它写成必需项或已生效**；
  - 若加，不应影响现有 `INTERNET` 声明。
- 不要额外加 `ohos.permission.GET_NETWORK_INFO` 等：当前应用只做 HTTP 请求与 loopback HDC，不需要网络状态查询权限。

### 5.4 提醒（非平台兼容）

- 默认模型 URL 是明文 HTTP 且 `TeacherDefaults.ets:3-4` 内置了课堂默认 key；这些值会随源码/HAP 分发。报告/日志中不要打印 key；正式分发前按 `TeacherDefaults.ets` 注释清空。这不影响平台兼容性，但属于最终交付检查项。

---

## 6. 其他会阻止真机编译/运行的问题

### 6.1 签名与安装（已确认部分）

- `build-profile.json5` 当前 `signingConfigs: []`；`assembleHap` 产物是 `entry-default-unsigned.hap`。未签名 HAP 不能直接装到真机。
- 主 Agent 已新增 `scripts/sign-local.ps1`（调用 `SDK23/toolchains/lib/hap-sign-tool.jar sign-app -mode localSign ... -compatibleVersion 18`）和本地测试签名材料 `signing-local/`（已被 `.gitignore` 忽略）；`entry-default-signed.hap`（14:28:06）存在；`bm dump` 已确认本板安装 `com.clawmate.ohstarter`，14:28 冷启动成功（`reports/initial-launch.jpeg` 等）。
- 风险/待办：
  - 教师设备必须使用**与该设备匹配的签名/Profile**；本地 `clawmate-profile.p7b` 是本地调试 profile，未必能在教师板安装（尤其不是同一证书链/UDID 时）。最终交付要说明“本机可装；教师机需换教师签名”。
  - `scripts/sign-local.ps1` 里写死 `-compatibleVersion 18`，与 build-profile 的 compatible 18 一致；若后续调高需同步。
  - `bundleName` 已改为 `com.clawmate.ohstarter`（`AppScope/app.json5`）；`HOST_BUNDLE`（`OpenHarmonySelfHdcExecutor.ets:29`）与之硬编码耦合，后续改包名必须同步，否则 `returnHost()` 会启动失败。按任务要求“bundleName 更改无妨”但需一致。
- API 18 真机的签名/安装**未验证**；本板验证的是 API 23。

### 6.2 新 Self-HDC 代码与平台 API（快照 14:40）

- `OpenHarmonySelfHdcExecutor.ets` 新增的平台依赖只有：`pasteboard`（`@kit.BasicServicesKit`，1、181-186 行）、`util`（`@kit.ArkTS`，2、103、115-116、134 行）。两者均已审：**API 18 可用，无需新增权限**。
- `DeviceView.ets`、`SelfHdcEndpoint.ets`、`ShellQuote.ets`、`hdc/HdcError.ets`、`hdc/HdcProtocol.ets`、`hdc/HdcShellClient.ets`、`hdc/HdcSelfHdc.ets`、`hdc/HdcTransport.ets`、`hdc/index.ets`：纯 TypeScript/ArkTS 逻辑/类型，无 `@kit`/`@ohos` 导入（`HdcProtocol.ets:41` 只 import `./HdcError`；`HdcShellClient.ets:13-15` 只 import 本地模块；`index.ets` 只 re-export 本地模块）；不涉及 OH API 最低版本，Node 测试可直接加载纯逻辑。
- **transport 已落地（14:36–14:37）**：`hdc/HdcTcpTransport.ets` 是唯一 `import { socket } from '@kit.NetworkKit'` 的 HDC 文件（`:15`）；`HdcSelfHdc.ets:6` 默认用它构造 `HdcShellClient`；`OpenHarmonySelfHdcExecutor.ets:6` 从 `./hdc` 取 `createHdcSelfHdcClient`，快照已可解析。**这些新文件尚未进入成功构建日志**，需重建验证；同时需真机验证握手/命令（协议逻辑由 `hdc-protocol` 负责；API 层审计如下）。
- **socket API 逐项审计（`HdcTcpTransport.ets`，对照 `SDK23/ets/api/@ohos.net.socket.d.ts`）**：
  - `socket.constructTCPSocketInstance()`（`:54`）：min @since 7；无 `@permission` 标注（后续操作要求 INTERNET）；返回 `socket.TCPSocket`。
  - `tcp.bind({address:'0.0.0.0', port:0, family:1})`（`:85`）：`bind(NetAddress): Promise<void>` min 7，`@permission INTERNET`；`NetAddress{address, port?, family?}` 来自 `connection.NetAddress`，`family` 1=IPv4/2=IPv6（`SDK23/ets/api/@ohos.net.connection.d.ts:2007-2035`，min 8/12）。`0.0.0.0:0` 是“任意本地端口”的常见写法，**是否需先 bind / 是否被 OH 5.1 接受待真机**。
  - `tcp.connect({address:{address:host, port, family:1}, timeout: timeoutMs})`（`:86-89`）：`connect(TCPConnectOptions): Promise<void>` min 7，`@permission INTERNET`；`TCPConnectOptions{address, timeout?}` min 7（`@ohos.net.socket.d.ts:2065-2093`）。连接到 `127.0.0.1:8710`。
  - `tcp.send({data: buffer})`（`:121`）：min 7，INTERNET；`TCPSendOptions.data: string | ArrayBuffer`（`d.ts:2116+`、`:187`）。代码将 `Uint8Array` 拷贝成独立 `ArrayBuffer` 再发送（避免底层复用），合理。
  - `tcp.on('message', (info: socket.SocketMessageInfo) => ...)`（`:61`）：min 7（`d.ts:2605`）；`SocketMessageInfo.message: ArrayBuffer`（`d.ts:529`，`SocketMessageInfo` min 10）；`new Uint8Array(info.message)` 并复制，合理；INTERNET 权限。注意回调里 **不要做长耗时同步处理**；`HdcShellClient` 立即拆帧，OK。
  - `tcp.on('close', ...)`（`:75`）→ 匹配 `on(type:'connect'|'close', Callback<void>)`（`d.ts:2645`，min 7）；`tcp.on('error', ...)`（`:78`）→ `on('error', ErrorCallback)`（`:2677`，min 7）；`tcp.off('message'|'close'|'error')`（`:144-146`）匹配 `off('message')`（`:2629`）/`off('connect'|'close')`（`:2661`）/`off('error')`（`:2693`），均 min 7。
  - `tcp.close()`（`:151`）：`close(): Promise<void>`（`:2441`）min 7，INTERNET。
  - **结论：`HdcTcpTransport.ets` 使用的全部 socket 重载/事件名/字段在 API 18 可用；只依赖 `ohos.permission.INTERNET`（已声明）；未使用 UDS/TLS/代理/API 20+ 能力。** 待确认项：真实板 `bind('0.0.0.0',0)` + `connect(127.0.0.1:8710)` 行为、`on('close')`/`on('error')` 触发语义、`message` 分片/粘包（协议层已测，socket 层待真机）。
- 若要换实现：改用 `@ohos.net.socket` 其它能力（如 UDS/TLS）需另审；`@kit.NetworkKit` 同时导出 `socket` 与 `http`，当前 `module.json5` 的 INTERNET 也覆盖 TCP。
- `OpenHarmonySelfHdcExecutor.ets:57-61` 的候选应用目录（`com.ohos.note`、`ohos.samples.distributedcalc`、`meow.liny.browser.cat.uwu`）与 `HOST_BUNDLE` 是与本板实测绑定的常量；本板 `bm dump` 证明三者均已安装；换板时需按元数据确认（不是平台 API 差异）。

### 6.3 中文输入方案（`pasteboard.setData` + HDC keyEvent）的兼容性审计

主 Agent 14:37 回报：`uitest uiInput text '中文'` 会误触并打开 WLAN 设置（ASCII 正常），准备改为 App 端 `pasteboard.setData` + `uitest uiInput keyEvent 2072 2038`（Ctrl+V）粘贴，待构建验证。对此方案的平台审计：

- **`pasteboard` 写入/清空无需权限**：
  - `SDK23/ets/api/@ohos.pasteboard.d.ts`：`getSystemPasteboard()` 6/9（`:302`）、`createData(mimeType, value)` 6/9（`:213`）、`MIMETYPE_TEXT_PLAIN` 7（`:100`）、`SystemPasteboard.setData(PasteData): Promise<void>` 9（`:1610`）、`clearData(): Promise<void>` 9（`:1371`）；这些声明前**没有 `@permission`**。
  - 只有 `getData()/getDataSync()` 自 **API 12** 起要求 **`ohos.permission.READ_PASTEBOARD`**（`:1459,1636` 等；system_basic，普通应用不能常规申请）。当前只写不读 → **不需要加任何权限**；**不要为了调试把 `getData` 加进 App**。
  - 本板 syscap 有 `SystemCapability.MiscServices.Pasteboard`（已确认）。
- **可用性**：`setData`/`clearData` 均 since 9，API 18 可用；`createData` 的 `(mimeType, value)` 重载在 14:37 源码中 `pasteboard.createData(pasteboard.MIMETYPE_TEXT_PLAIN, text)` 类型匹配；`await board.setData(data)` 后再发 keyEvent；`clearData()` 在 try 里（`:186`），符合“剪贴板是系统共享状态、用完清理”的习惯。
- **官方约束/错误码**（`@ohos.pasteboard` 文档 & d.ts `:1591-1607`）：写入可能抛 `401`、`27787277`（Another copy or paste operation is in progress）、`27787278`（Replication is prohibited）；剪贴板同一时间只支持一个复制操作；内容大小上限默认 128 MB（远大于 2000 字符）。当前 `setData`/`clearData` 抛错会让 `execute()` 抛给 AgentRunner（任务失败）并记录真实错误；建议错误文案中带上 `BusinessError.code`，便于真机定位。
- **未发现**“后台应用禁止写剪贴板”的官方限制；写入不要求前台。但主 Agent 正待真机验证，标记“待实测：App 在后台（操作其他 App 时）`setData` 是否成功、系统是否弹提示、HDC `keyEvent 2072 2038` 是否稳定触发 Ctrl+V”。
- 注意 `clearData()` 是清空**整个系统剪贴板**：会清掉用户原本的剪贴板内容。这是既有产品行为取舍；若在意，可改为只在粘贴成功后清理，或保留。非平台阻塞。
- `uitest uiInput keyEvent 2072 2038` 是设备 shell 工具行为（非 App SDK），本次不深入；主 Agent 已在真机验证中。

### 6.4 ArkUI / 生命周期 API（均 ≤18）

已核对（`SDK23/ets/component/*.d.ts`、`SDK23/ets/api/@ohos.arkui.UIContext.d.ts`、`@ohos.app.ability.UIAbility.d.ts`、`@ohos.window.d.ts`）：

- `getUIContext()`（custom component）最低 11（后续文档修订 12/18）；`getFocusController()` 12、`clearFocus()` 12；`getPromptAction()` 11、`showToast()` 11；`scrollEdge()` 11/12；`copyOption()` 10/11。全部 ≤18 → 当前 `Index.ets:140-141`、`Scroll`、`Text.copyOption` 在 API 18 可用。
- `UIAbility` 生命周期 `onCreate/onWindowStageCreate/onForeground/onBackground/onDestroy/onWindowStageDestroy` 均 since 9；`WindowStage.loadContent(path, callback)` since 7/9。
- `UIAbilityContext.startAbility(want, options?)` 的 Promise 重载：SDK 23 标 `@since 18`（`SDK23/ets/api/application/UIAbilityContext.d.ts:767`；`startAbility(want, options)` 带/不带 callback 版本为 18；`startAbility(want, callback)` 为 14；均 ≤18）。目标 API 18 正好可用；`Index.ets:244` 的 `Runtime.context.startAbility({bundleName, abilityName})` 未带 options，兼容。**这是一个正好卡在 18 的边界 API，API 18 真机必须实测**；若某 5.1 构建缺该重载，可改用 `startAbility(want, callback)`（14）或复用已有 Self-HDC `aa start` 路径返回。启动跨应用 Ability 还需目标 `exported:true` 且可见（`16000004`），属于设备/目标 App 元数据问题，不是 API 版本问题。
- 未发现 HarmonyOS-only 的 ArkUI 组件/属性；`@Builder`、`@State`、`ForEach`、`TextInput`、`Toggle`、`Image`、`Scroll`、`CopyOptions.LocalDevice` 等均为 OH 既有组件。
- `Index.ets:140-141` 的 `showToast` 有 “may throw” 警告，且 `showLatest()` 在 `send()` 的 try 之前调用（`Index.ets:159` 附近）；建议 try/catch，避免 toast 异常把 `running` 留在 true。非平台阻塞。

### 6.5 构建/交付层面

- 重建必做：因为 14:26 构建早于 `Runtime`/`HttpJson`/`Index`/`TeacherDefaults`/`OpenHarmonySelfHdcExecutor`/`hdc/*` 的最新改动；`hdc` transport 已在 14:36–14:37 补齐，可直接重跑 `scripts/build.ps1`（预期仍有 `backgroundTaskManager` syscap warnings；新增 `HdcTcpTransport.ets` 的 socket 类型需这次构建确认，按 @since 审计不应有 error）。
- `scripts/build.sh` 是 macOS DevEco 路径旧脚本；Windows 使用新增 `scripts/build.ps1`。不影响平台兼容，但交付时说明用哪个。
- `hvigorfile.ts`、`oh-package.json5`、`hvigor-config.json5` 未发现 OH 不兼容项；`modelVersion 6.0.2` 与 OH SDK 23 实构建通过。
- `deviceTypes: ["default"]` 符合课程板（本板 `const.product.devicetype=default`）；`phone/tablet` 已改为 `default`，不要回退。
- `requestPermissions` 目前只有 `INTERNET`；使用短时后台/Pick/Pasteboard/HTTP 均**不需要**新增（pasteboard 写入无权限；picker 无权限；短时任务无权限；`KEEP_BACKGROUND_RUNNING` 只在做长时任务时才需要，而本方案不做）。

---

## 7. 已确认 vs 待实测

### 7.1 已确认（有 SDK / 官方文档 / 本机构建 / 只读设备证据）

- 所有 `@kit` 导入与所用符号存在于 OH SDK 23；除旧版 `getTransientTaskInfo`（20，已删）外，当前调用最低 `@since` 全部 ≤18。
- 14:26 构建在 `compileSdk 23 / compatibleSdk 18 / runtimeOS OpenHarmony` 下成功生成 HAP；无 ArkTS error；只有 syscap 与 throws 警告（旧 Runtime 行号）。
- 本机 OH SDK 23 = 6.1.0.32；实际板 = SysLong RoboPi / OpenHarmony 6.1.0.35 / API 23 / default；`com.clawmate.ohstarter` 已安装（compileSdk 6.1.0.32）。
- 本板 syscap 有 TransientTask/ContinuousTask、PhotoAccessHelper.Core、UserFileService、Pasteboard、NetStack、Preferences 等；已装 `com.ohos.photos`、`com.ohos.filepicker`、`com.ohos.note` 等。
- 短时任务：`requestSuspendDelay`/`cancelSuspendDelay`/`getRemainingDelayTime` since 9；`getTransientTaskInfo` since 20；额度默认单日 10 分钟/单次最大 3 分钟/低电量 1 分钟；同一时刻最多 3 个；仅前台或 onBackground 申请；回调须 cancel；长时任务无 GUI 自动化模式、TASK_KEEPING 仅 2in1、类型不符会被管控。
- Picker 无需权限；返回 URI 为临时只读；5.1 文档明确退后台后临时权限失效；`FileUri.name` 可用；`fs.open(uri)`/URI 读取 since 11；`packToData(PixelMap)` since 13；`DocumentViewPicker(context)` since 12。
- 明文 HTTP：API 18 默认允许；只需 INTERNET；无需 `network_config`/module 配置；SDK 的 cleartext 字段只属于 FA 旧配置。
- `pasteboard.setData/clearData` 无权限、since 9；`getData` 需要 `READ_PASTEBOARD`（12+，system_basic）→ 不要读。
- `Index.ets:287` 的 Image 沙箱 URI 写法按官方文档应改为 `fileUri.getUriFromPath(a.preview)`。
- 模板/文档：`docs/HDC_SELF_CONTROL.md:147-148` 建议的“优先长时任务”不适用于 OH 5.1 GUI 自动化（需修正表述）；`docs/07-browser-integration.md:175-177` 的额度失败样例与 API 20 说明已纳入本报告。

### 7.2 待实测（主 Agent 真机 / 教师板）

| 项 | 现状/原因 | 建议验证 |
|---|---|---|
| **API 18 真机全部运行行为** | 本机只有 API 23 板；没有 API 18 SDK/设备 | 用教师 5.1/API18 板跑：冷启动、Picker、短时任务、HTTP；报告中明确区分 |
| App → 模型 HTTP（板端） | 主 Agent 14:37：电脑→模型 HTTP 200；板 curl 无 key 401；**App 内请求未跑** | 填默认 URL/Key，发一次文本问答，检查状态与日志；`http` 预期无需额外配置 |
| PhotoViewPicker / DocumentViewPicker 实机 | 系统应用与 syscap 具备；尚未跑 | 分别选图/选 txt；确认返回、`fileUri.name`、`fs.open` 读、确认导入；切后台后确认是否临时授权失效 |
| 图片预览 `Image`（§3.5） | 文档确认当前写法错；未真机看 UI | 导入图片后看 64×64 缩略图；改 `fileUri.getUriFromPath` 前后对比 |
| 短时任务真机 | Runtime 已改但未在真机验证；14:26 构建早于改动 | 启动浏览器后看日志：`actualDelayTime`；等待到期回调；确认 suspend 文案与 `cancelSuspendDelay`；查 `getRemainingDelayTime` |
| `getTransientTaskInfo` 在本板（API23） | 已从 Runtime 移除；可选恢复 | 若恢复诊断，验证日志出现“今日剩余额度”；API18 不存在由 @since 决定 |
| 中文剪贴板粘贴 | 主 Agent 正待构建验证 | 后台执行 input 中文；确认 `setData` 成功、Ctrl+V 生效、`clearData` 后用户剪贴板影响、错误码 27787277/27787278 |
| 新 HDC transport / 最新构建 | `hdc/` 含 `index.ets`、`HdcTcpTransport.ets`（14:36–14:37 落地），socket API 已按 @since 审计 ≤18；**尚未进入成功构建日志，也未真机跑过** | 重建检查 warnings/errors；真机 open→握手→id→bm→aa→snapshot_display→uitest→base64 全链路；确认 `bind(0.0.0.0:0)`/connect/close/error 事件与分片 |
| 教师签名/安装 | 本地自签名已装本板；教师板未知 | 用教师 profile 重签、安装、冷启动；不要复用本地 p7b 假设可装 |
| `pasteboard` 后台写入限制 | 官方未见明确禁止；真机未验证 | 上述中文输入实测即为验证 |
| 可选 `network_config.json` | 5.1 文档未载、master 才有；非必需 | 如添加，验证不破坏；不添加时确认明文仍可用 |

---

## 8. 证据索引（便于复核）

### 8.1 SDK 文件（`SDK23\ets\...`，行号基于 6.1.0.32）

- `api\@ohos.resourceschedule.backgroundTaskManager.d.ts`：`requestSuspendDelay` 481；`cancelSuspendDelay` 426；`getRemainingDelayTime` 462；`getTransientTaskInfo` 493（@since 20）；`TransientTaskInfo` 159（20）；`startBackgroundRunning` 591（9）、616（12）；`stopBackgroundRunning` 783（9）；`BackgroundMode` 920-992；`ContinuousTaskRequest` 45（21）；`requestAuthFromUser` 111（22）。
- `api\@ohos.file.photoAccessHelper.d.ts`：`PhotoViewMIMETypes` 4308（10）；`BaseSelectOptions` 4492（10）；`PhotoSelectOptions` 5022（10）；`PhotoSelectResult` 5179；`photoUris` 5207（10）；`PhotoViewPicker` 5284（10）；`select` 5324（10）。
- `api\@ohos.file.picker.d.ts`：`DocumentSelectOptions` 578（9）；`fileSuffixFilters` 628（10）；`maxSelectNumber` 653（10）；`DocumentViewPicker` 843（9）；`constructor(context)` 863（12）；`select` 899（9）。
- `api\@ohos.file.fs.d.ts`：`open` 5059（9，URI 支持说明 5008-5010，11）；`access` 471（9）；`close` 726（9）；`read` 5543（9）；`stat` 6877（9）；`write` 7759（9）；`unlink` 7515（9）；`rename` 6424（9）。
- `api\@ohos.file.fileuri.d.ts`：`FileUri` 51（10）；`constructor` 75（10）；`name` 99（10）；`getUriFromPath` 162（9）。
- `api\@ohos.multimedia.image.d.ts`：`createImageSource(buf)` 4903（6）；`createImagePacker` 5021（6）；`getImageInfo` 5597（7）；`createPixelMap(options)` 9739（7）；`packToData(PixelMap)` 10865（**13**）；`PackingOption` 3177；`format` 3202、`quality` 3227（6）；`desiredSize` 3618（7）。
- `api\@ohos.util.d.ts`：`TextEncoder` 788（7）；`encodeInto` 917（9）；`Base64Helper` 3158（9）；`encodeToStringSync` 3290（9）；`decodeSync` 3027/3347（8/11）；`TextDecoder` 511（7/10）；`decodeWithStream` 718（10）。
- `api\@ohos.data.preferences.d.ts`：`Options` 190（10）；`getPreferences(context, options)` 411（10）；`get` 1079（9）；`put` 1437（9）；`flush` 1733（9）。
- `api\@ohos.net.http.d.ts`：`createHttp` 84（6）；`HttpRequestOptions` 132；`extraData` 179（6）；`expectDataType` 201（9）；`header` 267（6）；`readTimeout` 289（6）；`connectTimeout` 311（6）；`maxLimit` 512（11）；`request` 1718（6；`@permission ohos.permission.INTERNET`）；`destroy` 2241（6）；`HttpResponse` 3607；`result` 3632；`responseCode` 3682。
- `api\@ohos.pasteboard.d.ts`：`MIMETYPE_TEXT_PLAIN` 100（7）；`createData` 213（6/9）；`getSystemPasteboard` 302（6/9）；`SystemPasteboard` 1252；`clearData(): Promise` 1371（9，无 permission）；`setData(PasteData): Promise` 1610（9，无 permission）；`getData()` 1459/1636（`@permission ohos.permission.READ_PASTEBOARD`，12）。
- `api\@ohos.net.socket.d.ts`（`HdcTcpTransport.ets` 已用，已审）：`constructTCPSocketInstance` 91（7）；`TCPSocket` 2235；`bind` 2257/2279（7，INTERNET）；`connect` 2320/2361（7，INTERNET）；`send` 2383/2405（7，INTERNET）；`close` 2423/2441（7，INTERNET）；`on('message')` 2605 / `off('message')` 2629（7/10/11）；`on('connect'|'close')` 2645 / `off` 2661（7/10）；`on('error')` 2677 / `off` 2693（7/10）；`SocketMessageInfo` 4432（10/11，`message: ArrayBuffer` 529）；`TCPConnectOptions` 2065（7/10，`timeout` 2093）；`TCPSendOptions` 2116（`data: string | ArrayBuffer` 187/658）。`NetAddress` 别名见 `api\@ohos.net.connection.d.ts:1993-2035`（family 1=IPv4、2=IPv6，min 8/12）。`kits\@kit.NetworkKit.d.ts` 导出 `socket`。
- `api\@ohos.arkui.UIContext.d.ts`：`FocusController` 3312（12/22）；`clearFocus` 3326（12）；`getFocusController` 4514（12）；`getPromptAction` 4107（11）；`showToast` 1015（11）。
- `component\common.d.ts`：`getUIContext()` 30707（11/12/18）；`copyOption` 10/11；`component\scroll.d.ts`：`scrollEdge` 541（11/12）。
- `api\@ohos.app.ability.UIAbility.d.ts`：生命周期 9；`api\ohos.window.d.ts`：`loadContent(path, cb)` 5128（7/11）；`api\application\UIAbilityContext.d.ts`：`startAbility(want, options?): Promise` 767（18）。
- `api\@internal\full\global.d.ts`：`canIUse(syscap)` 727（10/11）。
- `toolchains\lib\PermissionDefinitions.json`：`ohos.permission.KEEP_BACKGROUND_RUNNING`（grantMode `system_grant`, availableLevel `normal`, availableType `NORMAL`, since 8）；`ohos.permission.INTERNET`。
- `toolchains\modulecheck\module.json`：ability `backgroundModes` enum（dataTransfer/audioPlayback/audioRecording/location/bluetoothInteraction/multiDeviceConnection/wifiInteraction/voip/taskKeeping/avPlaybackAndRecord/specialScenarioProcessing）。
- `toolchains\configcheck\configSchema_rich.json:269-334`：仅 FA `config.json` 的 `deviceConfig.network.cleartextTraffic`。
- `ets\oh-uni-package.json`：`apiVersion: "23"`, `version: "6.1.0.32"`（所有组件同）。

### 8.2 仓库文件 / 构建 / 实机

- `repo\.hvigor\outputs\build-logs\build.log`：`:372` 6.1.0.32；`:587` `sdkInfo: 'true:23:6.1.0.32:Release'`；`:691-699` 旧 Runtime syscap warnings；`:770` CompileArkTS 完成；`:849` BUILD SUCCESSFUL。（该日志在 14:26:17；之后源码已变）
- `repo\entry\build\default\outputs\default\`：`entry-default-unsigned.hap`（14:26:17）、`entry-default-signed.hap`（14:28:06）。
- `hdc list targets` → `51010144473658414bb200498149ac00`；`param get` 输出见 §1.1；`bm dump -a` 已装列表；`cat /system/etc/syscap.json` 匹配项见 §1.2。
- `repo\entry\src\main\module.json5:5`（INTERNET）；`repo\build-profile.json5:8-11`（SDK 18/23/OpenHarmony）；`repo\AppScope\app.json5:1`（`com.clawmate.ohstarter`）。
- `repo\entry\src\main\ets\pages\Index.ets:155`（600000）、`:161`（Runtime.begin）、`:190`（Runtime.finish）、`:287`（Image bug）、`:139-141`（showLatest）。
- `repo\entry\src\main\ets\platform\Runtime.ets:12-57`（当前修正版）；`HttpJson.ets:7-40`；`Files.ets:13-110`；`OpenHarmonySelfHdcExecutor.ets:1-2,6,29,57-70,103,115-116,134,181-186`；`hdc\HdcProtocol.ets:1-41`；`hdc\HdcTcpTransport.ets:15,54,61-89,121,144-151`；`hdc\index.ets`、`HdcSelfHdc.ets:6`；`hdc\` 全部 7 个文件（HdcError/HdcProtocol/HdcTransport/HdcTcpTransport/HdcShellClient/HdcSelfHdc/index）。
- `repo\docs\07-browser-integration.md:159-177`（HarmonyOS 实测/额度失败样例/API20 提醒）；`repo\docs\HDC_SELF_CONTROL.md:147-148`（需按 §4.3 修正的长时任务建议）；`repo\README.md:26-27,66,200`（API18 目标）。

### 8.3 官方文档（本次引用）

- OpenHarmony 5.1.0-Release `zh-cn/application-dev/network/http-request.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/network/http-request.md>（只需 INTERNET；network_config 仅证书锁定）
- OpenHarmony master `zh-cn/application-dev/network/http-request.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/master/zh-cn/application-dev/network/http-request.md>（明文 HTTP：Network Kit 自 API 18 默认支持；`cleartextTrafficPermitted` 默认 true；component-config 20+）
- OpenHarmony 5.1.0-Release `zh-cn/application-dev/task-management/transient-task.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/task-management/transient-task.md>（申请时机、3 个上限、单日 10min/单次 3min/低电量 1min、回调内取消、超时终止）
- OpenHarmony 5.1.0-Release `zh-cn/application-dev/task-management/continuous-task.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/task-management/continuous-task.md>（类型/权限/backgroundModes/业务一致性管控/2in1 限制）
- OpenHarmony 5.1.0-Release `zh-cn/application-dev/file-management/select-user-file.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/file-management/select-user-file.md>（Picker 无权限、URI 临时只读、退后台失效、fs.open URI）
- OpenHarmony 5.1.0-Release `zh-cn/application-dev/media/medialibrary/photoAccessHelper-photoviewpicker.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/media/medialibrary/photoAccessHelper-photoviewpicker.md>（PhotoViewPicker 无需权限、返回后再读、openSync URI）
- OpenHarmony 5.1.0-Release `zh-cn/application-dev/reference/apis-core-file-kit/js-apis-file-fileuri.md`：<https://raw.githubusercontent.com/openharmony-rs/openharmony-docs/OpenHarmony-5.1.0-Release/zh-cn/application-dev/reference/apis-core-file-kit/js-apis-file-fileuri.md>（沙箱 URI `file://<bundleName>/<path>`、getUriFromPath 示例）
- Image 沙箱图片 FAQ（华为开发者文档，官方）：<https://developer.huawei.com/consumer/cn/doc/doccenter-dev-faq/faqs-arkui-849>
- 剪贴板读取权限变更（OpenHarmony 5.0.0.18 changelog，openharmony-rs 镜像）：<https://github.com/openharmony-rs/openharmony-docs/blob/e42bd18a89ff75e48e3effdf3d58748376c2caec/en/release-notes/changelogs/OpenHarmony_5.0.0.18/changelogs-pasteboard.md>
- 使用剪贴板进行复制粘贴（OpenHarmony docs 镜像）：<https://github.com/openharmony-rs/openharmony-docs/blob/1b04f7a5cbee345b19bbed87013cbf08866c623e/zh-cn/application-dev/basic-services/pasteboard/use-pasteboard-to-copy-and-paste.md>

> 说明：官方文档为外部资料，仅作规范依据；最终“是否真机生效”仍以 5.1/API18 与 API23 板实测为准（见 §7.2）。

---

## 9. 建议的最小修改清单（给主 Agent）

1. `Index.ets:287`：`Image('file://' + a.preview)` → `Image(fileUri.getUriFromPath(a.preview))`（并在 `Index.ets` import `fileUri` from `@kit.CoreFileKit`）。**必改（UI 预览）**。
2. `Runtime.ets`：`onBackground` 开头 `Runtime.releaseDelay()`；`requestSuspendDelay` 成功后用 `getRemainingDelayTime(requestId)` 报告；可选 `typeof backgroundTaskManager.getTransientTaskInfo === 'function'` 再做 API20 诊断；`canIUse('SystemCapability.ResourceSchedule.BackgroundTaskManager.TransientTask')` 守卫。**建议改（可诊断/健壮）**。
3. `EntryAbility.onWindowStageDestroy`：`Runtime.stop(); Runtime.finish();`（或至少 finish）。**建议改**。
4. `docs/HDC_SELF_CONTROL.md:147-148`：把“优先长时任务”改为“OH 5.1 无匹配长时类型；短时任务到期暂停”，避免后续误加 `KEEP_BACKGROUND_RUNNING`/错类型 `backgroundModes`。**建议改文档**。
5. 重建验证新 `hdc/`（`HdcTcpTransport` socket 类型/权限/syscap）并做真机握手；补齐 `tests/runtime.test.cjs` 的 API18/回调/重复 onBackground 用例。
6. 不改：`Files.ets` 的 Picker 选择与读取实现、`http`、`util`、`preferences`、图片编解码、ArkUI 组件、`@kit` 导入；**无需** `network_config`、**无需**额外权限、**不要**加 `KEEP_BACKGROUND_RUNNING`/长时模式、**不要**加 `READ_PASTEBOARD`。

（完）
