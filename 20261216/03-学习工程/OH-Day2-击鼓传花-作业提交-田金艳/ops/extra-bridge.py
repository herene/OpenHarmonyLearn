#!/usr/bin/env python3
"""Host-loopback TCP to Unix-socket bridge for VM instances 3..6."""
import os
import select
import socket
import threading

BASE = os.path.join(os.environ["HOME"], "eduoh", ".cache")
PORTS = [5903, 5904, 5905, 5906, 7003, 7004, 7005, 7006,
         55558, 55559, 55560, 55561]


def relay(conn, unix_path):
    guest = None
    try:
        guest = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        guest.connect(unix_path)
        while True:
            readable, _, _ = select.select([conn, guest], [], [])
            for src in readable:
                data = src.recv(65536)
                if not data:
                    return
                (guest if src is conn else conn).sendall(data)
    except OSError:
        pass
    finally:
        for sock in (conn, guest):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass


def serve(port):
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(16)
    path = os.path.join(BASE, "%d.sock" % port)
    while True:
        conn, _ = server.accept()
        threading.Thread(target=relay, args=(conn, path), daemon=True).start()


for port in PORTS:
    threading.Thread(target=serve, args=(port,), daemon=True).start()

threading.Event().wait()
