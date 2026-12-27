#!/usr/bin/env python3
"""Thin HTTP /detect wrapper around the OHOS GroundingDINO engine.Worker.

Runs ON D board using its Python 3.12 + tcim_lite + XH2A NPU. It does NOT modify
the course files. The canonical inputs/outputs are the course engine.detect()
contract (same as our pipeline's dino_http backend expects).

Usage (on D, after sourcing dino_env.sh):
  python3 dino_http_server.py --host 127.0.0.1 --port 8083 \
      --service-dir "$PWD" --model /data/local/.../model.hmm --tokenizer .../tokenizer
"""
import argparse
import json
import os
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8083)
    ap.add_argument("--service-dir", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--device", type=int, default=0)
    args = ap.parse_args()

    # Do not modify the course source directory: disable bytecode writes.
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.abspath(args.service_dir))
    from engine import Detector

    sys.stderr.write("SIMFIRE_DINO_LOADING provider=grounding_dino_tiny_360p_xh2_board_D\n")
    sys.stderr.flush()
    t0 = time.time()
    det = Detector(args.model, args.tokenizer, args.device)
    sys.stderr.write("SIMFIRE_DINO_READY load_s=%.2f\n" % (time.time() - t0))
    sys.stderr.flush()
    provider = "ohos-xh2a-tcim-lite"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *a):
            sys.stderr.write("HTTP " + (fmt % a) + "\n")
            sys.stderr.flush()

        def send_json(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?", 1)[0] == "/health":
                self.send_json({"ready": True, "provider": provider, "transport": "http_on_board_D_tcim_lite"})
            else:
                self.send_json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path.split("?", 1)[0] != "/detect":
                self.send_json({"error": "not found"}, 404)
                return
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n <= 0 or n > 16 * 1024 * 1024:
                    self.send_json({"error": "invalid content length"}, 400)
                    return
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                encoded = req.get("image_base64")
                prompt = req.get("prompt")
                threshold = req.get("threshold", 0.35)
                if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4096:
                    self.send_json({"error": "invalid prompt"}, 400)
                    return
                if not isinstance(encoded, str) or not encoded:
                    self.send_json({"error": "missing image_base64"}, 400)
                    return
                threshold = float(threshold)
                if not (0 <= threshold <= 1):
                    self.send_json({"error": "invalid threshold"}, 400)
                    return
                timings = {}
                result = det.detect(encoded, prompt, threshold, timings)
                result["provider"] = provider
                result["board"] = "D (XH2A NPU)"
                result["timings"] = timings
                self.send_json(result)
            except Exception as e:
                sys.stderr.write("DETECT_ERROR %s: %s\n%s\n" % (type(e).__name__, e, traceback.format_exc()))
                sys.stderr.flush()
                self.send_json({"error": type(e).__name__ + ": " + str(e)}, 500)

    srv = HTTPServer((args.host, args.port), Handler)
    sys.stderr.write("SIMFIRE_DINO_LISTEN http://%s:%d\n" % (args.host, args.port))
    sys.stderr.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
