"""个人任务面板 · 在笔记本回环地址显示工作台发来的状态和图片。"""
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]/'webui'
STATIC_FILES = {
    '/': ('index.html', 'text/html'),
    '/small': ('index.html', 'text/html'),
    '/dual': ('index.html', 'text/html'),
    '/app.js': ('app.js', 'text/javascript'),
    '/style.css': ('style.css', 'text/css'),
}


def make_handler(relay):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_body(self, body, mime, etag=None):
            self.send_response(200)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if etag:
                self.send_header('ETag', etag)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            route = self.path.split('?', 1)[0]
            if route in STATIC_FILES:
                filename, mime = STATIC_FILES[route]
                self.send_body((WEB / filename).read_bytes(), mime)
                return
            if route not in ('/api/state', '/api/preview'):
                self.send_error(404)
                return

            body = relay.get(route)
            if body is None:
                self.send_error(503)
                return
            token, payload = body
            if token and self.headers.get('If-None-Match') == token:
                self.send_response(304)
                self.end_headers()
            else:
                self.send_body(payload, 'application/json', token)
            return

    return Handler


def monitor(command, port):
    """笔记本通过一条 SSH 连接读取状态，网页只绑定回环地址。"""
    import subprocess
    import threading

    relay = {}
    def receive(stream):
        try:
            for line in stream:
                message = json.loads(line)
                packet = message['packet']
                if 'preview' in message:
                    body = json.dumps(dict(preview=message['preview'], run_id=packet['run_id'])).encode()
                    relay['/api/preview'] = ('"'+hashlib.sha256(body).hexdigest()+'"', body)
                relay['/api/state'] = (None, json.dumps(packet).encode())
        finally:
            relay.clear()
            server.shutdown()

    with ThreadingHTTPServer(('127.0.0.1', port), make_handler(relay=relay)) as server:
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            threading.Thread(target=receive, args=(process.stdout,), daemon=True).start()
            print(f'个人任务面板 http://127.0.0.1:{port}/', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return 0
            finally:
                if process.poll() is None:
                    process.terminate()
            return process.wait()
