# RoboPi 硬件配置（实测）

> 实测日期：2026-12-20（Asia/Shanghai）  
> 实测对象：当前通过 HDC 连接的板子，HDC 串号/eMMC CID：`51010144473658414bb20041ee3eac00`。  
> 说明：以下均为板端只读探测结果；不沿用旧记忆中未经证实的推断。

## 开发板与 SoC

- **开发板**：SysLong RoboPi。设备树 `model` 为 `Syslong RK3588 RoboPi V1 Board`，`compatible` 为 `rockchip,Syslong-RoboPi-VS1.0.0`；`const.product.model` 为 `SysLong RoboPi`。
  - 固件自报的是 **V1 Board**，不是配置旧稿里的 `RoboPi-v2`。
- **SoC**：瑞芯微 **RK3588**（不是 RK3568 级）。
- **CPU**：8 核，4×Cortex-A55（CPU0–3，MIDR part `0xd05`）+ 4×Cortex-A76（CPU4–7，part `0xd0b`），8 个核心均在线。
- **GPU**：Arm Mali-G610，4 核，驱动 `mali`；设备节点 `/dev/mali0`，GPU devfreq 最高 1 GHz。
- **NPU**：瑞芯微 RKNPU，3 核（Core0/1/2），驱动 `RKNPU v0.9.5`；设备树兼容 `rockchip,rk3588-rknpu`。
- **内存**：标称 8 GB，`MemTotal: 8023468 kB`。
- **存储**：eMMC，标称约 128 GB（`mmcblk0` 共 `122142720 KiB`，约 116.5 GiB；型号标识 `DG6XAK`）。`/data` 分区约 104 GB。

## 操作系统

- **OpenHarmony 6.1.0.35 Release**，API 23。
  - `const.ohos.fullname=OpenHarmony-6.1.0.35`
  - `const.ohos.releasetype=Release`
  - `const.ohos.apiversion=23`
  - `const.product.software.version=OpenHarmony 6.1.0.35`
- ABI：`arm64-v8a`；`uname -m` 为 `aarch64`；deviceType 为 `default`。
- 内核：`Linux 6.6.101`，`PREEMPT_RT`，`#1 SMP PREEMPT_RT`，aarch64。
- 当前系统是 OpenHarmony，不是 Android。`/proc/cmdline` 中没有 `androidboot` 项，设备树没有 `firmware/android` 节点；“厂商 BSP 源自 Android 生态”这一历史来源说法无法由板内探测证实，不应当作实测事实。

## 网络

### 有线以太网：双千兆口

| 接口 | 平台设备 | 驱动 | PHY |
|---|---|---|---|
| `eth0` | `fe1c0000.ethernet` | `rk_gmac-dwmac` | RTL8211F Gigabit Ethernet，RGMII |
| `eth1` | `fe1b0000.ethernet` | `rk_gmac-dwmac` | RTL8211F Gigabit Ethernet，RGMII |

- 两个平台设备均为 `status=okay`，兼容 `rockchip,rk3588-gmac` / `snps,dwmac-4.20a`；PHY ID 均为 `0x001cc916`。
- 实测时 `eth1` 为 UP/RUNNING，地址 `192.168.100.78/24`；`eth0` 无载波、未配置 IP（接口状态）。

### 无线：Broadcom SDIO 双频 WiFi

- 接口 `wlan0` 位于 `mmc1:0001:2`，SDIO 设备 ID `02d0:aae8`，驱动 `bcmsdh_sdmmc`。
- 厂商固件为 `bcm43752a2` 系列（`fw_bcm43752a2_ag.bin` 等），NVRAM 同时有 `nvram_ap6275s.txt` / `nvram_ap6275p.txt`；对应 **Broadcom BCM43752A2 / AP6275S 级 SDIO WiFi 模块**。
- 支持 **2.4 GHz + 5 GHz**：`wpa_cli get_capability freq` 报告 Mode[G] 2412–2472 MHz（信道 1–13）、Mode[A] 5180–5825 MHz（信道 36–165）。
- 实测时已关联 5 GHz 频点 `5200 MHz`，`wpa_supplicant` 状态 `wifi_generation=6`（Wi‑Fi 6），WPA2‑PSK/CCMP。
- **MAC 是易变值**：本次 `wlan0` 为 `72:6d:b4:44:74:a9`（本地管理/随机化地址）；`eth0` 为 `aa:ef:8d:c9:26:9c`，`eth1` 为 `a6:ef:8d:c9:26:9c`。旧记录中的 `8c:cd:fe:65:3e:47` 不是本次观测值，不宜作为固定设备标识。
- `lo`、`tunl0`、`ip_vti0` 是虚拟接口，不是额外硬件网卡。

