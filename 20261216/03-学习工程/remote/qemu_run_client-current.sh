#!/bin/bash

#Copyright 2024 Institute of Software, Chinese Academy of Sciences.
#Licensed under the Apache License, Version 2.0 (the "License");
#you may not use this file except in compliance with the License.
#You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
#Unless required by applicable law or agreed to in writing, software
#distributed under the License is distributed on an "AS IS" BASIS,
#WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#See the License for the specific language governing permissions and
#limitations under the License.

set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# 课堂双机。进入本账号的网络后立即切回学员身份，再执行本文件。
if [[ "$*" == "--count 2 --vnc" && -z "${EDUOH_QEMU_BATCH:-}" ]]; then
    student=$(id -un)
    # 自动检查并补齐本账号网络。network-setup.sh 是下行系统命令的同版源码。
    sudo -n /usr/local/sbin/eduoh-network-setup
    exec sudo -n /usr/sbin/ip netns exec "oh-$student" /usr/bin/setpriv --reuid "$student" --regid "$student" --init-groups --no-new-privs /bin/bash "$script_dir/qemu_run_client.sh" --inside-classroom
fi
if [[ "$*" == "--inside-classroom" ]]; then
    export USER=$(id -un)
    export HOME=/home/$USER
    cd "$script_dir"
    # 只读镜像和每人两套可写差分盘

umask 077
mkdir -p .cache/qemu
exec 8>.cache/lock
flock -n 8 || exit 1
export QEMU_STATE_DIR=$PWD/.cache/qemu OHOS_IMG="$PWD/images"
for i in 1 2; do
 d="$QEMU_STATE_DIR/instance-$i"
 mkdir -p "$d"
 for disk in updater system vendor sys_prod chip_prod userdata; do
  if [[ ! -e $d/$disk.qcow2 ]]; then
   fmt=raw; base="$OHOS_IMG/$disk.img"
   if [[ $disk == system && -r "$OHOS_IMG/system-media.qcow2" ]]; then
    fmt=qcow2; base="$OHOS_IMG/system-media.qcow2"
   fi
   qemu-img create -q -f qcow2 -F "$fmt" -b "$base" "$d/$disk.qcow2"
  fi
 done
 for f in bzImage ramdisk.img eduoh-absolute-pointer-v1; do ln -sfn "$OHOS_IMG/$f" "$d/$f"; done
done

    # Windows SSH 通过个人 socket 连接 VNC、串口和 HDC
    python3 - <<'PYRELAY' &
import asyncio,os
async def relay(r,w,host,port):
    async def copy(a,b):
        try:
            while data:=await a.read(65536):
                b.write(data)
                await b.drain()
        finally:b.close()
    try:
        a,b=await asyncio.open_connection(host,port)
        await asyncio.gather(copy(r,b),copy(a,w))
    except OSError:pass
    finally:w.close()
async def main():
    servers=[]
    for j in [1,2]:
        for port,host,target in [(5900+j,'127.0.0.1',5900+j),(7000+j,'127.0.0.1',7000+j),(55555+j,f'192.168.122.1{j}',55555)]:
            path=f'.cache/{port}.sock'
            if os.path.lexists(path):os.unlink(path)
            servers.append(await asyncio.start_unix_server(lambda r,w,h=host,t=target:relay(r,w,h,t),path))
    await asyncio.gather(*(s.serve_forever() for s in servers))
asyncio.run(main())

PYRELAY
    relay=$!
    trap 'kill "$relay" 2>/dev/null || true' EXIT
    EDUOH_QEMU_BATCH=1 "$script_dir/qemu_run_client.sh" --count 2 --vnc
    exit $?
fi

instance=1
count=1
bridge=virbr0
display_mode=sdl
pointer_mode=auto
image_dir="${OHOS_IMG:-${script_dir}/source/out/x86_64_virt/packages/phone/images}"
state_dir="${QEMU_STATE_DIR:-${script_dir}/.cache/qemu}"
dry_run=false

