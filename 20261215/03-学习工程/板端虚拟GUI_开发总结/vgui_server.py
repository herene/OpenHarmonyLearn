# -*- coding: utf-8 -*-
"""板端虚拟 GUI 服务端（仅用 Python 标准库 + hdc.exe）。

架构：
    浏览器  <--HTTP：页面 / 帧 / 动作 / 事件-->  vgui_server.py  <--hdc shell/file-->  板子

设计要点（解决“一直卡在正在抓帧”）：
  * 单一后台采集线程按固定节拍抓帧，永远只保留**最新一帧**；
    浏览器轮询 /api/frame?after=<seq>，有新帧才返回图片，否则长轮询等待。
    这样慢抓帧不会拖垮页面：没有新帧时页面继续显示上一帧，而不是卡在 loading。
  * 所有 hdc 调用都加锁串行化，避免多个并发 hdc 互踩。
  * 客户端断开、SSE 重连等 ConnectionError 一律静默忽略，不再刷堆栈。
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HDC = os.environ.get("VGUI_HDC", r"D:\OH61\ohos-toolchains-6.1.0.35\bin\hdc.exe")
if not os.path.exists(HDC):
    HDC = r"D:\OH61\ohos-toolchains-6.1.0.31\windows\toolchains\hdc.exe"

DEV_DIR = "/data/local/tmp/vgui_work"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PAGE_PATH = os.path.join(BASE_DIR, "vgui.html")

SERIAL = os.environ.get("VGUI_SERIAL", "").strip()
FRAME_PERIOD = float(os.environ.get("VGUI_FRAME_PERIOD", "1.0"))   # 采集节拍（秒）
SHOT_TIMEOUT = 25
QUIET_TIMEOUT = 15
LONG_POLL_MAX = 20.0      # /api/frame 最长等待
LISTEN_HOST = os.environ.get("VGUI_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("VGUI_PORT", "8765"))

# ---- 全局状态 ----
_state_lock = threading.Lock()
_hdc_lock = threading.Lock()          # 所有 hdc 子进程串行
_frame_cond = threading.Condition()   # 新帧通知
_state = {
    "serial": "",
    "frames": 0,
    "last_frame_ts": 0.0,
    "last_error": "",
    "last_event": "",
    "last_action": 0.0,
    "started": time.time(),
    "shot_ms": 0,
}
_latest = {"seq": 0, "data": b"", "ts": 0.0, "width": 0, "height": 0}


def log(msg):
    sys.stderr.write("[vgui] %s %s\n" % (time.strftime("%H:%M:%S"), msg))
    sys.stderr.flush()


# ---------------------------------------------------------------- HDC 封装

def run(cmd, timeout=QUIET_TIMEOUT):
    """执行命令并返回 (rc, stdout, stderr)。"""
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace"), \
            p.stderr.decode("utf-8", "replace")
    except FileNotFoundError:
        return 127, "", "hdc 不存在: %s" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 126, "", str(exc)


def hdc(*args, timeout=QUIET_TIMEOUT, lock=True):
    if SERIAL:
        cmd = [HDC, "-t", SERIAL] + list(args)
    else:
        cmd = [HDC] + list(args)
    if lock:
        with _hdc_lock:
            return run(cmd, timeout=timeout)
    return run(cmd, timeout=timeout)


def pick_serial():
    """选择唯一一台 USB+Connected 的设备；list targets 不占用 _hdc_lock。"""
    if SERIAL:
        _state["serial"] = SERIAL
        return SERIAL
    for _attempt in range(3):
        rc, out, _err = hdc("list", "targets", "-v", lock=False)
        if rc == 0:
            for line in out.splitlines():
                parts = line.split()
                # 格式：<serial> <USB|UART|TCP> <状态> <主机> <类型>
                if len(parts) >= 4 and parts[1] == "USB" and parts[2] == "Connected":
                    _state["serial"] = parts[0]
                    return parts[0]
        time.sleep(1.0)
    return ""


def sh(command, timeout=QUIET_TIMEOUT):
    serial = _state.get("serial") or pick_serial()
    if not serial:
        return 125, "", "没有可用的 USB Connected 设备"
    return hdc("-t", serial, "shell", command, timeout=timeout)


def ensure_device():
    rc, out, _err = sh("echo vgui-ok")
    if rc != 0 or "vgui-ok" not in out:
        return False
    sh("mkdir -p %s" % DEV_DIR)
    return True


def take_shot():
    """抓一帧：板上 snapshot_display 生成 jpeg，再 hdc recv 到本地并删掉远端。

    返回 (jpeg_bytes, 耗时ms) 或 (None, 耗时ms)。
    """
    t0 = time.time()
    serial = _state.get("serial") or pick_serial()
    if not serial:
        return None, int((time.time() - t0) * 1000)
    stamp = "%d_%d" % (int(t0 * 1000), os.getpid() % 1000)
    remote = "%s/f_%s.jpeg" % (DEV_DIR, stamp)
    local = os.path.join(BASE_DIR, "_tmp_vgui_%s.jpeg" % stamp)
    with _hdc_lock:
        rc, _out, _err = run([HDC, "-t", serial, "shell",
                              "snapshot_display -f %s" % remote], timeout=SHOT_TIMEOUT)
        if rc != 0:
            return None, int((time.time() - t0) * 1000)
        rc, _out, _err = run([HDC, "-t", serial, "file", "recv", remote, local],
                             timeout=QUIET_TIMEOUT)
        run([HDC, "-t", serial, "shell", "rm -f %s %s/*.jpeg" % (remote, DEV_DIR)],
            timeout=QUIET_TIMEOUT)
    if rc != 0 or not os.path.exists(local):
        return None, int((time.time() - t0) * 1000)
    try:
        with open(local, "rb") as f:
            data = f.read()
    finally:
        try:
            os.remove(local)
        except OSError:
            pass
    if not data:
        return None, int((time.time() - t0) * 1000)
    return data, int((time.time() - t0) * 1000)


# ---------------------------------------------------------------- 采集线程

class CaptureWorker(threading.Thread):
    """单线程循环：抓帧 -> 更新最新帧 -> 唤醒长轮询。"""

    def __init__(self):
        super().__init__(daemon=True, name="capture")
        self.stopped = threading.Event()
        self._force = threading.Event()
        self._last_serial = ""

    def force(self):
        self._force.set()

    def stop(self):
        self.stopped.set()
        self._force.set()

    def run(self):
        while not self.stopped.is_set():
            t0 = time.time()
            if not _state.get("serial"):
                pick_serial()
            data, ms = take_shot()
            if data:
                with _frame_cond:
                    _latest["seq"] += 1
                    _latest["data"] = data
                    _latest["ts"] = time.time()
                    _frame_cond.notify_all()
                    _state["frames"] += 1
                    _state["last_frame_ts"] = time.time()
                    _state["last_error"] = ""
                    _state["shot_ms"] = ms
            else:
                with _frame_cond:
                    _state["last_error"] = "抓帧失败（设备或 snapshot_display 异常）"
                    _frame_cond.notify_all()
            # 按节拍等待；被 force() 或停止时立刻醒来
            self._force.wait(max(0.15, FRAME_PERIOD - (time.time() - t0)))
            self._force.clear()


# ---------------------------------------------------------------- 输入注入

def _action(cmd):
    return sh("uitest uiInput " + cmd, timeout=20)


def do_action(body):
    """返回 (ok, 描述)。"""
    action = body.get("action", "")
    if action == "tap":
        rc, _o, _e = _action("click %d %d" % (int(body["x"]), int(body["y"])))
    elif action == "double":
        rc, _o, _e = _action("doubleClick %d %d" % (int(body["x"]), int(body["y"])))
    elif action == "long":
        rc, _o, _e = _action("longClick %d %d" % (int(body["x"]), int(body["y"])))
    elif action == "swipe":
        v = max(200, min(40000, int(body.get("velocity", 1200))))
        rc, _o, _e = _action("swipe %d %d %d %d %d" % (
            int(body["x1"]), int(body["y1"]), int(body["x2"]), int(body["y2"]), v))
    elif action == "key":
        rc, _o, _e = _action("keyEvent %s" % body.get("key", "Home"))
    elif action == "back":
        rc, _o, _e = _action("keyEvent Back")
    elif action == "home":
        rc, _o, _e = _action("keyEvent Home")
    elif action == "power":
        rc, _o, _e = _action("keyEvent Power")
    elif action == "text":
        text = str(body.get("text", ""))
        quoted = "'" + text.replace("'", "'\\''") + "'"
        rc, _o, _e = _action("text " + quoted)
    else:
        return False, "未知动作: %s" % action
    return rc == 0, ("ok" if rc == 0 else "rc=%d" % rc)


# ---------------------------------------------------------------- HTTP 处理

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "vgui/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        sys.stderr.write("[vgui] %s\n" % (fmt % args))
        sys.stderr.flush()

    # 客户端断开连接是常态（页面刷新、SSE 重连），不能让它刷堆栈
    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
                TimeoutError, OSError):
            self.close_connection = True

    def handle(self):
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
                TimeoutError, OSError):
            pass

    # ---- 通用 ----
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _write(self, body, ctype, status=200):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def _json(self, obj, status=200):
        self._write(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8", status)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    # ---- GET ----
    def do_GET(self):
        try:
            self._route_get()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def _route_get(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path
        if path in ("/", "/index.html", "/vgui.html"):
            with open(PAGE_PATH, "rb") as f:
                self._write(f.read(), "text/html; charset=utf-8")
        elif path == "/api/frame":
            self._handle_frame(query)
        elif path == "/api/shot":
            # 兼容旧接口：立刻返回当前帧（无帧则抓一帧）
            with _frame_cond:
                data = _latest["data"]
                seq = _latest["seq"]
            if not data:
                data, _ms = take_shot()
            if not data:
                self._json({"ok": False, "error": "抓帧失败"}, 502)
                return
            self._write(data, "image/jpeg")
        elif path == "/api/status":
            with _frame_cond:
                st = dict(_state)
                st["frame_seq"] = _latest["seq"]
                st["frame_ts"] = _latest["ts"]
            st["uptime"] = round(time.time() - st["started"], 1)
            st["dev_dir"] = DEV_DIR
            self._json(st)
        elif path == "/api/stream":
            self._sse()
        else:
            self._json({"ok": False, "error": "not found"}, 404)

    def _handle_frame(self, query):
        """长轮询：有新帧立即返回图片，否则最多等 LONG_POLL_MAX 秒。"""
        try:
            after = int(query.get("after", ["0"])[0])
        except ValueError:
            after = 0
        deadline = time.time() + LONG_POLL_MAX
        with _frame_cond:
            while _latest["seq"] <= after and time.time() < deadline:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                _frame_cond.wait(min(remaining, 2.0))
            seq = _latest["seq"]
            data = _latest["data"]
            ts = _latest["ts"]
            err = _state["last_error"]
        if seq <= after or not data:
            # 204：没有新帧，页面保持上一帧
            self._write(b"", "text/plain", 204)
            _state["last_error"] = err
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Seq", str(seq))
            self.send_header("X-Frame-Ts", "%.3f" % ts)
            self._cors()
            self.end_headers()
            self.wfile.write(data)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def _sse(self):
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self._cors()
            self.end_headers()
            self.wfile.write(b"retry: 5000\n\n")
            self.wfile.flush()
            while not stopping.is_set():
                time.sleep(5)
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError,
                TimeoutError, OSError):
            self.close_connection = True

    # ---- POST ----
    def do_POST(self):
        try:
            self._route_post()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    def _route_post(self):
        if urllib.parse.urlparse(self.path).path != "/api/action":
            self._json({"ok": False, "error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            self._json({"ok": False, "error": "JSON 解析失败"}, 400)
            return
        action = body.get("action", "")
        _state["last_event"] = "%s @ %s" % (action, time.strftime("%H:%M:%S"))
        try:
            ok, detail = do_action(body)
        except (KeyError, ValueError, TypeError) as exc:
            self._json({"ok": False, "error": "参数错误: %s" % exc}, 400)
            return
        _state["last_action"] = time.time()
        if ok:
            worker.force()           # 立即抓一帧，让页面尽快看到结果
        self._json({"ok": ok, "detail": detail})


# ---------------------------------------------------------------- 启动

stopping = threading.Event()
worker = None


def main(argv):
    global LISTEN_PORT, HDC, worker
    args = argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--port" and i + 1 < len(args):
            LISTEN_PORT = int(args[i + 1]); i += 2
        elif args[i] == "--hdc" and i + 1 < len(args):
            HDC = args[i + 1]; i += 2
        else:
            i += 1
    if not os.path.exists(HDC):
        sys.stderr.write("找不到 hdc.exe: %s\n" % HDC)
        return 2
    serial = pick_serial()
    if not serial:
        sys.stderr.write("没有找到 USB Connected 设备，请确认 hdc list targets -v\n")
        return 3
    if not ensure_device():
        sys.stderr.write("设备命令执行失败（echo vgui-ok 未通过）\n")
        return 4
    _state["serial"] = serial

    worker = CaptureWorker()
    worker.start()

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler)
    server.daemon_threads = True
    print("板端虚拟 GUI 服务已启动：http://%s:%d/" % (LISTEN_HOST, LISTEN_PORT), flush=True)
    print("设备: %s   hdc: %s   工作目录: %s   抓帧节拍: %.1fs"
          % (serial, HDC, DEV_DIR, FRAME_PERIOD), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stopping.set()
        worker.stop()
        server.server_close()
        try:
            sh("rm -rf %s" % DEV_DIR)
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
