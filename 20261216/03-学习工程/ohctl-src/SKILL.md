---
name: oh-lab
description: 创建、检查或扩容本组 OpenHarmony 实验网络与虚拟机。用于新增虚拟机、创建 TAP、预留 DHCP 地址、启动实例、验证连通性及排查本组网络状态；缺少桥名、网段或实例号时先向用户确认。不得操作其他组或公共演示网桥。
---

# oh-lab

工作目录：`/home/stu05/eduoh`。本组网络与虚拟机的变更只通过 `./ohctl` 执行；不要用 `sudo`、`ip`、`tuntap`、`dnsmasq` 或直接 `qemu` 绕过它。

## 前置检查

- 先确认 `./ohctl` 存在且可执行，并运行 `./ohctl --help` 查看实际参数；子命令也用 `--help` 核对。
- 写操作需要一次性安装受限 helper。如果提示“未安装受限特权 helper”，停止并让用户执行：
  `sudo bash scripts/install-ohctl-helper.sh`
- `./ohctl` 的修改操作不需要把账号密码交给 Agent；helper 只接受本文件描述的网桥/TAP/DHCP 操作。
- 不要设置默认桥名。凡是改操作都必须显式带 `--bridge "$B"`。
- 通过 `./ohctl net list --json` 和 `./ohctl vm list --bridge "$B" --json` 获取状态；需要结构化结果时加 `--json`，变更前可用 `--dry-run` 预览。
- 执行任何写操作前，先向用户列出计划（复用哪些资源、新建哪些资源、将执行哪些命令），确认后再继续。

## 必须确认的参数

从用户或实验卡取得：

- `B`：本组网桥名
- `P`：IPv4 前缀（网桥地址写成 `$P.1/24`）
- `N` / `FIRST`：实例全局 ID
- 扩容时：新 VM 名、TAP 名、固定 IP（以实验卡为准）

缺少任何一项就先向用户询问并停止。不要把 `br-az`、`10.43.7`、`9` 等 PPT 示例值当真实参数。实验卡参数在同一组内复用桥名和网段；不同组之间不能复用。

## 检查与复用

1. `./ohctl net list --json` 查看本账号由 ohctl 管理的网桥（默认不列其他组的桥）。
2. 网桥存在时执行 `./ohctl net inspect --bridge "$B" --json`，再查看 `vm list`、`tap list` 和 `dhcp leases`。
3. 已有且配置一致的网桥、DHCP、TAP、预留、VM 直接复用；不要删除或重建正在运行的对象。
4. 桥名、实例 ID、TAP、MAC 或 IP 冲突，或对象不属于当前账号时，立即停止并报告，不要为了“跑通”而接管或删除别人的资源。

## 初始化本组网络

仅在本组网桥不存在且确需创建时执行：

```bash
./ohctl net create --bridge "$B" --cidr "$P.1/24"
./ohctl dhcp start --bridge "$B"
./ohctl net inspect --bridge "$B" --json
```

## 创建或扩容一台虚拟机

```bash
./ohctl vm create "$VM" --bridge "$B" --id "$N"
./ohctl tap create "$T" --bridge "$B"
./ohctl tap attach "$T" --bridge "$B"
./ohctl dhcp reserve --bridge "$B" --mac "$MAC" --ip "$IP"
./ohctl vm start "$VM" --bridge "$B" --tap "$T"
./ohctl vm wait "$VM" --bridge "$B" --timeout 240
```

- `MAC` 和 `IP` 以实验卡规则、`vm create` 输出和地址预留为准，不要自行编造；现有 MAC 的完整值见 `vm create --json`。
- 只为本轮要新增的实例创建新的 TAP 和地址预留；不要改动已有实例。
- `vm wait` 会等待 DHCP 租约并用宿主机 ping；失败时保留现场并报告，不要擅自重建桥或 VM。之后可用 `./ohctl vm check "$VM" --bridge "$B" --json` 汇总 TAP、租约、进程和 ping 检查结果。
- 结果中列出每台 VM 的名称、全局 ID、TAP、MAC、实测 IP、VNC 端口（`5900 + ID`）和需要人工确认的事项。

## 清理顺序

只有用户明确要求清理时才执行：先 `vm stop`，再 `tap delete`，确认桥上无端口后 `dhcp stop`，最后 `net delete`。不要删除已有磁盘；删除前先核对名称，避免误删其他组资源。