## CAN

- 有效接口：**`can0`**，驱动 **`mcp251xfd`**。
- 控制器为外挂 **Microchip MCP2518FD**：挂载在 `spi4.0`（`spi@fecb0000/mcp2518@0`），设备树 `compatible=microchip,mcp2518fd`、`status=okay`，SPI modalias 为 `spi:mcp2518fd`。
- RK3588 SoC 自带的 3 个 CAN 设备树节点（`can@fea50000`、`can@fea60000`、`can@fea70000`）均为 `disabled`，所以整机只露出这一路外挂 CAN。
- 实测时 `can0` 为 DOWN（`operstate=down`，MTU 16，RX/TX 包均为 0）；是硬件和驱动已就绪但尚未 up/配置的状态。

## 显示与 UI

- 有显示输出且当前已启用：DRM `card0-DSI-1` 为 `connected` + `enabled`，模式 **800×1280**；`/sys/class/graphics/fb0` 的 `virtual_size=800,1280`、`bits_per_pixel=32`。
- `HDMI-A-1` 为 `disconnected` + `disabled`。因此板子并非“没有显示硬件”；如果实际使用中不接屏或不用屏，那是使用方式，不是硬件缺失。触摸控制器本次未探测。
- `com.ohos.launcher`：已安装，进程正在运行。
- `com.ohos.settings`：已安装，包内 `mainAbility=com.ohos.settings.MainAbility`（入口确认存在）；本次未在前台运行，属正常。
- UI 服务 `foundation`、`render_service`、`composer_host`、`WindowManagerService` 等均在。

## 调试环境

- `hdc shell` 默认：`uid=0(root) gid=0(root)`，SELinux context `u:r:su:s0`，工作目录 `/`。
- 默认 `PATH`：
  ```text
  /usr/local/bin:/bin:/usr/bin:/sys_prod/robot/install/opt/uncrustify_vendor/bin:/sys_prod/robot/install/bin:/sys_prod/robot/out/bin:/sys_prod/robot/out/sbin
  ```
  不含 `/vendor/bin`，也不含 `/system/bin`。例如 `wpa_cli` 位于 `/vendor/bin/wpa_cli`，默认 PATH 下直接执行找不到，需要绝对路径或临时补 PATH。
- 板端没有 `ip`、`iw`、`iwconfig`、`iwlist`、`ethtool` 命令；有 `ifconfig`、`wpa_cli`、`param`、`bm`、`aa`、`hidumper`。板端 shell 的 `tr`、`awk` 也不存在（`sed`、`grep`、`find` 存在）。

## 宿主机上的工具

- **OHOS 工具链**：`D:\OH61\ohos-toolchains-6.1.0.31\windows\toolchains`
  - 已确认存在：`hdc.exe`（`hdc -v` → `Ver: 3.2.0c`）、`restool.exe`、`idl.exe`、`ark_disasm.exe`、`syscap_tool.exe`。
- **烧录与 USB 驱动**：
  - `D:\OH61\DriverAssitant_v5.14\DriverInstall.exe`：产品名 `Driver Assitant`，文件版本 `5.1.4.0`；目录名版本为 v5.14。
  - `D:\RoboPi-v2\RKDevTool\RKDevTool.exe`：Rockchip，文件版本 `2.9.6.0`；同目录下有 `bin`、`Language` 等，`D:\RoboPi-v2\images\` 有固件镜像和 `MiniLoaderAll.bin`、`parameter.txt`。
  - 只确认了工具和镜像文件存在，**没有实际执行烧录或驱动安装测试**。

## 旧记录需要纠正的点

| 旧记录 | 实测结论 |
|---|---|
| 开发板 RoboPi-v2 | 固件设备树自报 `Syslong RK3588 RoboPi V1 Board`；宿主机文件夹名叫 `RoboPi-v2` 不等于板卡版本 |
| SoC 瑞芯微 RK3568 级 | 实际为 **RK3588**（8 核 A76+A55、Mali-G610、三核 NPU） |
| WiFi MAC `8c:cd:fe:65:3e:47` | 当前板本次为 `72:6d:b4:44:74:a9`，且是本地管理/随机化地址；旧 MAC 不对应当前连接 |
| 无屏幕 | 当前 DSI-1 已连接、已启用，800×1280；HDMI 未接 |
| 平台/厂商 BSP 源自 Android 生态 | 当前运行 OpenHarmony；该历史来源无法从板内验证，不应写成实测结论 |
| 双 GMAC、Broadcom SDIO WiFi、MCP2518FD CAN、launcher/settings、root/`/`/PATH、工具链五项 | 这些部分基本正确（细节见上） |
