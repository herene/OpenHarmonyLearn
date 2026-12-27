# Windows：使用 Python 3.12 配置开发板名称

Windows 入口为 `scripts/configure_device_name_windows.ps1`，复用同目录的 `configure_device_name.py`，提供与 macOS 流程相同的自动用户识别、备份、写入、重启等待、服务重载、检查和回滚功能。请保留这两个文件，也可以直接复制整个项目。

## 准备环境

- 安装 Python **3.12**，安装时包含 Python Launcher（`py`）。在 PowerShell 中用 `py -3.12 --version` 确认。
- 安装适用于 Windows 的 OpenHarmony SDK / DevEco Studio，找到 `toolchains\hdc.exe`。下面示例的路径需要替换为实际路径。
- 板端要求与原流程相同：HDC shell 为 root，具备 `sqlite3`、`hidumper`、`service_control`；固件实测为 OpenHarmony-6.1.0.35。电脑无需额外安装 Python 包或 SQLite 命令行工具。
- 在“关于本机”中设置唯一名称，并使用相同的名称配置分布式名称。

## 直接用 Python 3.12 执行

在 PowerShell 中进入项目目录，然后执行：

```powershell
Set-Location 'D:\projects\audio-player-demo'
$Hdc = 'D:\OpenHarmony\Sdk\23\toolchains\hdc.exe'

# 列出已连接开发板。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc targets

# 根据上面的输出填写目标 ID。
$BoardId = '替换为板子的HDC目标ID'

# 备份、写入名称、自动重启、等待启动、重载服务并检查。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId apply --name 'lyh-oh-003' --activate
```

`py -3.12` 明确选择 Python 3.12；`-X utf8` 使文本输出使用 UTF-8。脚本默认自动查询板子的前台活动用户，不需要手动传 `--user-id`。

**`--activate` 会重启选中的板子。** 如果出现锁屏，请解锁。完成后，在另一块板子上重新打开 Device List，确认发现到的名称。

其他常用命令：

```powershell
# 只读检查，包括自动识别的用户、固件、名称和 SoftBus 诊断。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId inspect

# 只备份和写入，不立即重启。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId apply --name 'lyh-oh-003'

# 单独生效：会重启目标板子。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId activate

# 恢复该板子原先的名称字段，路径替换为该板子的实际备份目录。
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId rollback --backup 'D:\projects\audio-player-demo\.device-name-backups\备份目录名'
```

如果没有 `py` 启动器，但已经安装 Python 3.12，可以直接调用其可执行文件：

```powershell
& 'C:\实际安装路径\Python312\python.exe' -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId apply --name 'lyh-oh-003' --activate
```

## 使用 Windows PowerShell 脚本

以下命令可在 Windows PowerShell 5.1 中执行；入口默认选择 `py.exe -3.12`，没有 Launcher 时尝试 `python.exe` 并核对版本为 3.12。可用 `-Python` 指定其他 Python 3.8+ 可执行文件。

```powershell
# 列出开发板。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\configure_device_name_windows.ps1 -Action targets -Hdc $Hdc

# 完整配置并生效，会重启所选板子。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\configure_device_name_windows.ps1 -Action apply -Target $BoardId -Name 'lyh-oh-003' -Hdc $Hdc -Activate

# 只读检查。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\configure_device_name_windows.ps1 -Action inspect -Target $BoardId -Hdc $Hdc

# 单独生效，会重启所选板子。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\configure_device_name_windows.ps1 -Action activate -Target $BoardId -Hdc $Hdc

# 回滚名称字段。
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\configure_device_name_windows.ps1 -Action rollback -Target $BoardId -Hdc $Hdc -Backup 'D:\projects\audio-player-demo\.device-name-backups\备份目录名'
```

`-ExecutionPolicy Bypass` 仅作用于本次启动的 PowerShell 进程，不修改全局执行策略。若使用 PowerShell 7，可将 `powershell.exe` 替换为 `pwsh.exe`。

| PowerShell 参数 | 对应 Python 参数 | 用途 |
| --- | --- | --- |
| `-Action` | `targets / inspect / apply / activate / rollback` | 选择操作 |
| `-Target` | `--target` | 一块板子的 HDC ID |
| `-Name` | `--name` | `apply` 的目标名称 |
| `-Activate` | `--activate` | 写入后自动重启并生效 |
| `-Hdc` | `--hdc` | 指定 hdc.exe 路径 |
| `-UserId` | `--user-id` | 可选，覆盖自动用户识别 |
| `-BackupRoot` | `--backup-root` | 自定义备份存放位置 |
| `-Backup` | `--backup` | 回滚时使用的备份目录 |
| `-WaitTimeout` | `--wait-timeout` | 每个等待阶段的超时秒数，默认 300 |
| `-Db` | `--db` | 覆盖板端数据库路径 |
| `-Python` | 显式调用 Python 可执行文件 | 指定 Python 安装位置 |

## HDC、备份与回滚生效

不指定 `--hdc` / `-Hdc` 时，脚本依次检查 PATH、`OHOS_SDK_HOME`、常见用户 SDK 路径和默认 DevEco Studio 内置 SDK 路径。SDK 安装在其他位置时，请直接指定完整路径。路径中有空格时使用引号。

备份默认保存在项目的 `.device-name-backups\` 下，格式与 macOS 相同。回滚会核对目标 ID、系统用户、数据库路径和校验值，先备份当前状态，再仅恢复相关名称字段。

回滚可能删除自定义名称，恢复后需要手动重启并重载服务：

```powershell
& $Hdc -t $BoardId target boot
```

等待板子完整启动、解锁和网络恢复后再执行：

```powershell
& $Hdc -t $BoardId shell 'service_control stop device_manager'
& $Hdc -t $BoardId shell 'service_control start device_manager'
py -3.12 -X utf8 .\scripts\configure_device_name.py --hdc $Hdc --target $BoardId inspect
```

## 验证范围

共用实现保留了此前的板端验证流程。Windows 适配针对 HDC 路径、UTF-8 和带引号参数增加了测试；当前开发环境为 macOS，Windows + HDC 实机运行和 PowerShell 入口尚未实际执行。PowerShell 入口集成测试在安装 PowerShell 的环境中会自动启用。

名称显示边界、首次绑定发现验证及历史旧名称条目的说明，见[通用操作文档](./设备名称配置.md)。
