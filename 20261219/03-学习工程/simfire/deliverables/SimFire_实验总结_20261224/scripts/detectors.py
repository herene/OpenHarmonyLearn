"""Detector backends for the synthetic fire scene.

Backends:
  * oracle      : read ground-truth synthetic boxes (ONLY for validating geometry/UI plumbing;
                  it is NOT a perception result and is labelled is_ground_truth=True).
  * dino_http   : call the OHOS GroundingDINO-tiny-360p HTTP /detect service if available.
  * deepseek    : optional cloud VLM fallback; requires DEEPSEEK_API_KEY env var or
                  simfire/deepseek.local.key (ignored). Not primary/realtime path.
  * rknn_yolo   : invoke the vendor rknn_yolov5_demo on the board over HDC. COCO YOLOv5s
                  detects person only (no fire/smoke class); used as a partial NPU check.
"""
import os
import json
import base64
import time
import re
import math
import subprocess
import urllib.request
import urllib.error
import numpy as np
from PIL import Image


class DetectorUnavailable(RuntimeError):
    pass


SYNONYMS = {
    "fire": ["fire", "flames", "flame", "burning", "wildfire", "blaze"],
    "smoke": ["smoke", "smoke plume", "smoking"],
    "person": ["person", "people", "human", "man", "woman", "worker", "pedestrian"],
}


def normalize_label(text):
    if text is None:
        return None
    t = str(text).strip().lower().replace("_", " ").replace("-", " ")
    if not t:
        return None
    # GroundingDINO phrase strings can contain several queries separated by dots.
    parts = [p.strip() for p in re.split(r"[.;,]", t) if p.strip()]
    for p in parts:
        for cls, words in SYNONYMS.items():
            for w in words:
                if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", p):
                    return cls
    for cls, words in SYNONYMS.items():
        for w in words:
            if w in t:
                return cls
    return t


def oracle_detections(data_dir):
    with open(os.path.join(data_dir, "gt", "gt.json"), encoding="utf-8") as f:
        gt = json.load(f)
    frames = []
    for fr in gt["frames"]:
        dets = []
        for gid, obj in fr["objects"].items():
            # Flying sparks are part of the visual fire effect but are not a separate
            # target class and are intentionally excluded from the fire-body GT box.
            if gid == "fire_sparks" or obj.get("label") not in ("fire", "smoke", "person", "safety_cone"):
                continue
            dets.append({
                "label": obj["label"], "raw_label": obj["label"], "score": 1.0,
                "bbox_xyxy": obj["box_xyxy"], "source_id": gid,
            })
        frames.append({"frame": fr["frame"], "time_s": fr["time_s"], "detections": dets, "elapsed_ms": 0.0})
    return frames


def _parse_dino_response(payload, width, height):
    """Be liberal about field names because the course service's exact JSON may vary."""
    raw = payload.get("detections") or payload.get("results") or payload.get("boxes") or []
    out = []
    for i, d in enumerate(raw):
        if not isinstance(d, dict):
            continue
        box = None
        for k in ("bbox_xyxy", "bbox", "box_xyxy", "box", "xyxy", "bbox_pixel"):
            if k in d:
                box = d[k]
                break
        if box is None:
            for k in ("x1", "y1", "x2", "y2"):
                pass
            if all(k in d for k in ("x1", "y1", "x2", "y2")):
                box = [d["x1"], d["y1"], d["x2"], d["y2"]]
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        b = [float(v) for v in box]
        # If the service returned normalized 0..1, scale to pixels.
        if max(b) <= 1.5:
            b = [b[0] * width, b[1] * height, b[2] * width, b[3] * height]
        b = [max(0.0, min(float(width), b[0])), max(0.0, min(float(height), b[1])),
             max(0.0, min(float(width), b[2])), max(0.0, min(float(height), b[3]))]
        raw_label = None
        has_label_key = False
        for k in ("label", "phrase", "text", "class", "name", "query", "matched_text", "query_text"):
            if k in d:
                has_label_key = True
                if d.get(k) is not None:
                    raw_label = d.get(k); break
        # Important for OHOS engine output: it emits `label` on every detection,
        # sometimes as an empty string for low-quality boxes with no matched phrase.
        # Such boxes must NOT inherit the whole prompt (that turned empty-label
        # boxes into false 'fire' detections on real video).
        label = normalize_label(raw_label) if has_label_key else normalize_label(payload.get("prompt"))
        score = None
        for k in ("score", "confidence", "prob", "probability"):
            if d.get(k) is not None:
                score = float(d[k]); break
        if score is None:
            score = 0.0
        out.append({"label": label, "raw_label": raw_label, "score": round(score, 4), "bbox_xyxy": [round(v, 2) for v in b],
                    "query_id": d.get("query_id", d.get("queryId", i))})
    return out