usage() {
    cat <<'EOF'
Usage: ./qemu_run_client.sh [options]
  --count N       启动数量，1 或 2（默认 1）
  --instance N    起始实例编号，1..254（默认 1）；同时运行时必须不同
  --bridge NAME   两台共用的宿主机网桥（默认 virbr0），需提供 DHCP
  --sdl           本机桌面窗口（默认）
  --vnc           VNC 监听 127.0.0.1:5900+N，禁用音频
  --pointer MODE  auto（默认）、absolute 或 relative；新构建镜像自动使用绝对坐标
  --image-dir DIR 首次启动所用的编译镜像目录
  --state-dir DIR 实例磁盘目录的父目录（默认 .cache/qemu）
  --dry-run       打印 QEMU 命令，不创建磁盘、不启动虚拟机
  -h, --help      显示帮助

启动一台或两台：
  ./qemu_run_client.sh --count 1 --vnc
  ./qemu_run_client.sh --count 2 --vnc

每台的 MAC、序列号、VNC 端口和可写磁盘独立，均通过同一网桥使用 DHCP。
启动两台时，串口在 127.0.0.1:7000+N，并写入 instance-N.console.log。
可用 telnet 连接各自串口；Ctrl+C 停止本次启动的两台，任一退出也会停止另一台。
首次启动会生成独立 qcow2 副本，之后复用并保留各自的数据。
重新编译后使用新的 --state-dir 启动新镜像；已有实例不会自动更新。
环境变量：OHOS_IMG、QEMU_STATE_DIR、QEMU_CPUS（默认 8）、QEMU_MEMORY（默认 16384M）。
EOF
}

fail() { echo "[eduoh-qemu] $*" >&2; exit 1; }

while (( $# )); do
    case "$1" in
        --count|--instance|--bridge|--image-dir|--state-dir|--pointer)
            [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || fail "$1 缺少参数"
            case "$1" in
                --count) count="$2" ;;
                --instance) instance="$2" ;;
                --bridge) bridge="$2" ;;
                --image-dir) image_dir="$2" ;;
                --state-dir) state_dir="$2" ;;
                --pointer) pointer_mode="$2" ;;
            esac
            shift 2
            ;;
        --sdl) display_mode=sdl; shift ;;
        --vnc) display_mode=vnc; shift ;;
        --dry-run) dry_run=true; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; fail "未知参数：$1" ;;
    esac
done

[[ "$instance" =~ ^[1-9][0-9]{0,2}$ ]] && (( instance <= 254 )) ||
    fail "--instance 必须是 1..254 的整数"
[[ "$count" == 1 || "$count" == 2 ]] || fail "--count 只能是 1 或 2"
[[ "$pointer_mode" == auto || "$pointer_mode" == absolute || "$pointer_mode" == relative ]] ||
    fail "--pointer 必须是 auto、absolute 或 relative"
(( instance + count - 1 <= 254 )) || fail "最后一个实例编号不能超过 254"
[[ "$bridge" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,14}$ ]] || fail "无效的网桥名称：$bridge"
state_dir="$(realpath -m -- "$state_dir")"

if (( count == 2 )); then
    child_args=(--bridge "$bridge" --"$display_mode" --image-dir "$image_dir" --state-dir "$state_dir" --pointer "$pointer_mode")
    if "$dry_run"; then
        for (( id=instance; id<instance+count; id++ )); do
            EDUOH_QEMU_BATCH=1 "$script_dir/qemu_run_client.sh" --instance "$id" "${child_args[@]}" --dry-run
        done
        exit 0
    fi

    command -v setsid >/dev/null || fail "启动两台需要 setsid（util-linux）"
    children=()
    stop_instances() {
        # Each child has its own process group, including any qemu-img worker.
        # Only stop the groups started by this invocation.
        for child in "${children[@]}"; do
            # The child may not have reached setsid yet during early failure.
            kill -TERM -- "-${child}" 2>/dev/null || kill -TERM "$child" 2>/dev/null || true
        done
        wait "${children[@]}" 2>/dev/null || true
    }
    trap stop_instances EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    for (( id=instance; id<instance+count; id++ )); do
        EDUOH_QEMU_BATCH=1 setsid "$script_dir/qemu_run_client.sh" --instance "$id" "${child_args[@]}" </dev/null &
        children+=("$!")
    done
    echo "[eduoh-qemu] 正在启动 ${count} 台；Ctrl+C 一起停止。串口日志：${state_dir}/instance-*.console.log" >&2
    if wait -n "${children[@]}"; then
        echo "[eduoh-qemu] 一台实例已退出，正在停止本次启动的另一台。" >&2
    else
        result=$?
        echo "[eduoh-qemu] 实例退出（状态 ${result}），正在停止本次启动的另一台。" >&2
        exit "$result"
    fi
    exit 0
