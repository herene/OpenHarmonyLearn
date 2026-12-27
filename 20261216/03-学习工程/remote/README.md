# OpenHarmony EduDist Docker 运行指南

使用 Docker 编译 OpenHarmony 5.1 教学版，并通过 QEMU/KVM 启动一台或两台设备。
下列运行示例使用 `x86_64_virt`，命令均在本项目根目录执行。

## 环境准备

- Linux x86_64 主机，已安装并启动 Docker Engine，当前普通用户具有 Docker 权限。
- 编译建议准备至少 32 GB 内存和 500 GB 可用磁盘；用 `BUILD_JOBS` 调整编译并发。
- 运行虚拟机需要 `qemu-system-x86_64`、`qemu-img`、KVM 权限和 `qemu-bridge-helper`。
- 双机联网需要提供 DHCP 的网桥。下面使用 libvirt 的默认网络 `virbr0`。
- 使用 VNC 客户端访问桌面；连接双机串口时需要 `telnet`。

源码和编译产物应放在支持 Linux 权限、符号链接的文件系统中。
使用普通用户运行 `eduoh`，不要加 `sudo`。

## 首次编译

```bash
./eduoh image
./eduoh doctor
BUILD_JOBS=16 ./eduoh all
```

`all` 会下载源码、LFS 文件和工具链，应用本地补丁，构建计算器预装包，再编译系统。
首次下载和编译可能耗时数小时。默认源码目录是 `source/`，系统镜像输出到：

```text
source/out/x86_64_virt/packages/phone/images/
```

已有源码和工具链时，后续直接增量编译：

```bash
BUILD_JOBS=16 ./eduoh build
```

`build` 和 `all` 都会自动应用 [补丁清单](patches/series.json)，并将计算器及系统修复打入镜像。
缺少 SDK 时会自动准备。补丁冲突、漏登记或重复登记会停止构建，处理后重新运行即可。
修改 Dockerfile 或切换宿主用户后，重新执行 `./eduoh image`。

### 分阶段运行

| 命令 | 用途 |
| --- | --- |
| `./eduoh sync` | 初始化 manifest，同步源码并下载 LFS |
| `./eduoh prebuilts` | 下载预编译工具链 |
| `./eduoh patch --check` | 检查本地补丁是否可应用 |
| `./eduoh patch` | 应用本地补丁 |
| `./eduoh calculator` | 构建计算器预装包 |
| `./eduoh build` | 构建计算器和完整系统 |
| `./eduoh shell` | 进入编译容器的 Bash |
| `./eduoh shell -lc 'ccache -s'` | 查看编译缓存统计 |
| `./eduoh help` | 查看完整帮助 |

下载中断后可重新执行对应的 `sync` 或 `prebuilts`。
日常增量编译使用 `build`；`all` 每次都会重新同步源码并执行工具链下载。

需要保存编译输出时：

```bash
set -o pipefail
./eduoh build 2>&1 | tee build.log
```

### 指定源码目录

已有完整源码及工具链时：

```bash
SOURCE_DIR=/data/openharmony ./eduoh build
```

从头下载到指定目录时：

```bash
SOURCE_DIR=/data/openharmony BUILD_JOBS=16 ./eduoh all
```

产物写入该目录的 `out/`。启动 QEMU 时相应指定：

```bash
./qemu_run_client.sh --count 2 --vnc \
  --image-dir /data/openharmony/out/x86_64_virt/packages/phone/images
```

### 网络与代理

脚本默认使用 host 网络，并传入宿主机的 `http_proxy`、`https_proxy`、
`all_proxy`、`no_proxy`，同时支持大写变量。

```bash
https_proxy=http://127.0.0.1:7890 http_proxy=http://127.0.0.1:7890 ./eduoh all
```

可通过 `APT_MIRROR` 设置构建容器使用的 Ubuntu 软件源。
Docker 拉取基础镜像使用 daemon 自身的网络配置，代理需在 Docker 侧配置。
源码下载需要能够访问 manifest 及其子仓库所在的 GitCode、Gitee；
repo 工具本身的下载地址可用 `REPO_URL` 指定。

## 启动 OpenHarmony

### 准备网桥

在宿主机检查默认网络：

```bash
sudo virsh -c qemu:///system net-info default
sudo virsh -c qemu:///system net-dumpxml default
```

若网络未启动，执行：

```bash
sudo virsh -c qemu:///system net-start default
```

网络配置应包含 `virbr0` 网桥及 DHCP 地址池。
`/etc/qemu/bridge.conf` 应允许 `allow virbr0`，当前用户需能使用
`qemu-bridge-helper` 创建 TAP 接口。两台设备共用该网桥后，从同一 DHCP 服务获取地址。
libvirt 默认网段通常为 `192.168.122.0/24`，以宿主机实际配置为准。

使用其他网桥时，两台启动均指定相同的 `--bridge 网桥名`。

### 选择启动数量

启动一台：

```bash
./qemu_run_client.sh --count 1 --vnc
```

启动两台：

```bash
./qemu_run_client.sh --count 2 --vnc
```

`--count` 支持 `1` 或 `2`，默认 `1`。本机桌面窗口模式使用 `--sdl`。
每台默认 8 vCPU、16 GiB 内存，可按主机资源调整：

```bash
QEMU_CPUS=4 QEMU_MEMORY=4096M ./qemu_run_client.sh --count 2 --vnc
```

首次启动会生成每台独立的磁盘副本，需要额外时间和磁盘空间。
后续使用同一实例目录启动会保留应用数据和设备配对信息。

### 连接桌面和串口

默认从实例 1 开始启动：

| 实例 | VNC 端口 | 双机模式串口端口 | 磁盘目录 |
| --- | --- | --- | --- |
| 1 | `5901` | `7001` | `.cache/qemu/instance-1/` |
| 2 | `5902` | `7002` | `.cache/qemu/instance-2/` |

