# OH Day2 实验环境检查报告

- **检查时间**：2026-12-16 14:47–14:51（Asia/Shanghai）
- **实验机**：47.116.5.251，主机名 `oh-phase2-202612-g06`
- **系统**：Ubuntu 22.04.5 LTS，Linux 5.15.0-191-generic，x86_64
- **本次账号**：`stu05`（uid 1005，附加组 `docker`、`oh-students`），工作目录 `/home/stu05/eduoh`
- **操作边界**：只做检查，未安装软件、未启动或停止虚拟机。

> **账号说明**：已确认实际课程账号就是 `stu05`，以下结果均针对该账号；讲义中的 `training@` 只是示例账号，不再作为待确认项。`vibe-app` 中指向 `/home/training` 的路径因此是真实存在的配置问题。

## 结论

当前 `stu05` 环境已满足**系统编译、运行现有镜像、虚拟组网、签名和 HDC 工具**的基本条件；`./eduoh doctor` 通过，系统镜像和 API 18 SDK 完整。需要处理的两个问题是：

1. 根分区只剩 **178 GiB**，低于讲义建议的 **500 GB** 可用空间（[讲义要求](<../01-课件/文字提取/OH培训-Day2-1216.txt#L176-L179>)），不适合做全量重编。
2. 当前 `stu05` 账号缺少 Hvigor 应用构建依赖，`vibe-app` 工程中的 `node_modules` 和 `local.properties` 仍指向无法访问的 `/home/training`，`vibe-app/build.py` 预检会直接失败。

## 已就绪

| 检查项 | 检查结果 |
| --- | --- |
| SSH 与课程仓库 | `ssh stu05@47.116.5.251` 登录成功；`~/eduoh` 存在，`eduoh` 可执行，仓库和缓存目录可写；FUSE 挂载的 ext4 支持符号链接（`source` 下已有大量软链接，QEMU 实例状态也有软链接）。 |
| CPU | 192 个逻辑 CPU；AMD EPYC 9T24，96 核/192 线程，x86_64；CPU 暴露 `svm` 虚拟化标志；KVM 嵌套虚拟化参数为 `1`。 |
| 内存 | 总计 377 GiB，当前可用 368 GiB；满足编译建议的 32 GB，也足够启动两台默认各 16 GiB 的虚拟机。 |
| Docker | Client/Server 29.1.3，API 1.52；daemon 运行中，`docker` 组和 socket 权限正常；已有 `eduoh-build:5.1-stu05` 镜像（2.7 GB），容器快速验证成功（`docker run ... /bin/true` 退出码 0）。 |
| KVM 权限 | `/dev/kvm` 存在，权限 `crw-rw----+ root:kvm`；ACL 为 `group:oh-students:rw-`，当前用户属于 `oh-students`；`O_RDWR` 打开成功，`kvm-ok` 判定 “KVM acceleration can be used”。 |
| QEMU | `qemu-system-x86_64` 和 `qemu-img` 均为 6.2.0；QEMU 支持 `tcg`、`kvm` 加速器。 |
| 网络工具与 DHCP | `ip`（iproute2 5.15）、`bridge`、`brctl`、`dnsmasq`、`iptables`、`nft`、`telnet`、`nc`、`setsid`、`flock` 均存在。每个学生有独立网络命名空间（`oh-stu05` 已存在）；`oh-networks.service` 为 active，systemd cgroup 中有 8 个 `dnsmasq` 任务。 |
| 系统镜像 | `/opt/oh-lab/base` 所需文件齐全：`bzImage`（14 MB）、`ramdisk.img`（3.0 MB）、`updater.img`（23 MB）、`system.img`（3.0 GB）、`vendor.img`（500 MB）、`sys_prod.img`（6.5 GB）、`chip_prod.img`（50 MB）、`userdata.img`（1.4 GB）、`system-media.qcow2`、`eduoh-absolute-pointer-v1`；`system-media.qcow2` 通过 `qemu-img info` 检查，实例 overlay 的 backing file 链正常。 |
| 编译产物 | `source/out/x86_64_virt/packages/phone/images` 下已存在完整镜像组和 `eduoh-patches.json`；`.cache/qemu/instance-1`、`instance-2` 的磁盘 overlay 已预置。 |
| OpenHarmony SDK | API 18，版本 **5.1.0.107**（Release）；`ets`、`js`、`native`、`toolchains` 四部分齐全；`native` 约 4.3 GB、17476 个文件；SDK 内 `hdc`、`restool`、`clang`、CMake、Ninja、`hap-sign-tool.jar` 等关键文件均存在。 |
| 系统构建工具链 | `./eduoh doctor` 返回码 0；容器内 `repo`、git、git-lfs、Python 3.10、GCC 11.4、CMake、Ninja、Java 11、ccache 等均通过检查。宿主机的 `repo` 不在 PATH 中，但编译命令是在 Docker 容器内执行的，因此不影响。 |
| Node 16 / npm | 仓库内 `source/prebuilts/build-tools/common/nodejs/node-v16.20.2-linux-x64/bin/node` 可用（v16.20.2），随附 npm 8.19.4；这是构建脚本指定的 Node 版本。 |
| 签名工具 | `hap-sign-tool.jar` 可执行并正常输出用法（退出码 0）；`OpenHarmony.p12` 内有 `openharmony application release` 等所需别名；`OpenHarmonyApplication.pem`、Profile 证书、未签名 Profile 模板、SDK 的 `OpenHarmony.p12` 均存在；已有 `vibe-app/dist/vibe-app-signed.hap` 和 `source/out/eduoh/Calc_Demo.hap` 签名产物。 |
| HDC 可执行文件 | 实验机 `/opt/oh-lab/hdc` 与 SDK `toolchains/hdc` 均可用，版本 **3.2.0c**；`hdc list targets` 能正常执行并返回 `[Empty]`。 |

## 缺失

| 检查项 | 检查结果 |
| --- | --- |
| 可用磁盘空间 | 根分区总计 1008 GiB，已用 789 GiB（82%），**仅剩 178 GiB**；低于课程建议的 500 GB。`source/out` 已占约 96 GB，Docker 数据目录也在同一分区。现有预编译镜像足够直接跑实验，但不适合全量重编或大规模重新生成镜像。 |
| 当前 `stu05` 的 Hvigor 应用构建依赖 | `.cache/qemu-sync-fix/dependencies/node_modules/@ohos/hvigor` 不存在；`python3 vibe-app/build.py` 预检报错：`Missing prepared tool: .../@ohos/hvigor/package.json`。`vibe-app/node_modules` 是指向 `/home/training/eduoh/.cache/...` 的符号链接，`vibe-app/local.properties` 也写着 `sdk.dir=/home/training/...`，在 `stu05` 下均不可访问。系统编译工具链不受影响，但按 `vibe-app/README.md` 重新构建应用会失败。 |

## 待确认

| 检查项 | 检查结果 / 需确认内容 |
| --- | --- |
| HDC 设备连接 | 当前没有运行中的 QEMU 虚拟机（未启动 VM），`hdc list targets` 为空；HDC 二进制本身可用，设备发现和连接需启动虚拟机后再验证。 |
| 虚拟机 DHCP/联网 | 学生网络命名空间和 `oh-networks.service` 已就绪，但未启动虚拟机；DHCP 地址分配、双机互 ping 需要启动设备后最终验证。 |
| 通用 QEMU 桥接路径 | `/usr/lib/qemu/qemu-bridge-helper` 存在，但权限为 `4750 root:kvm`；`stu05` 不在 `kvm` 组，不能执行它。宿主机的 `virbr0` 目前为 DOWN，`sudo virsh` 也未在允许列表中。当前实验启动脚本使用预创建的 `tap1`/`tap2`，不调用该 helper，因此不影响本实验的专用启动路径；只影响按通用 README 使用 `-netdev bridge` 的路线。 |
| `ohpm` 使用配置 | `source/prebuilts/build-tools/common/oh-command-line-tools` 中的 `ohpm` 版本为 5.0.2，但入口脚本没有执行位、`ohpm` 不在 PATH 中，且系统默认 `node` 是 v12（运行会报语法错误）。将仓库内 Node 16 放到 PATH 后通过 `bash .../bin/ohpm --version` 可以正常运行。系统编译不使用它，若应用开发文档要求直接执行 `ohpm`，需要补齐权限和 PATH/Node 配置。 |
