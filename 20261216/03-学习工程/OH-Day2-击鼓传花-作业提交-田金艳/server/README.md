# flower-server

课堂多设备击鼓传花服务端，仅依赖 Python 3 标准库。

## 接口

- `GET /state`：以 TCP 源 IPv4 识别设备；玩家返回 `me/players/holder/session/round`，非玩家返回 `403`。
- `POST /pass`：请求体必须带当前 `session` 和 `round`。仅当前持花设备可以推进；否则 `409`，非玩家 `403`。
- 新局：服务端重启即重新生成 session、把 holder 重置为名单第一台。
- 可选 `--shuffle`：每次把花传给名单中的另一台随机设备。

## 当前本次演示

服务端运行在 OH-1（`192.168.122.11:8080`），六人名单为：

`192.168.122.11 192.168.122.12 192.168.122.13 192.168.122.14 192.168.122.15 192.168.122.16`

`start6.sh` 是本次实验机上的 guest 启动脚本：

```bash
LD_LIBRARY_PATH=/sys_prod/robot/out/lib \
  /sys_prod/robot/out/bin/python3 server.py \
  --bind 0.0.0.0 --port 8080 --players 192.168.122.11 ... 192.168.122.16
```

在普通 Linux 宿主机上可直接使用 `--bridge virbr0`，或使用 `--bind` 指定监听地址。不要把 `start6.sh` 中的 guest 路径当成通用路径。
