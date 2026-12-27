# Day 1 · OpenHarmony 编译与烧录实践

> 依据：`20261214/01-课件/OpenHarmony_RoboPi_图解实操_v37.pptx`，全 114 页（含备注与附录）；以下页码为课件页序。原工作记录见 [[2026-12-14]]，本笔记整理操作路线和知识点，是课件学习版，不将课件示例当作本人实测。

## 1. 整机路线：从源码到开机的四步

**获取源码 → 编译系统 → 写入镜像 → 启动验证**（p.6–8）。“编系统”和“用电脑编 App 再装 HAP”是两条不同路径；Day 1 先走系统镜像链路。

| 工作端 | 职责 | 关键工具 |
| --- | --- | --- |
| 个人 Windows 电脑 | SSH、烧录、运行宿主侧调试命令 | MobaXterm、RKDevTool、PowerShell + HDC |
| 云端 Linux 编译主机 | 保存源码、工具链和构建输出 | Ubuntu 22.04、repo、build.sh、GN/Ninja |
| RoboPi 开发板 | 从镜像启动，提供系统与应用运行环境 | RK3588、LPDDR、eMMC、USB OTG/HDC |

- 现场只需配套 12V 电源和 Type-C USB OTG 数据线，无需外接显示器（p.5、p.45）。
- **镜像 vs 应用**：系统镜像决定设备能启动哪套系统；HAP 是装进系统的应用。改应用不必重编整个系统（p.16、p.83、p.144）。

## 2. 远端看构建：不要把多仓库当成一个文件夹

- **远端与本地分开**：Windows 登录编译机只查看源码与既有产物；共享环境的完整构建已提前完成，课堂不重做全量系统编译（p.7、p.33–36）。
- **manifest 解决“拉哪些代码”**：OpenHarmony 由 300 多个 Git 仓库组成；repo 按 manifest 批量取回。RoboPi 用产品清单 `.repo/manifests/chipsets/robopi.xml`，可追踪各仓库的版本（p.24–29）。
- **产品配置 + BUILD.gn 解决“编译什么”**：源码放在磁盘不等于进入镜像；板级配置、编译规则、产品所选模块共同决定最终产物（p.28–29、p.35）。
- **构建入口和流水线**：`build.sh` 传产品名并协调各阶段；GN 生成 Ninja 构建规则，Ninja 按依赖并行编译。增量构建跳过未变目标，最终重新打包受影响分区（p.31–33）。

## 3. 为什么烧录是“整套”的

- 检查的是相互匹配的一整套镜像：`MiniLoaderAll.bin` 引导、`parameter.txt` 分区表、11 个 `.img` 分区镜像，共 **13 项**，不是只刷一个 `system.img`；避免混用版本（p.35、p.42、p.49）。
- 在 **Loader 模式**刷写，使用随镜像配套的 `RKDevTool`。连接状态错误先查供电、USB OTG、驱动、设备与按键；只接单板，勾选整套 13 项后才执行。刷写与校验期间保持供电/数据线稳定（p.38–51）。
- 烧录完成重启只代表镜像已写入，仍须用 HDC 与设备侧输出确认系统版本、硬件架构、无线、锁屏、预装应用与正常重启（p.59–81）。

## 4. 最小实操与验机

```powershell
# 1. SSH 到分配的编译主机后，只读检查
cd ~/openharmony
ls -lh out/robopi/packages/phone/images/
tail -n 6 build.log

# 2. 在 Windows: 校验所选镜像包 -> Loader 单机接线 -> 整套写入 -> 等待重启
# 3. 切换 Windows PowerShell 的工具目录，USB 已连接后查系统
.\hdc.exe list targets
.\hdc.exe shell param get const.ohos.fullname
.\hdc.exe shell param get const.ohos.apiversion

# 4. 进入交互式 shell；退出返回电脑
.\hdc.exe shell
uname -m
exit
```

- 前两条命令用于核对构建信息与分区产物；`tail` 是查看日志尾部，不是一次实测验证。课堂文件路径/工具版本以发放包为准，网络 HDC 只在受控课堂网络测试（p.33–36、p.59–81、p.113–114）。
- **计算器案例，12 + 34 = 46**（p.82–98）：`ohos.samples.distributedcalc` 是包名，`Calc_Demo.hap` 是模块包；`MainAbility` 是 `UIAbility` 类型入口，加载 `pages/Index`。`bm` 查包、`aa start` 启应用、`uinput` 模拟输入、`snapshot_display` 截图、`hdc file recv` 取回。界面重绘是**声明式 UI**，长计算放工作线程避免堵住主线程；同一应用可有多个进程。例：“计算器”是显示名，命令行要以实际包名为准。

## 5. 本课与后续课程的连接

镜像链路解决**基础系统怎么来**；Day 2 的 SDK／HAP 是**应用怎么装**；Day 3 的 `oh-lab/oh-app` 把网桥、虚机与部署自动化。遇到“板子有系统但装不了应用”时，先区分系统镜像、应用 SDK、构建链和签名，不能只查 HDC 是否能连。

## 资料来源与使用边界

- 主资料：`20261214/01-课件/OpenHarmony_RoboPi_图解实操_v37.pptx`；操作速查：`20261214/01-课件/Day1_速查单_v36.pdf`（1 页）。
- Day 1 的接口版本信息见课件 p.62 与速查单；后文 `20261220/02-整理笔记/RoboPi硬件配置.md` 记录 Day 7 实测 OpenHarmony 6.1.0.35 / API 23，不能把两者混为一次验机。
- 本文是后续补写的课件摘要，未声称复盘了课堂全部口头讲解或本人课堂每一步实测。返回 [[2026-12-14]] · [[学习进度看板]]。
