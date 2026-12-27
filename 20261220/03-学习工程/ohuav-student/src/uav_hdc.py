"""PC 共用 HDC shell：显式目标与远端退出码核验。"""
import json
import re
import shlex
import subprocess
import uuid

# 板端地址探测：不猜网口名（eth0/eth1 随机型与镜像变化），只按
# “已分配 IPv4 + carrier 就绪 + 与 PC 有线地址同网段”判定。
_BOARD_ADDRESS = r'''
import fcntl, ipaddress, json, socket, struct, sys
from pathlib import Path
peer = ipaddress.IPv4Address(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else None
found = []
for entry in sorted(Path('/sys/class/net').iterdir()):
    name = entry.name
    if name == 'lo' or (entry / 'wireless').exists():
        continue
    try:
        if (entry / 'carrier').read_text().strip() != '1':
            continue
    except OSError:
        continue
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as channel:
        def field(number):
            raw = fcntl.ioctl(channel.fileno(), number, struct.pack('256s', name.encode()[:15]))
            return socket.inet_ntoa(raw[20:24])
        try:
            address, netmask = field(0x8915), field(0x891b)
        except OSError:
            continue
    if address == '0.0.0.0':
        continue
    found.append(dict(interface=name, address=address, netmask=netmask,
                      network=str(ipaddress.ip_network(address + '/' + netmask, strict=False))))
if not found:
    raise SystemExit('板端没有已分配 IPv4 的有线网卡；先确认网线和对端地址')
if peer is not None:
    for item in found:
        if ipaddress.ip_address(peer) in ipaddress.ip_network(item['network']):
            print(json.dumps(item))
            raise SystemExit(0)
    raise SystemExit('板端没有与 ' + str(peer) + ' 同网段的地址：' + json.dumps(found))
if len(found) > 1:
    raise SystemExit('板端有多个有线地址，无法确定：' + json.dumps(found))
print(json.dumps(found[0]))
'''


def board_address(target, pc_address=None):
    """读取板端本次使用的有线地址；pc_address 用于按网段筛选。"""
    command = 'python3 -B -c ' + shlex.quote(_BOARD_ADDRESS)
    if pc_address:
        command += ' ' + shlex.quote(str(pc_address))
    output = shell(target, command)
    return json.loads(output.strip().splitlines()[-1])['address']


def owned_target(identity, runtime_path=None):
    """Resolve a workstation pairing and check the live serial before use."""
    import os
    from pathlib import Path
    runtime = Path(runtime_path or os.environ.get('UAV_RUNTIME_FILE') or '/run/uav/runtime.json')
    try:
        students = json.loads(runtime.read_text())['students']
        assigned = students[identity].get('board_target')
        pair = json.loads((runtime.parent/'board-pairs.json').read_text())[identity]
        serial = pair['serial']
        address = runtime.parent/'boards'/serial
        target = address.read_text().strip() if address.is_file() else pair['target']
    except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        raise ValueError(f'未找到 {identity} 的认领记录，请先完成 Stage 0 配对') from None
    if (assigned and assigned not in (serial, target)) or any(
            row.get('board_target') in (serial, target) for name, row in students.items() if name != identity):
        raise ValueError('教师分配已变更，请重新核对 Stage 0 配对')
    if not isinstance(target, str) or not target or target.startswith('-'):
        raise ValueError('板卡地址无效，请重新配对')
    if shell(target, 'param get ohos.boot.sn') != serial:
        raise ValueError('板卡序列号不符，请重新执行 Stage 0 验收')
    return target


def paired_target(identity, explicit=None):
    """个人操作只接受工作站登记的 Stage 0 配对设备。"""
    from src.uav_identity import STUDENT_ID_PATTERN
    if not isinstance(identity, str) or identity == 'root' or not STUDENT_ID_PATTERN.fullmatch(identity):
        raise ValueError('需要有效的个人 USER_ID')
    target = owned_target(identity)
    if explicit is not None and explicit != target:
        raise ValueError('指定设备与 Stage 0 配对不一致，请重新验收')
    return target


def target_device(explicit=None):
    """本机只连一块板：--target 优先，否则要求 HDC 恰好列出一个目标。"""
    value = (explicit or '').strip()
    if value:
        if value.startswith('-'):
            raise ValueError('无效 HDC target')
        return value
    try:
        result = subprocess.run(['hdc', 'list', 'targets'], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', check=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError('无法执行 hdc list targets：'+str(error)) from error
    targets = [line.strip() for line in result.stdout.splitlines()
               if line.strip() and not line.strip().startswith('[')]
    if len(targets) != 1:
        raise ValueError(f'本机 HDC 需要恰好一个设备，当前识别到 {len(targets)} 个；请只连接本次使用的板子，或用 --target 指定')
    return targets[0]


def shell(target, script, timeout=30):
    if not isinstance(target,str) or not target.strip() or target.startswith('-'):
        raise ValueError('需要显式的 HDC target')
    marker='UAV_STAGE2_'+uuid.uuid4().hex
    wrapped='('+script+'); rc=$?; printf "\\n'+marker+':%s\\n" "$rc"'
    result=subprocess.run(['hdc','-t',target,'shell',wrapped],capture_output=True,text=True,
                          encoding='utf-8',errors='replace',timeout=timeout)
    result.check_returncode()
    # Older laptop HDC clients append a channel cleanup warning on stdout.
    output = re.sub(r'(?m)^\[W\]\[[^\n]+\] FreeChannelContinue handle->data is nullptr\s*\Z', '', result.stdout)
    match=re.search(r'\n'+marker+r':(\d+)\s*$',output)
    if not match or match[1]!='0':
        raise RuntimeError('板端命令失败或缺少退出码：'+(result.stdout+result.stderr)[-3000:])
    return result.stdout[:match.start()].strip()