fi

instance_dir="${state_dir}/instance-${instance}"
printf -v mac '52:54:00:ed:%02x:%02x' "${USER#stu0}" "$instance"
printf -v serial '8823456%d%03d' "${USER#stu0}" "$instance"

if [[ "$display_mode" == vnc ]]; then
    display_args=(-display none -vnc "127.0.0.1:${instance}")
    audio_args=(-audiodev none,id=audio0)
else
    display_args=(-display sdl,gl=off)
    audio_args=(-audiodev sdl,id=audio0,in.mixing-engine=on,out.mixing-engine=on)
fi

# Keep the original virtio disk order: vda..vdf.
disk_names=(updater system vendor sys_prod chip_prod userdata)
staging_dir=
cleanup() {
    if [[ -n "$staging_dir" ]]; then
        rm -rf -- "$staging_dir"
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if ! "$dry_run"; then
    for command in qemu-system-x86_64 qemu-img flock; do
        command -v "$command" >/dev/null || fail "找不到命令：$command"
    done
    [[ -d "/sys/class/net/${bridge}/bridge" ]] ||
        fail "网桥 ${bridge} 不存在。若使用 libvirt 默认网络，请先运行 sudo virsh -c qemu:///system net-start default；也可用 --bridge 指定已有网桥。"

    # SSH shells may not inherit the host desktop's Wayland environment.
    # Preserve explicit displays, including SSH X11 forwarding.
    if [[ "$display_mode" == sdl && -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
        desktop_runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
        if [[ -S "${desktop_runtime_dir}/wayland-0" ]]; then
            export XDG_RUNTIME_DIR="$desktop_runtime_dir"
            export WAYLAND_DISPLAY=wayland-0
        else
            fail "未找到桌面显示。请从桌面终端运行，或使用 --vnc。"
        fi
    fi

    mkdir -p -- "$state_dir"
    # Keep this lock open across exec so an instance cannot be started twice.
    exec 9>"${state_dir}/.instance-${instance}.lock"
    flock -n 9 || fail "实例 ${instance} 已在运行或正在准备磁盘。请使用不同的 --instance。"

    if [[ ! -e "$instance_dir" ]]; then
        [[ -d "$image_dir" ]] || fail "镜像目录不存在：$image_dir；请使用 --image-dir 指定编译产物。"
        image_dir="$(cd -- "$image_dir" && pwd)"
        for file in bzImage ramdisk.img; do
            [[ -r "${image_dir}/${file}" && -s "${image_dir}/${file}" ]] || fail "缺少镜像：${image_dir}/${file}"
        done
        source_disks=()
        source_formats=()
        for disk in "${disk_names[@]}"; do
            # Preserve compatibility with the old script's custom userdata disk.
            if [[ "$disk" == userdata && -f "${image_dir}/my.img" ]]; then
                source_disks+=("${image_dir}/my.img")
                source_formats+=(raw)
            elif [[ -f "${image_dir}/${disk}.qcow2" ]]; then
                source_disks+=("${image_dir}/${disk}.qcow2")
                source_formats+=(qcow2)
            elif [[ -f "${image_dir}/${disk}.img" ]]; then
                source_disks+=("${image_dir}/${disk}.img")
                source_formats+=(raw)
            else
                fail "缺少磁盘：${image_dir}/${disk}.img 或 ${disk}.qcow2"
            fi
        done

        # Publish a complete instance atomically. Flatten qcow2 inputs as well,
        # so no running VM depends on files replaced by a subsequent build.
        staging_dir="$(mktemp -d "${state_dir}/.instance-${instance}.XXXXXX")"
        cp --reflink=auto --sparse=always -- "${image_dir}/bzImage" "${image_dir}/ramdisk.img" "$staging_dir/"
        if [[ -f "${image_dir}/eduoh-absolute-pointer-v1" ]]; then
            cp -- "${image_dir}/eduoh-absolute-pointer-v1" "$staging_dir/"
        fi
        for i in "${!disk_names[@]}"; do
            echo "[eduoh-qemu] 实例 ${instance}：准备 ${disk_names[i]}.qcow2（仅首次）" >&2
            qemu-img convert -f "${source_formats[i]}" -O qcow2 \
                "${source_disks[i]}" "${staging_dir}/${disk_names[i]}.qcow2"
        done
        printf '%s\n' "$image_dir" >"${staging_dir}/source-image-dir.txt"
        mv -- "$staging_dir" "$instance_dir"
        staging_dir=
    fi

    for file in bzImage ramdisk.img "${disk_names[@]/%/.qcow2}"; do
        [[ -r "${instance_dir}/${file}" && -s "${instance_dir}/${file}" ]] ||
            fail "实例文件缺失或为空：${instance_dir}/${file}。保留旧数据，使用新的 --state-dir 重新初始化。"
    done
fi

if [[ "$pointer_mode" == auto ]]; then
    pointer_marker="${instance_dir}/eduoh-absolute-pointer-v1"
    if [[ ! -d "$instance_dir" ]]; then
        pointer_marker="${image_dir}/eduoh-absolute-pointer-v1"
    fi
    pointer_mode=relative
    [[ ! -f "$pointer_marker" ]] || pointer_mode=absolute
fi
pointer_args=()
if [[ "$pointer_mode" == absolute ]]; then
    # The product kernel enables VIRTIO_INPUT but disables HID_GENERIC. Use a
    # virtio tablet, which does not need USB HID or a guest agent.
    pointer_args=(-device virtio-tablet-pci,id=pointer0)
fi

drive_args=()
for i in "${!disk_names[@]}"; do
    disk_path="${instance_dir}/${disk_names[i]}.qcow2"
    # QEMU's comma-separated option syntax escapes literal commas by doubling.
    disk_path="${disk_path//,/,,}"
    drive_args+=(-drive "file=${disk_path},if=virtio,media=disk,format=qcow2,index=${i}")
done

console_args=()
if [[ "${EDUOH_QEMU_BATCH:-0}" == 1 ]]; then
    console_log="${state_dir}/instance-${instance}.console.log"
    console_args=(
        -chardev "socket,id=console,host=127.0.0.1,port=$((7000 + instance)),server=on,wait=off,telnet=on,logfile=${console_log//,/,,},logappend=on"
        -serial chardev:console -monitor none
    )
fi

kernel_args="ip=dhcp loglevel=7 console=ttyS0,115200 init=init root=/dev/ram0 rw"
kernel_args+=" ohos.boot.hardware=virt default_boot_device=10007000.virtio_mmio ohos.boot.sn=${serial}"
kernel_args+=" ohos.required_mount.system=/dev/block/vdb@/usr@ext4@ro,barrier=1@wait,required"
kernel_args+=" ohos.required_mount.vendor=/dev/block/vdc@/vendor@ext4@ro,barrier=1@wait,required"

qemu_args=(
    -name "eduoh-${instance}"
    -machine pc -smp "${QEMU_CPUS:-8}" -m "${QEMU_MEMORY:-16384M}"
    -cpu host -boot c -enable-kvm -nographic -vga none "${console_args[@]}"
    -device es1370,audiodev=audio0 "${audio_args[@]}"
    -device virtio-gpu-pci,xres=360,yres=720 "${display_args[@]}"
    -rtc base=utc,clock=host
    -initrd "${instance_dir}/ramdisk.img" -kernel "${instance_dir}/bzImage"
    -device usb-ehci,id=ehci
    -netdev "tap,id=net0,ifname=tap${instance},script=no,downscript=no"
    -device "virtio-net-pci,netdev=net0,mac=${mac}"
    "${drive_args[@]}" "${pointer_args[@]}" -append "$kernel_args"
)

echo "[eduoh-qemu] 实例 ${instance}：bridge=${bridge} MAC=${mac} SN=${serial} IP=DHCP" >&2
echo "[eduoh-qemu] 磁盘：${instance_dir}" >&2
echo "[eduoh-qemu] 鼠标：${pointer_mode}（absolute 需要已包含鼠标补丁的系统）" >&2
if [[ "${EDUOH_QEMU_BATCH:-0}" == 1 ]]; then
    echo "[eduoh-qemu] 实例 ${instance} 串口：telnet 127.0.0.1 $((7000 + instance))；日志：${console_log}" >&2
fi
if [[ "$display_mode" == vnc ]]; then
    echo "[eduoh-qemu] VNC：127.0.0.1:$((5900 + instance))（:${instance}）；远程访问需 SSH 转发。" >&2
fi

if "$dry_run"; then
    printf '%q ' qemu-system-x86_64 "${qemu_args[@]}"
    printf '\n'
else
    exec qemu-system-x86_64 "${qemu_args[@]}"
fi
