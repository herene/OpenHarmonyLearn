# oh-hello-world

参考《西安631所OpenHarmony培训-day3-中文版.pptx》第 13、15–17 页实现的 OpenHarmony Stage 模型应用，使用 ArkTS 和 ArkUI。

启动后显示 `Hello World!`，并提供文本输入框、更新按钮、加粗开关，以及可显示、隐藏和增删条目的歌曲列表示例。核心代码位于：

- `entry/src/main/ets/entryability/EntryAbility.ets`：继承 `UIAbility`，在窗口创建时加载 `pages/HomePage`，并处理加载错误。
- `entry/src/main/ets/pages/HomePage.ets`：用 `@Entry` 声明页面入口、`@Component` 声明组件、`@State` 保存文本、输入内容和开关状态。
- `entry/src/main/ets/components/RenderingControlDemo.ets`：通过 `if / else if / else`、`ForEach` 和 `@StorageLink` 演示渲染控制。
- `entry/src/main/resources/base/profile/main_pages.json`：注册首页路由。

## 基础组件与交互

- `Text`：以 24 号字体显示文本，长文本在一行内省略显示。
- `TextInput`：通过 `onChange` 将输入内容保存到 `inputText`。
- `Button`：点击“更新文字”后，将去除首尾空白的输入赋给 `text`；空输入恢复 `Hello World!`。
- `Toggle`：使用 `ToggleType.Switch`，通过 `onChange` 更新 `isBold`，控制显示文本是否加粗。
- `Column` / `Row`：基础控件在页面顶部按三行紧凑排列，行间距 8 vp，输入框与按钮共用一行，输入框和按钮高度均为 40 vp。渲染控制示例位于其下方。
- `Scroll`：内容超过屏幕高度时可以滚动。后续控件可以继续添加到首页的 `Column` 中。

## 渲染控制（课件第 16、17 页）

第 16 页介绍容器组合，第 17 页介绍条件渲染、循环渲染以及通过 `@StorageLink` 访问应用状态。对应实现都在 `RenderingControlDemo.ets` 中：

- **条件渲染**：关闭“显示”开关时创建隐藏提示；开关打开但列表为空时创建空列表提示；有数据时创建 `SongList` 组件。隐藏列表会移除对应 UI，歌曲数据仍保留在 `AppStorage` 中。
- **循环渲染**：`SongList` 中的 `ForEach` 为每首歌曲生成一个 `Text`，使用歌曲 `id` 作为稳定且唯一的键。点击“添加一首”或“移除末首”后，列表和数量会自动更新。
- **共享状态**：`RenderingControlDemo` 和 `SongList` 都使用 `@StorageLink('playList')`，连接同一份歌曲数组。默认包含三首示例歌曲；这是内存中的应用状态，不是持久化存储。示例仅展示列表，不播放音频。
- **紧凑布局**：新增区域间距为 8 vp，两个操作按钮同排、高度 32 vp，歌曲文本高度 28 vp。

可以依次尝试：添加歌曲 → 关闭开关 → 在隐藏时添加歌曲 → 打开开关查看更新后的列表 → 连续移除至空列表。列表为空时，“移除末首”按钮会禁用。

## 在 DevEco Studio 中运行

1. 打开本项目目录 `oh-hello-world`，等待工程同步完成。
2. 使用 OpenHarmony SDK API 23（本机已安装 6.1.0.42）。工程最低兼容 API 13。
3. 在 **File > Project Structure > Signing Configs** 中配置本项目的调试签名。根目录 `build-profile.json5` 的 `app.products` 中，`default` 产品通过 `"signingConfig": "default"` 引用 `app.signingConfigs` 中同名的签名配置。仅生成签名文件而未关联产品时，构建会提示 `No signingConfig found for product default`，只输出 unsigned HAP。
4. 连接 OpenHarmony 设备或启动兼容的模拟器，选择 `entry`，点击 **Run**。

`local.properties` 已配置本机 SDK 路径，并已加入 `.gitignore`。换一台电脑时，请通过 DevEco Studio 配置当地的 SDK 路径。

工程没有第三方依赖。签名材料由 DevEco Studio 为本项目配置；未配置签名时可以编译生成 unsigned HAP，设备安装通常需要签名后的 HAP。
