#!/usr/bin/env python3
"""In-memory HTTP server for the multi-device flower-passing exercise.

The client identity is the TCP source IPv4 address.  GET /state returns the
current holder and round; POST /pass advances the holder when the request is
made by the current holder with the current session and round.
"""

import argparse
import fcntl
import json
import secrets
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def interface_ipv4(name):
    """Return an interface's IPv4 address using only the Python standard library."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        packed = struct.pack("256s", name[:15].encode("utf-8"))
        raw = fcntl.ioctl(sock.fileno(), 0x8915, packed)[20:24]
        return socket.inet_ntoa(raw)
    finally:
        sock.close()


class GameState:
    def __init__(self, players, shuffle=False):
        self.players = list(players)
        self.shuffle = shuffle
        self.session = secrets.token_hex(8)
        self.holder = self.players[0]
        self.round = 0
        self.lock = threading.Lock()

    def snapshot(self, me):
        return {
            "me": me,
            "players": self.players,
            "holder": self.holder,
            "session": self.session,
            "round": self.round,
        }

    def next_holder(self):
        if len(self.players) == 1:
            return self.players[0]
        if self.shuffle:
            choices = [p for p in self.players if p != self.holder]
            return secrets.choice(choices)
        index = self.players.index(self.holder)
        return self.players[(index + 1) % len(self.players)]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    game = None

    def log_message(self, fmt, *args):
        print("%s %s" % (self.client_address[0], fmt % args), flush=True)

    def send_json(self, code, payload):
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def source_ip(self):
        return self.client_address[0]

    def do_GET(self):
        if urlsplit(self.path).path != "/state":
            self.send_json(404, {"error": "not found"})
            return
        me = self.source_ip()
        with self.game.lock:
            if me not in self.game.players:
                self.send_json(403, {"error": "source IP not in players", "me": me})
                return
            self.send_json(200, self.game.snapshot(me))

    def do_POST(self):
        if urlsplit(self.path).path != "/pass":
            self.send_json(404, {"error": "not found"})
            return
        me = self.source_ip()
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 65536:
            self.send_json(400, {"error": "invalid body"})
            return
        try:
            request = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self.send_json(400, {"error": "invalid json"})
            return
        session = request.get("session")
        round_number = request.get("round")
        if not isinstance(session, str) or not isinstance(round_number, int):
            self.send_json(400, {"error": "session and round are required"})
            return
        with self.game.lock:
            if me not in self.game.players:
                self.send_json(403, {"error": "source IP not in players", "me": me})
                return
            if (me != self.game.holder or session != self.game.session or
                    round_number != self.game.round):
                self.send_json(409, {
                    "error": "stale request",
                    "me": me,
                    "holder": self.game.holder,
                    "session": self.game.session,
                    "round": self.game.round,
                })
                return
            self.game.holder = self.game.next_holder()
            self.game.round += 1
            self.send_json(200, self.game.snapshot(me))


def main():
    parser = argparse.ArgumentParser(description="Multi-device flower-passing server")
    parser.add_argument("--bridge", help="listen on the IPv4 address of this bridge")
    parser.add_argument("--bind", help="listen on this IPv4 address (e.g. 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--players", nargs="+", required=True,
                        help="player IPv4 addresses in passing order")
    parser.add_argument("--shuffle", action="store_true", help="pass to a random other player")
    args = parser.parse_args()

    if len(set(args.players)) != len(args.players):
        parser.error("--players contains duplicate addresses")
    for player in args.players:
        socket.inet_aton(player)
    if args.bridge and args.bind:
        parser.error("use either --bridge or --bind")
    bind_address = args.bind
    if args.bridge:
        bind_address = interface_ipv4(args.bridge)

    Handler.game = GameState(args.players, args.shuffle)
    server = ThreadingHTTPServer((bind_address or "127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    print("flower-server listening on %s:%d; players=%s; session=%s; holder=%s" %
          (server.server_address[0], server.server_address[1], ",".join(args.players),
           Handler.game.session, Handler.game.holder), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
