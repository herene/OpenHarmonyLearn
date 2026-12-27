"""USB-only Stage 0 adapter of Workstation env/robopi_touch.py and robopi-mipi.py."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import zlib

DEVICE = '/dev/block/mmcblk0p5'
BOOT = '/dev/block/by-name/boot_linux'
BLOCK = 4096
SIZE = 96 * 1024 * 1024
HOME = Path.home()/'.local/share/ohuav/robopi-mipi'
PATCH = Path(__file__).with_name('touch.delta')

# ext2 has 16384 blocks. The remaining 32 MiB vary between boards.
FS = 16384 * BLOCK
BASE = 'fafabe082eaa752e2d715e50b1cf862670a54fefb813ad8d95921559b3029447'
ENABLED = '8905a9901c01c74c02fde074641dda14c819635e67dbdac5dd46b3450c25dfe0'
DELTA = '90c4469e23db2f66b4ef9aed230196a616fb84dbd8e09b4f4f7ee52db57f0313'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_image(source, output):
    require(source.stat().st_size == SIZE, '仅支持 96 MiB boot_linux 分区文件')
    data = source.read_bytes()
    require(len(data) == SIZE and sha(data[:FS]) == BASE, '需要原版 96 MiB boot_linux')
    patch = PATCH.read_bytes()
    require(sha(patch) == DELTA, '差分包校验失败')
    diff = zlib.decompress(patch)
    require(len(diff) == FS, '差分长度错误')
    result = bytearray(data)
    for start in range(0, FS, BLOCK):
        end = start + BLOCK
        block = diff[start:end]
        if block != bytes(BLOCK):
            result[start:end] = bytes(a ^ b for a, b in zip(data[start:end], block))
    require(sha(result[:FS]) == ENABLED, '触屏镜像校验失败')
    with output.open('xb') as dst:
        dst.write(result)
    expected = sha(result)
    require(digest(output) == expected, '输出校验失败')
    return expected


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    require(path.stat().st_size == SIZE, f'镜像大小不符 {path}')
    h = hashlib.sha256()
    with path.open('rb') as src:
        for data in iter(lambda: src.read(1048576), b''):
            h.update(data)
    return h.hexdigest()


def ranges(old, new):
    """Coalesce changed blocks. Write filesystem metadata at the start last."""
    spans = []
    with old.open('rb') as a, new.open('rb') as b:
        for index in range(SIZE // BLOCK):
            if a.read(BLOCK) == b.read(BLOCK):
                continue
            if spans and sum(spans[-1]) == index:
                spans[-1][1] += 1
            else:
                spans.append([index, 1])
    require(0 < sum(n for _, n in spans) <= 64, '镜像差异超出已验证范围')
    return sorted(spans, key=lambda span: span[0] == 0)


@contextmanager
def update_lock():
    """Keep two local runs from racing a write, reboot or HDC mode switch."""
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (HOME/'update.lock').open('a+b') as lock:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('无法锁定触屏工具，请确认没有其他配板操作') from exc
        yield


def identity(serial):
    return f"""
set -- $(param get ohos.boot.sn)
test "$1" = {serial}
test "$(cat /proc/device-tree/model)" = "Syslong RK3588 RoboPi V1 Board"
set -- $(param get const.product.software.version)
test "$1 $2" = "OpenHarmony 6.1.0.35"
test "$(uname -r)" = 6.6.101
test "$(readlink -f {BOOT})" = {DEVICE}
test "$(cat /sys/class/block/mmcblk0p5/size)" = 196608
"""


class Board:
    def __init__(self, hdc, serial):
        require(re.fullmatch(r'[0-9a-fA-F]{32}', serial), '触屏工具需要完整的 32 位板号')
        self.hdc = hdc
        self.serial = serial
        self.identity = identity(serial)

    def command(self, *args, timeout=30):
        r = subprocess.run([self.hdc, *args], capture_output=True, text=True,
                           errors='replace', timeout=timeout)
        require(r.returncode == 0 and '[Fail]' not in r.stdout + r.stderr,
                (r.stderr or r.stdout).strip()[:300] or 'HDC 失败')
        return r.stdout.replace(chr(0), '').strip()

    def online(self):
        rows = self.command('list', 'targets', '-v').splitlines()
        return sum(row.split()[:3] == [self.serial, 'USB', 'Connected'] for row in rows) == 1

    def call(self, *args, timeout=30):
        return self.command('-t', self.serial, *args, timeout=timeout)

    def shell(self, command, timeout=30):
        done = 'OK_' + secrets.token_hex(8)
        result = self.call('shell', f'set -e\n{command}\necho {done}', timeout=timeout)
        lines = result.splitlines()
        require(done in lines, '请核对 RoboPi V1 板型、系统版本、分区和 HDC 权限，板端检查或操作未完成：' + result[-300:])
        return '\n'.join(lines[:lines.index(done)]).strip()

    def inspect(self):
        require(self.online(), f'{self.serial} 未连接，不切换设备')
        sn = self.shell('param get ohos.boot.sn')
        require(sn == self.serial, '板号不符，停止操作')
        values = self.shell(self.identity + f"""
cat /proc/sys/kernel/random/boot_id
sha256sum {DEVICE}
""").splitlines()
        require(len(values) == 2 and re.fullmatch(r'[0-9a-f-]{36}', values[0])
                and re.fullmatch(r'[a-f0-9]{64}', values[1][:64]), '无法读取启动信息')
        return values[0].strip(), values[1].split()[0]


    def verify(self):
        try:
            self.shell("""