def dino_http_detections(image_paths, url, prompt, threshold=0.30, timeout=20.0):
    """Call the board/course GroundingDINO service (POST /detect).

    The course documentation specifies JSON {image_base64, prompt, threshold} and
    returns {width,height,detections,prompt,elapsed_ms}; boxes are pixel xyxy.
    """
    if not url:
        raise DetectorUnavailable("SIMFIRE_DINO_URL not set")
    base = url.rstrip("/")
    if not base.endswith("/detect"):
        base = base + "/detect"
    out = []
    for i, ip in enumerate(image_paths):
        with open(ip, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        body = json.dumps({"image_base64": b64, "prompt": prompt, "threshold": float(threshold)}).encode("utf-8")
        req = urllib.request.Request(base, data=body, headers={"Content-Type": "application/json"}, method="POST")
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise DetectorUnavailable(f"GroundingDINO HTTP {e.code}: {e.read()[:300]!r}")
        except Exception as e:
            raise DetectorUnavailable(f"GroundingDINO request failed: {type(e).__name__}: {e}")
        ms = (time.time() - t0) * 1000.0
        with Image.open(ip) as im:
            W, H = im.size
        dets = _parse_dino_response(payload, W, H)
        out.append({"frame": i, "time_s": i / 2.0, "detections": dets,
                    "elapsed_ms": round(float(payload.get("elapsed_ms", ms)), 1),
                    "http_roundtrip_ms": round(ms, 1), "width": W, "height": H, "raw_payload": payload})
    return out


def deepseek_detections(image_paths, api_key, model="deepseek-flash", endpoint="https://api.deepseek.com/chat/completions", timeout=90.0):
    """Optional VLM-based detector via DeepSeek official OpenAI-compatible API.

    This is a cloud call (not NPU, not offline, not primary real-time). Prompt asks
    for strict JSON with normalized 0..1000 boxes. Model output boxes are generated,
    not trained detector boxes, and must be validated; no key is ever logged.
    """
    if not api_key:
        raise DetectorUnavailable("DEEPSEEK_API_KEY / simfire/deepseek.local.key is not configured")
    sys_prompt = (
        "You are a visual safety detector for a synthetic industrial room image. "
        "Identify only: fire (visible flames or burning material), smoke (visible smoke plume), "
        "person (human figure). Do not classify orange safety cones, floor markings, lights or red objects as fire. "
        "Return JSON only, no markdown. Schema: "
        '{"detections":[{"label":"fire|smoke|person","score":0.0-1.0,"bbox":[x1,y1,x2,y2]}]} '
        "where bbox coordinates are integer pixels normalized to a 0..1000 canvas (x right, y down), relative to the full image. "
        "Only include clearly visible instances; empty array if none. Do not explain."
    )
    out = []
    for i, ip in enumerate(image_paths):
        with Image.open(ip) as im:
            W, H = im.size
        with open(ip, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        data_url = "data:image/png;base64," + b64
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": [
                    {"type": "text", "text": "Detect fire, smoke, and person in this image. Return the JSON now."},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ]},
            ],
            "temperature": 0.0,
            "max_tokens": 500,
            "thinking": {"type": "disabled"},
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(endpoint, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key}, method="POST")
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", "ignore")[:300]
            raise DetectorUnavailable(f"DeepSeek HTTP {e.code}: {body_text}")
        except Exception as e:
            raise DetectorUnavailable(f"DeepSeek request failed: {type(e).__name__}: {e}")
        ms = (time.time() - t0) * 1000.0
        content = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        txt = content.strip()
        if txt.startswith("```"):
            txt = re.sub(r"^```(?:json)?\s*", "", txt)
            txt = re.sub(r"\s*```$", "", txt)
        try:
            parsed = json.loads(txt)
        except Exception:
            m = re.search(r"\{.*\}", txt, re.S)
            if not m:
                raise DetectorUnavailable(f"DeepSeek returned non-JSON content (len={len(txt)})")
            parsed = json.loads(m.group(0))
        dets = []
        for j, d in enumerate(parsed.get("detections", [])):
            label = normalize_label(d.get("label", d.get("class", "")))
            box = d.get("bbox") or d.get("bbox_xyxy") or d.get("box")
            if not label or not isinstance(box, (list, tuple)) or len(box) != 4:
                continue
            b = [float(v) for v in box]
            # Prompt defines a 0..1000 normalized canvas.
            b = [b[0] * W / 1000.0, b[1] * H / 1000.0, b[2] * W / 1000.0, b[3] * H / 1000.0]
            b = [max(0.0, min(float(W), b[0])), max(0.0, min(float(H), b[1])), max(0.0, min(float(W), b[2])), max(0.0, min(float(H), b[3]))]
            dets.append({"label": label, "raw_label": d.get("label"), "score": round(float(d.get("score", d.get("confidence", 0.0))), 4),
                         "bbox_xyxy": [round(v, 2) for v in b]})
        out.append({"frame": i, "time_s": i / 2.0, "detections": dets, "elapsed_ms": round(ms, 1),
                    "width": W, "height": H, "raw_payload": payload})
    return out


