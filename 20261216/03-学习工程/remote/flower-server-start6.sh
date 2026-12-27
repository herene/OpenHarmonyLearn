#!/bin/sh
cd /data/local/tmp/flower-server || exit 1
if [ -f server.pid ]; then
  pid=$(cat server.pid)
  if [ -n "$pid" ]; then
    kill "$pid" 2>/dev/null || true
    sleep 1
  fi
fi
LD_LIBRARY_PATH=/sys_prod/robot/out/lib nohup /sys_prod/robot/out/bin/python3 server.py \
  --bind 0.0.0.0 --port 8080 \
  --players 192.168.122.11 192.168.122.12 192.168.122.13 \
            192.168.122.14 192.168.122.15 192.168.122.16 \
  >server.log 2>&1 < /dev/null &
echo $! > server.pid
