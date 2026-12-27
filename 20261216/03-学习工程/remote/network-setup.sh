#!/bin/bash
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
u=${SUDO_USER:?}
[[ $u =~ ^stu0[1-6]$ && $# == 0 ]] || exit 2
i=${u#stu0}
n=oh-$u
exec 9>"/run/$n.ensure.lock"
flock -w 15 9
if [[ ! -e /run/netns/$n ]]; then ip netns add "$n"; fi
link() { ip -n "$n" link "$@"; }
up() { link show dev "$1" | head -1 | grep -Eq '[<,]UP[,>]' || link set "$1" up; }
up lo
if ! link show dev virbr0 >/dev/null 2>&1; then link add virbr0 type bridge; fi
if ! ip -n "$n" -4 -o addr show dev virbr0 | grep -Fq '192.168.122.1/24 '; then
 ip -n "$n" addr replace 192.168.122.1/24 dev virbr0
fi
up virbr0
for j in 1 2; do
 t=tap$j
 if ! link show dev "$t" >/dev/null 2>&1; then
  ip -n "$n" tuntap add dev "$t" mode tap user "$u"
 fi
 link show dev "$t" | grep -q 'master virbr0 ' || link set "$t" master virbr0
 up "$t"
done
dhcp() { ip netns exec "$n" ss -Hulnp 'sport = :67' | grep -q 'dnsmasq'; }
if ! dhcp; then
 ip netns exec "$n" dnsmasq --conf-file=/dev/null --port=0 --bind-interfaces --interface=virbr0 --pid-file=/run/$n.pid --dhcp-leasefile=/run/$n.leases --dhcp-range=192.168.122.10,192.168.122.99,12h --dhcp-host=52:54:00:ed:0$i:01,192.168.122.11 --dhcp-host=52:54:00:ed:0$i:02,192.168.122.12 9>&-
 dhcp
fi