VNC 和双机模式的串口监听 `0.0.0.0`。本机 VNC 客户端连接
`127.0.0.1:5901` 或 `127.0.0.1:5902`；远程可通过 SSH 转发：

```bash
ssh -N -L 5901:127.0.0.1:5901 -L 5902:127.0.0.1:5902 user@host
```

双机模式下，在宿主机另开终端连接各自串口：

```bash
telnet 127.0.0.1 7001
telnet 127.0.0.1 7002
```

Telnet 中按 `Ctrl+]`，再输入 `quit` 可断开连接，虚拟机继续运行。
串口输出同时保存到 `.cache/qemu/instance-1.console.log` 和
`.cache/qemu/instance-2.console.log`。单机模式直接使用启动终端作为串口控制台。

双机启动终端按 `Ctrl+C` 会停止本次启动的两台；任一实例退出也会停止另一台。
如需独立管理，在两个终端分别运行 `--instance 1` 和 `--instance 2`。

### 使用分布式计算器

1. 启动两台设备，保持屏幕亮着。
2. 在第一台打开计算器，按提示授予分布式数据同步权限。
3. 打开设备列表，选择对端；首次连接按提示完成 PIN 码配对。
4. 等待第二台计算器自动打开，然后分别在两端输入数字，检查双向同步。

可在宿主机查看 DHCP 地址：

```bash
sudo virsh -c qemu:///system net-dhcp-leases default
```

也可在各自串口执行 `ifconfig eth0`，再用 `ping -c 3 对端IP` 检查双向连通。
未获得地址时检查 DHCP 和以太网配置；无法互 ping 时检查网桥转发及防火墙。

### 使用新编译的镜像

已有实例使用自己的磁盘副本。更新系统时，先完成编译、停止旧实例，
再指定一个尚未使用的实例目录：

```bash
BUILD_JOBS=16 ./eduoh build
./qemu_run_client.sh --count 2 --vnc --state-dir .cache/qemu-new-build
```

后续继续使用相同的 `--state-dir` 即可保留新实例的数据。
`--image-dir` 只在首次创建实例时读取；已有实例不会随 `out/` 更新。

### 常用启动参数

| 参数 | 用途 |
| --- | --- |
| `--count 1\|2` | 启动数量 |
| `--instance N` | 起始实例编号，范围 1..254；同时运行的编号应不同 |
| `--bridge NAME` | 共用网桥，默认 `virbr0` |
| `--vnc` / `--sdl` | VNC 或本机桌面显示 |
| `--image-dir DIR` | 首次创建实例使用的系统镜像目录 |
| `--state-dir DIR` | 实例磁盘及串口日志的父目录 |
| `--pointer auto\|absolute\|relative` | 鼠标模式，默认 `auto` |
| `--dry-run` | 预览启动命令 |
| `--help` | 查看完整帮助 |

完整构建的新镜像在 `auto` 模式下自动使用绝对坐标鼠标。
旧实例仅在已包含鼠标补丁时使用 `--pointer absolute`；需要相对模式时指定 `--pointer relative`。

## 配置与数据目录

环境变量在宿主机命令前设置，例如 `SYNC_JOBS=8 ./eduoh sync`。

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `SOURCE_DIR` | 项目下的 `source/` | 源码与编译输出目录 |
| `STATE_DIR` | 项目下的 `.cache/` | Docker 编译缓存目录 |
| `EDUOH_IMAGE` | `eduoh-build:5.1` | Docker 镜像名 |
| `PRODUCT_NAME` | `x86_64_virt` | 编译产品 |
| `SYNC_JOBS` | `32` | 源码同步并发 |
| `BUILD_JOBS` | 上游默认值 | 产品及首次 SDK 构建并发 |
| `CCACHE_MAXSIZE` | `50G` | C/C++ 编译缓存上限 |
| `MANIFEST_URL` | `https://gitcode.com/openharmony-robot/manifest` | manifest 仓库 |
| `MANIFEST_BRANCH` | `OpenHarmony-5.1.0-Release` | manifest 分支 |
| `MANIFEST_FILE` | `chipsets/edu.xml` | 产品清单 |
| `REPO_URL` | repo 工具默认地址 | repo 工具本身的 Git 地址 |
| `APT_MIRROR` | Ubuntu 官方软件源 | 构建 Docker 镜像时使用的 apt 源 |
| `DOCKER_NETWORK` | `host` | Docker 构建与运行网络 |
| `OHOS_IMG` | 默认系统镜像目录 | QEMU 的镜像输入目录 |
| `QEMU_STATE_DIR` | 项目下的 `.cache/qemu/` | QEMU 实例目录 |
| `QEMU_CPUS` / `QEMU_MEMORY` | `8` / `16384M` | 每台 QEMU 的 CPU 与内存 |

Docker 编译缓存 `STATE_DIR` 和虚拟机目录 `QEMU_STATE_DIR` 分别设置。

| 默认路径 | 内容 |
| --- | --- |
| `source/` | 下载的源码、工具链和编译输出 |
| `.cache/home/` | 容器用户配置与包管理器缓存 |
| `.cache/ccache/` | C/C++ 编译缓存 |
| `.cache/prebuilts/` | 工具链下载压缩包 |
| `.cache/qemu-sync-fix/` | 计算器构建产物与日志 |
| `.cache/qemu/instance-N/` | 各台 QEMU 的独立磁盘 |
| `source/out/eduoh/` | 计算器预装包与构建记录 |

容器退出后这些目录仍保留。重新启动已有虚拟机时使用原来的实例目录。

开发排错过程和历史命令归档在 [logs/troubleshooting.log](logs/troubleshooting.log)。
