# Day1-build-materials

RoboPi（RK3588）OpenHarmony 6.1 编译与烧录实验的配套材料。包含课程补丁、Ubuntu 22.04 环境脚本，以及镜像内预装计算器的检查脚本。

## 获取材料

```bash
cd ~
git clone https://gitcode.com/ipads-oh/Day1-build-materials.git course-resources
```

指定目录名为 `course-resources`，可以直接使用 Day1 课件中的路径。已经克隆为 `Day1-build-materials` 的同学，可以将该目录改名为 `course-resources`，或相应替换课件命令中的路径。

## 文件用途

| 文件 | 用途 |
| --- | --- |
| `scripts/install-host-deps.sh` | 安装 Ubuntu 22.04 x86_64 编译依赖 |
| `scripts/build-env.sh` | 设置编译工具、缓存和临时目录环境 |
| `patches/series.tsv` | 全部五份补丁对应的源码仓库 |
| `patches/series-manual.tsv` | 第一阶段自动应用的 01–04 补丁 |
| `patches/apply.sh` | 按顺序检查并应用补丁 |
| `scripts/verify-preinstalled.py` | 从 system.img 提取预装计算器，与更新后的预装 HAP 比较 |

01–04 分别涉及位置权限预授权、配对窗口、旧投屏服务构建注册和分布式计算器。apply.sh 只应用这四份，保留系统对预装 Calc_Demo.hap 的引用。05 留给第二阶段：将预装目标改为依赖计算器源码构建，整机编译自动获取新 HAP。旧投屏服务 scrcpyoh_server 与课程 oh-scrcpy-tool 仓库中的 ohscrcpy_server 是两个程序，桌面投屏使用后者。补丁是针对课程固定源码基线制作的；不要在已经应用过这些修改的源码中重复执行。

## 按课件执行实验

先准备依赖，在普通用户下设置构建环境：

```bash
sudo bash ~/course-resources/scripts/install-host-deps.sh
source ~/course-resources/scripts/build-env.sh
```

课件中的源码目录统一为 `~/openharmony`。直接使用厂家维护的 RoboPi 清单下载源码：

```bash
mkdir -p ~/openharmony
cd ~/openharmony
repo init -u https://gitcode.com/openharmony-robot/manifest.git \
  -b master -m chipsets/robopi.xml --no-repo-verify
repo sync -c -j8
repo forall -c 'git lfs pull'
```

首次编译、prebuilts 下载与 MIPI 配置按照课件进行。MIPI 修改不包含在自动补丁中：在 `device/board/syslong/robopi/kernel/build_kernel.sh` 中，将调用 `make-ohos.sh` 时的 `robopi-hdmi` 改为 `robopi`，整机产品名称仍是 `robopi`。

完成基线编译后，应用课程补丁：

```bash
cd ~/openharmony
export OH_SOURCE_ROOT="$PWD"
bash ~/course-resources/patches/apply.sh
```

脚本在每个仓库先执行 `git apply --check`，再应用该补丁。如中途报错，先查看哪些补丁已经应用并处理原因，不要直接重复运行整个脚本。

生成计算器 HAP 后，继续按课件更新 `applications/standard/hap/Calc_Demo.hap` 并执行整机增量编译。只有单独生成 HAP，旧的 system.img 不会随之更新。最后检查镜像中的预装应用：

```bash
cd ~/openharmony
python3 ~/course-resources/scripts/verify-preinstalled.py "$PWD"
```

检查结果保存在源码目录下的 `training-results/image-verification/`。检查完成后，由学员打包本次生成的完整 images，通过 SCP 拉取到烧录电脑。

## 其他材料

- 本仓库不保存完整 OpenHarmony 源码、SDK、系统镜像或烧录工具。
- HDC 下载：https://pan.sjtu.edu.cn/web/share/8ca3919f592baa44b67c88b4f827b632
- 课程投屏工具：https://gitcode.com/ipads-oh/oh-scrcpy-tool
- Windows/Linux 烧录工具、驱动、udev 规则及整套镜像写入步骤见 Day1 课件。

## 第二阶段：让整机构建自动生成计算器

完成第一阶段的独立 HAP 构建、手动替换、整机增量编译和镜像检查之后，执行：

```bash
cd ~/openharmony
git -C applications/standard/hap apply --check \
  ~/course-resources/patches/05-calculator-build-target.patch
git -C applications/standard/hap apply \
  ~/course-resources/patches/05-calculator-build-target.patch
bash build.sh --product-name robopi --ccache
```

05 修改 `calc_demo_hap` 的 `source` 并添加 `deps`。此后输入来自 out 下的源码构建 HAP，而不是源码目录内手动维护的预装包。单独生成 HAP 仍不等于生成新镜像，仍需执行整机增量编译。

第一阶段检查默认比较源码预装包；第二阶段应比较源码构建输出：

```bash
APP=applications/standard/app_samples/code/SuperFeature
APP=$APP/DistributedAppDev/ArkTSDistributedCalc
python3 ~/course-resources/scripts/verify-preinstalled.py "$PWD" \
  "out/robopi/obj/$APP/Calc_Demo_remote_launch.hap"
```

旧提交 `7af6968` 的 apply.sh 会应用全部五份补丁，已经是自动集成方式。不要在那个工作区重复运行新 apply.sh。新课堂工作区使用当前材料，从固定源码基线开始；教师已有构建工作区和镜像不在本次修改范围内。