test "$(cat /sys/class/drm/card0-DSI-1/status)" = connected
test "$(cat /sys/class/drm/card0-DSI-1/enabled)" = enabled
grep -qx 800x1280 /sys/class/drm/card0-DSI-1/modes
test -r /sys/class/backlight/backlight/actual_brightness
hidumper -s 3101 -a '-l' | grep -i 'deviceName:VSoC touchscreen'
""")
        except RuntimeError as exc:
            raise RuntimeError('触屏配置已存在，但屏幕或触摸设备未就绪。请联系教师检查接线，'
                               '无屏时可使用 --tcp-only') from exc
        print('已验证 DSI-1 800×1280 和触摸设备注册，请实际点按四角核对触控。')

    def enable(self):
        print(f'正在检查 {self.serial} 的原厂触屏配置…', flush=True)
        _, current = self.inspect()
        info = self.shell(self.identity + f'dd if={DEVICE} bs=1048576 count=64 2>/dev/null | sha256sum', 60)
        key = info.partition(' ')[0]
        if key == ENABLED:
            print(f'{self.serial} 已启用 MIPI + GT911，无需写入或重启。')
            self.verify()
            return
        require(key == BASE, '不支持的启动分区，未写入。请联系教师核对固件')
        print(f'RoboPi V1 · {self.serial} · 原版 HDMI。启用原厂触屏将备份并改写启动分区，自动重启。')
        try:
            answer = input('请确认本人板卡空闲、独立供电稳定、原厂屏两条排线已接好。'
                           '输入 yes 启用，直接回车仅开启 TCP：').strip().lower()
        except EOFError as exc:
            raise RuntimeError('未确认触屏操作，无屏时请使用 --tcp-only') from exc
        if answer in ('', 'n', 'no'):
            print('已跳过触屏启用。')
            return
        require(answer == 'yes', '未确认，已取消本次配板')
        print('请保持独立供电和 USB 连接，操作期间不要拔线或中断程序。', flush=True)
        self.update(current)

    def update(self, old):
        boot_id, actual = self.inspect()
        require(actual == old, '设备状态变化，请重新检查')
        token = secrets.token_hex(8)
        local = HOME/'backups'/self.serial/token
        local.mkdir(mode=0o700, parents=True)
        backup = local/'boot_linux.img'
        remote = '/data/local/tmp/robopi-mipi-' + token
        self.shell(self.identity + f"""
test "$(id -u)" = 0
test "$(cat /sys/class/block/mmcblk0p5/ro)" = 0
mkdir -m 700 {remote}
""")
        try:
            self.shell(f'dd if={DEVICE} of={remote}/before bs=1048576 count=96 conv=fsync', 90)
            self.call('file', 'recv', remote+'/before', str(backup), timeout=180)
            require(digest(backup) == old, '备份校验失败，不写入')
            print(f'已验证备份 {backup} ({old})', flush=True)
            image = local/'enabled.img'
            expected = make_image(backup, image)
            spans = ranges(backup, image)
            self.call('file', 'send', str(image), remote+'/after', timeout=180)
            # Check the target again in the same shell as dd, including after USB reconnects.
            write = self.identity + f"""
test "$(cat /proc/sys/kernel/random/boot_id)" = "{boot_id}"
test -r /proc/self/mountinfo
dev=$(cat /sys/class/block/mmcblk0p5/dev)
if grep -q " $dev " /proc/self/mountinfo; then exit 1; else test "$?" = 1; fi
set -- $(sha256sum {remote}/after)
test "$1" = {expected}
set -- $(sha256sum {DEVICE})
test "$1" = {old}
"""
            for index, count in spans:
                write += (f'dd if={remote}/after of={DEVICE} bs={BLOCK} skip={index} '
                          f'seek={index} count={count} conv=notrunc,fsync\n')
            write += f'sync\nset -- $(sha256sum {DEVICE})\ntest "$1" = {expected}'
            try:
                self.shell(write, 120)
            except (RuntimeError, OSError, subprocess.TimeoutExpired, KeyboardInterrupt):
                print(f'分区写入结果未确认，请保持供电，不要重启。备份 {backup}', file=sys.stderr)
                raise
        finally:
            try:
                self.shell(self.identity + f'rm -f {remote}/before {remote}/after && rmdir {remote}')
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                print(f'未能清理板端临时目录 {remote}，请告知教师：{exc}', file=sys.stderr)
        require(self.inspect() == (boot_id, expected), '写后校验失败，不重启')
        print('分区校验通过，正在重启指定板', flush=True)
        self.call('target', 'boot')
        self.wait_boot(boot_id, expected)

    def wait_boot(self, previous, expected):
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            time.sleep(3)
            try:
                if not self.online():
                    continue
                boot_id = self.shell('cat /proc/sys/kernel/random/boot_id')
                if boot_id == previous or self.shell('param get bootevent.boot.completed') != 'true':
                    continue
            except (RuntimeError, subprocess.TimeoutExpired):
                # HDC may appear before the shell is ready.
                continue
            require(self.inspect() == (boot_id, expected), '重启后板号或分区校验不一致')
            self.verify()
            return
        raise RuntimeError('未确认重启完成，请保持供电并联系教师核对原板 USB 连接，不要重复刷写')
