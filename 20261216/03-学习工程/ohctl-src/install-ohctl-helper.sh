#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID:-$(id -u)} -ne 0 ]]; then
    echo "请用 sudo 运行：sudo bash scripts/install-ohctl-helper.sh" >&2
    exit 1
fi

target=${1:-${SUDO_USER:-}}
if [[ ! $target =~ ^stu0[1-8]$ ]]; then
    echo "用法：sudo bash scripts/install-ohctl-helper.sh [stu0N]" >&2
    exit 2
fi

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source_helper="$repo/ohctl-helper"
if [[ ! -f "$source_helper" ]]; then
    echo "找不到 $source_helper" >&2
    exit 1
fi

install -o root -g root -m 0755 "$source_helper" /usr/local/sbin/ohctl-helper

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf '%s ALL=(root) NOPASSWD: /usr/local/sbin/ohctl-helper ""\n' "$target" > "$tmp"
chmod 0440 "$tmp"
visudo -cf "$tmp" >/dev/null
# sudoers uses last-match-wins.  Keep this specific rule after the course's
# broad student rule (99-oh-phase2-students), otherwise PASSWD:ALL wins.
install -o root -g root -m 0440 "$tmp" "/etc/sudoers.d/zzz-ohctl-$target"
rm -f "/etc/sudoers.d/90-ohctl-$target"

echo "已安装 /usr/local/sbin/ohctl-helper"
echo "已授权：$target 可免密运行受控 helper"
echo "下一步：cd $repo && ./ohctl --help"
