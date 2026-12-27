# Stage 0 · 连接个人工作台，配对 RoboPi

## 0.1 准备笔记本

<a id="clone"></a>

### 1　个人笔记本 · 克隆课程仓库

在 DSH 本地终端或 PowerShell 中进入准备存放课程的目录，运行

```powershell
git clone -b main --single-branch --no-tags https://gitcode.com/popc0rn/ohuav-student.git
```

用 DSH 打开刚克隆的 `ohuav-student` 文件夹。后面的本地命令都在这个目录运行。

<a id="account"></a>

### 2　DSH 文本编辑器 · 填写组号和编号

打开 [config/student.yaml](../config/student.yaml)，填好后按 `Ctrl + S` 保存。两项都填 1–8，同组编号不能重复。例如第 1 组 8 号同学填

```yaml
group: 1
id: 8
```

<a id="setup"></a>

### 3　DSH 对话框 · 检查本机工具

连上教室 Wi-Fi，把下面这句话发给 DSH。

> 请按 manual/prompts/setup.md 检查 Python、HDC 和 OpenSSH，保存本机路径，不要尝试 SSH 登录。

DSH 只检查笔记本，不连接个人工作台。看到「笔记本工具就绪」后，继续下一步。如果 DSH 提示用 `py`，后面的本地命令也把 `python` 换成 `py`。

<a id="ssh-check"></a>

### 4　个人笔记本 · 试连个人工作台

打开普通 PowerShell，进入 `ohuav-student`，运行

```powershell
python remote-helper/stage0.py --ssh-check
```

首次连接时，向老师核对服务器出示的主机指纹，一致后再输入 `yes`。看到「SSH 已连接」以及主机、端口、用户名、私钥文件路径和工作目录后，说明预检通过，保留这些信息，0.3 会用到，不需要把输出发回 DSH。若组地址为空，向老师核对本期地址表。未通过时按[手动配置](#manual-setup)排查。

<a id="tcp"></a>

## 0.2 准备 RoboPi

### 1　RoboPi · 接电源和 USB

使用原厂触屏时，先断电接好 24 针显示排线和 6 针触摸排线。接好独立电源，再用 USB 数据线把自己的 RoboPi 接到笔记本。**先别插网线。**

### 2　个人笔记本 · 检查触屏、记录板号并开启网络连接

在 DSH 本地终端运行

```powershell
python remote-helper/enable_tcp.py
```

**没接屏时**，改用 `python remote-helper/enable_tcp.py --tcp-only`，跳过触屏检查和写入。

脚本按 USB 板号检查 RoboPi V1 的原厂 800×1280 屏和 GT911。仅支持 OpenHarmony 6.1.0.35、内核 6.6.101 和已验证的启动分区。遇到不匹配的固件请联系教师。

- **首次启用**时，请核对板号，确认板卡空闲、供电稳定、排线已接好。输入 `yes` 后，脚本会备份本板的 `boot_linux` 分区、写入差异块、校验并重启。直接回车仅开启 TCP。请保留脚本显示的本机备份路径。
- **已启用**时只检查显示和触摸设备，不重写分区。看到设备注册成功后，请实际点按屏幕四角核对触控。

全程保持供电和 USB 连接。看到「已记录序列号」后，等 HDC 重启再拔 USB。若提示写入结果未确认，请保持供电，不要重启或重复执行，将报错和备份路径交给教师。

### 3　RoboPi · 换接网线

**保持供电**，拔下 USB 数据线，用网线把 RoboPi 接到本组交换机。

<a id="workbench"></a>

## 0.3 进入个人工作台，完成配对

### 1　DSH · 添加插件

添加 `dsh-remote-workbench` 插件，点击打开。

### 2　DSH 远程工作台 · 保存 SSH 连接

新建 SSH 连接，照 0.1 第 4 步的结果填写主机、端口和用户名。默认远程目录为 `~/work`。认证方式选私钥，选择本地的 `config/group.key` 文件。保存并连接，首次连接时核对主机指纹。

### 3　个人工作台 · 确认登录的是自己

打开插件的独立工作台，在**远程终端**运行

```bash
whoami && pwd
```

8 号同学应看到 `student08` 和 `/home/student08/work`。以后手册写「个人工作台」，就打开这个已保存的连接，终端默认在 `~/work`。

<a id="verify"></a>
<a id="first-sync"></a>

### 4　个人笔记本 · 配对并检查工作区

切回 **DSH 本地终端**，在 `ohuav-student` 目录运行

```powershell
python remote-helper/stage0.py --pair
```

工作站按登录账号和板号登记本轮配对。看到「配对成功」和「个人工作区就绪」，两处都是自己的账号，就可以进入 [Stage 1](stage1.md)。若提示「尚未登记本人板」，保持供电和网线连接，稍等后重试这条命令。

<a id="help"></a>
<a id="manual-setup"></a>

<details>
<summary>DSH 无法完成第 0.1 节的检查？</summary>

在个人笔记本的 PowerShell 中进入 `ohuav-student`，把示例路径换成自己的 HDC 路径，逐行运行。

```powershell
python -ESB stage0/check.py --save --hdc "D:\课程工具\hdc.exe"
python remote-helper/stage0.py --ssh-check
```

</details>

<a id="reconnect"></a>

## 恢复连接或换板

教师开新课堂后，旧工作区已归档。请使用本轮课堂版，从 0.1 重新核对 SSH，按 0.2 记录手上的板号，再完成 0.3 配对。遇到主机指纹变化先联系教师核对。同一课堂恢复服务时保留配对。

- **SSH 提示主机身份变化**（`REMOTE HOST IDENTIFICATION HAS CHANGED`）。停止连接，把组号、账号、主机和端口交给教师。请教师从工作站核对 SSH 公钥指纹。只有教师确认更换过主机密钥且指纹一致时，才更新这一条连接的旧记录。回到 0.1 第 3 步核验新指纹，重新连接 DSH，再做 0.3 第 4 步。不要关闭指纹检查。
- **换用另一块 RoboPi**。先让教师确认原任务已结束、原板已交回、新板可用并在工作站解除旧配对。保留原组号和编号，从 0.2 第 1 步重新接 USB 记录新板号，再完成 0.3。看到本人账号、配对成功和个人工作区就绪后，重新部署该阶段的程序。
- **没有换板却提示已认领**。先核对组号、编号和本人拿到的板。仍不一致就停在当前步骤，请教师核对工作站配对表。不要尝试其他人的编号。
