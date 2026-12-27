"""Local-ignored PC probe for DeepSeek official API. Never prints the key."""
import base64
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

EXP = Path(r"F:\work\OpenHarmony\20261219\03-学习工程\OpenHarmony_ClawMate-deepseek-exp")
BASE = Path(r"F:\work\OpenHarmony\20261219\03-学习工程\OpenHarmony_ClawMate")
KEY_FILE = EXP / "deepseek.local.key"
OUT = EXP / "reports" / "deepseek-pc-probe.json"
ENDPOINT = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-flash"


def api_key():
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key or any(ch.isspace() for ch in key):
        raise SystemExit("local key file has unexpected shape")
    return key


def post(key, payload, timeout=120):
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(ENDPOINT, data=raw, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"
    })
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            elapsed = round(time.perf_counter() - started, 3)
            return resp.status, elapsed, json.loads(body)
    except urllib.error.HTTPError as err:
        elapsed = round(time.perf_counter() - started, 3)
        text = err.read(2000).decode("utf-8", "replace")
        return err.code, elapsed, {"error_body": text}


def main():
    key = api_key()
    result = {}

    text_payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "只回复：DEEPSEEK_FLASH_READY。不要调用任何工具。"}],
        "max_tokens": 32,
        "thinking": {"type": "disabled"},
    }
    status, elapsed, obj = post(key, text_payload)
    result["text"] = {"status": status, "elapsed_s": elapsed, "response": obj}
    print("text_status", status, "elapsed_s", elapsed)
    if status == 200:
        msg = obj["choices"][0]["message"]
        print("text_reply", repr((msg.get("content") or "")[:200]))
        print("usage", obj.get("usage"))
    else:
        print("text_error", str(obj)[:1000])

    image_path = BASE / "reports" / "final-task1-c.jpeg"
    image_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    vision_payload = {
        "model": MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": "看截图，只回答图中正文显示的文字，不要解释，不要调用工具。"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image_b64}},
            ],
        }],
        "max_tokens": 100,
        "thinking": {"type": "disabled"},
    }
    status, elapsed, obj = post(key, vision_payload)
    result["vision"] = {"status": status, "elapsed_s": elapsed, "image_path": str(image_path),
                        "image_bytes": image_path.stat().st_size, "response": obj}
    print("vision_status", status, "elapsed_s", elapsed, "image_bytes", image_path.stat().st_size)
    if status == 200:
        msg = obj["choices"][0]["message"]
        print("vision_reply", repr((msg.get("content") or "")[:500]))
        print("usage", obj.get("usage"))
    else:
        print("vision_error", str(obj)[:1000])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["text"]["status"] == 200 and result["vision"]["status"] == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
