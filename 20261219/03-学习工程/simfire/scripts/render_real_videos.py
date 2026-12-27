"""Render real DINO detections onto the original 1080p video and highlight frames.

Run with miniconda python (cv2/numpy available); ffmpeg is passed explicitly.
Output: real_runs/<feed>/<feed>_annotated.mp4 and result_preview.jpg.
"""
import argparse
import json
import subprocess
from pathlib import Path
import cv2
import numpy as np

COLORS = {"fire": (30, 90, 255), "smoke": (225, 225, 225), "person": (70, 235, 100)}
DISPLAY = {"fire": "FIRE", "smoke": "SMOKE", "person": "PERSON"}
W, H = 1920, 1080


def panel(img, x, y, w, h, color=(12, 18, 28), alpha=0.80):
    overlay = img.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), color, -1)
    cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)


def text(img, s, org, scale=0.8, color=(240, 245, 250), thick=2, font=cv2.FONT_HERSHEY_SIMPLEX):
    cv2.putText(img, s, org, font, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, font, scale, color, thick, cv2.LINE_AA)


def draw_box(img, bbox, label, score, thick=4):
    color = COLORS.get(label, (200, 200, 200))
    x1, y1, x2, y2 = [int(round(v)) for v in bbox]
    x1 = max(0, min(W - 1, x1)); x2 = max(0, min(W - 1, x2))
    y1 = max(0, min(H - 1, y1)); y2 = max(0, min(H - 1, y2))
    cv2.rectangle(img, (x1, y1), (x2, y2), (5, 8, 12), thick + 4)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, thick)
    line = f"{DISPLAY.get(label, label.upper())}  {score:.2f}"
    fs = 0.95 if label != "smoke" else 0.9
    (tw, th), _ = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, fs, 2)
    ly = y1 - 12
    if ly - th - 12 < 74:
        ly = y2 + th + 16
    lx = max(6, min(W - tw - 24, x1))
    cv2.rectangle(img, (lx - 3, ly - th - 11), (lx + tw + 12, ly + 10), color, -1)
    cv2.putText(img, line, (lx + 4, ly), cv2.FONT_HERSHEY_SIMPLEX, fs, (8, 12, 18), 2, cv2.LINE_AA)


def draw_inset(img, orig, bbox):
    """Magnifier: crop around the tiny person and enlarge into a 360x360 inset."""
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1
    side = int(max(96, min(520, 3.2 * max(bw, bh))))
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    sx1 = int(round(max(0, min(W - side, cx - side / 2.0))))
    sy1 = int(round(max(0, min(H - side, cy - side / 2.0))))
    sx2, sy2 = sx1 + side, sy1 + side
    crop = orig[sy1:sy2, sx1:sx2]
    size = 360
    zoom = cv2.resize(crop, (size, size), interpolation=cv2.INTER_CUBIC)
    scale = size / float(side)
    zx1 = int(round((x1 - sx1) * scale)); zy1 = int(round((y1 - sy1) * scale))
    zx2 = int(round((x2 - sx1) * scale)); zy2 = int(round((y2 - sy1) * scale))
    cv2.rectangle(zoom, (zx1, zy1), (zx2, zy2), (5, 8, 12), 8)
    cv2.rectangle(zoom, (zx1, zy1), (zx2, zy2), COLORS["person"], 4)
    ix, iy = 1500, 160
    img[iy:iy + size, ix:ix + size] = zoom
    cv2.rectangle(img, (ix - 3, iy - 3), (ix + size + 3, iy + size + 3), (5, 8, 12), 7)
    cv2.rectangle(img, (ix - 1, iy - 1), (ix + size + 1, iy + size + 1), COLORS["person"], 3)
    panel(img, ix, iy - 42, size, 40, color=(8, 18, 16), alpha=0.93)
    text(img, f"PERSON ZOOM  x{scale:.1f}", (ix + 10, iy - 11), 0.78, COLORS["person"], 2)
    # connector from the full-frame box toward the magnifier
    cv2.line(img, (int(x2), int(y1)), (ix, iy + 80), (10, 30, 20), 5, cv2.LINE_AA)
    cv2.line(img, (int(x2), int(y1)), (ix, iy + 80), COLORS["person"], 2, cv2.LINE_AA)