def _run(cmd, timeout=40):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "ignore")


def rknn_yolo_detections(image_paths, hdc="C:\\Users\\63558\\AppData\\Local\\OpenHarmony\\Sdk\\23\\toolchains\\hdc.exe", target="51010144473658414bb200498127ac00", timeout=40):
    """Run vendor /vendor/bin/rknn_yolov5_demo on the board for each frame.

    IMPORTANT: COCO YOLOv5s has only 80 COCO classes: 'person' is available,
    'fire'/'smoke' are NOT. It is a partial NPU sanity check, not a fire detector.
    """
    out = []
    remote_dir = "/data/local/tmp/simfire"
    rc, _ = _run([hdc, "-t", target, "shell", f"mkdir -p {remote_dir}"], timeout=15)
    if rc != 0:
        raise DetectorUnavailable("hdc mkdir failed")
    for i, ip in enumerate(image_paths):
        remote = f"{remote_dir}/frame_{i:03d}.png"
        rc, txt = _run([hdc, "-t", target, "file", "send", ip, remote], timeout=timeout)
        if rc != 0:
            raise DetectorUnavailable(f"hdc send failed: {txt[-200:]}")
        rc, txt = _run([hdc, "-t", target, "shell",
                        f"/vendor/bin/rknn_yolov5_demo /vendor/etc/models/yolov5s-640-640.rknn {remote}"], timeout=timeout)
        if rc != 0:
            raise DetectorUnavailable(f"rknn demo failed: {txt[-300:]}")
        dets = []
        avg_ms = None
        m = re.search(r"average run\s+([0-9.]+)\s+ms", txt)
        if m:
            avg_ms = float(m.group(1))
        for line in txt.splitlines():
            mm = re.search(r"^([A-Za-z_ ]+?) @ \((\d+) (\d+) (\d+) (\d+)\)\s+([0-9.]+)", line.strip())
            if mm:
                label = normalize_label(mm.group(1).strip())
                sc = float(mm.group(6))
                bbox = [float(mm.group(2)), float(mm.group(3)), float(mm.group(4)), float(mm.group(5))]
                # Keep only target classes (person) and modest threshold to avoid noise.
                if label in ("person", "fire", "smoke"):
                    dets.append({"label": label, "raw_label": mm.group(1).strip(), "score": round(sc, 4), "bbox_xyxy": bbox})
        out.append({"frame": i, "time_s": i / 2.0, "detections": dets, "elapsed_ms": None,
                    "rknn_avg_ms_50loops": avg_ms, "raw_log": txt})
    return out