def draw_caption(img, feed, t, dets, model):
    panel(img, 0, 0, W, 72, color=(7, 14, 24), alpha=0.88)
    text(img, "SimFire  |  D-board XH2A NPU  |  GroundingDINO-tiny-360p  |  REAL video detection", (26, 46), 0.9, (232, 242, 250), 2)
    label_right = f"{feed}.mp4   t={t:5.2f}s"
    (tw, th), _ = cv2.getTextSize(label_right, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
    text(img, label_right, (W - tw - 28, 46), 0.8, (130, 235, 180), 2)
    panel(img, 0, H - 68, W, 68, color=(7, 14, 24), alpha=0.88)
    if feed == "search_feed":
        desc = "PROMPT person.  |  center zoom 640x360  |  IoU tracking  |  5 fps sampled -> 30 fps playback"
    else:
        desc = "PROMPT fire. thick smoke.  |  full-frame DINO input 640x360  |  5 fps sampled -> 30 fps playback"
    text(img, desc, (26, H - 24), 0.60, (215, 225, 236), 1)
    stat = f"DINO mean {model['mean']:.1f} ms  |  2D boxes only"
    (tw, th), _ = cv2.getTextSize(stat, cv2.FONT_HERSHEY_SIMPLEX, 0.62, 1)
    text(img, stat, (W - tw - 26, H - 24), 0.62, (245, 200, 130), 1)
    # progress bar
    cv2.rectangle(img, (0, H - 6), (W, H), (25, 35, 45), -1)


def render(feed, root, ffmpeg):
    rroot = root / "real_runs" / feed
    doc = json.loads((rroot / "final_detections.json").read_text(encoding="utf-8"))
    by_k = {fr["k"]: fr for fr in doc["frames"]}
    n_samples = doc["media_info"]["sample_count"]
    cap = cv2.VideoCapture(doc["source_video"])
    fps = cap.get(cv2.CAP_PROP_FPS); n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if (w, h) != (W, H):
        raise RuntimeError(f"unexpected source size {w}x{h}")
    out = rroot / f"{feed}_annotated.mp4"
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    preview_frames = {"search_feed": 480, "fire_feed": 300}
    prev_idx = preview_frames[feed]
    i = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            # sample frames were taken every 6 source frames (30fps -> 5fps)
            k = min(n_samples - 1, i // 6)
            fr = by_k.get(k, {})
            dets = fr.get("detections", [])
            orig = frame.copy()
            if feed == "search_feed":
                # base search crop always visible as small inset to show the search area, even before detection
                if dets:
                    draw_inset(frame, orig, dets[0]["bbox_xyxy"])
                else:
                    # show unannotated center zoom with a "searching" label
                    crop = orig[360:720, 640:1280]
                    zoom = cv2.resize(crop, (360, 360), interpolation=cv2.INTER_CUBIC)
                    ix, iy = 1500, 160
                    frame[iy:iy + 360, ix:ix + 360] = zoom
                    cv2.rectangle(frame, (ix - 1, iy - 1), (ix + 360, iy + 360), (90, 110, 120), 3)
                    panel(frame, ix, iy - 42, 360, 40, color=(8, 18, 16), alpha=0.93)
                    text(frame, "SEARCH ZOOM  |  scanning...", (ix + 10, iy - 11), 0.70, (210, 220, 230), 2)
            # draw smoke first, then fire/person so the object of interest stays on top
            order = {"smoke": 0, "fire": 1, "person": 2}
            for d in sorted(dets, key=lambda d: order.get(d["label"], 9)):
                draw_box(frame, d["bbox_xyxy"], d["label"], d["score"])
            draw_caption(frame, feed, i / fps, dets, doc["model_elapsed_ms"])
            if i == prev_idx:
                cv2.imwrite(str(rroot / "result_preview.jpg"), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            proc.stdin.write(frame.tobytes())
            i += 1
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
        rc = proc.wait()
    print(f"RENDER_DONE {feed} frames={i} fps={fps} out={out} rc={rc} size={out.stat().st_size}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--ffmpeg", required=True)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    root = Path(args.root)
    feeds = [args.only] if args.only else ["fire_feed", "search_feed"]
    for feed in feeds:
        render(feed, root, args.ffmpeg)


if __name__ == "__main__":
    main()
