"""Render actual board-A RKNN YOLOv5s person detections onto search_feed (1080p/30fps).

Uses final_detections_yolo.json + actual 640x640 YOLO square-zoom inputs.
"""
import json
import subprocess
import sys
from pathlib import Path
import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render_real_videos as R

W, H = R.W, R.H
GREEN = R.COLORS["person"]


def caption(img, t, dets, elapsed_mean):
    R.panel(img, 0, 0, W, 72, color=(7, 14, 24), alpha=0.88)
    R.text(img, "SimFire  |  A-board RK3588 NPU  |  RKNN YOLOv5s  |  REAL video detection", (26, 46), 0.9, (232, 242, 250), 2)
    right = f"search_feed.mp4   t={t:5.2f}s"
    (tw, th), _ = cv2.getTextSize(right, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
    R.text(img, right, (W - tw - 28, 46), 0.8, (130, 235, 180), 2)
    R.panel(img, 0, H - 68, W, 68, color=(7, 14, 24), alpha=0.88)
    R.text(img, "COCO YOLOv5s  |  square zoom 192x192 -> 640x640 (3.3x)  |  5 fps sampled -> 30 fps playback", (26, H - 24), 0.60, (215, 225, 236), 1)
    stat = f"YOLO demo mean {elapsed_mean:.1f} ms  |  2D boxes only"
    (tw, th), _ = cv2.getTextSize(stat, cv2.FONT_HERSHEY_SIMPLEX, 0.62, 1)
    R.text(img, stat, (W - tw - 26, H - 24), 0.62, (245, 200, 130), 1)
    cv2.rectangle(img, (0, H - 6), (W, H), (25, 35, 45), -1)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg", required=True)
    args = ap.parse_args()
    root = HERE.parent
    rroot = root / "real_runs" / "search_feed"
    doc = json.loads((rroot / "final_detections_yolo.json").read_text(encoding="utf-8"))
    by_k = {fr["k"]: fr for fr in doc["frames"]}
    cap = cv2.VideoCapture(doc["source_video"])
    fps = cap.get(cv2.CAP_PROP_FPS)
    out = rroot / "search_feed_yolo_annotated.mp4"
    cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    i = 0
    cached_k = None
    zoom_input = None
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            k = min(99, i // 6)
            fr = by_k.get(k, {})
            dets = fr.get("detections", [])
            orig = frame.copy()
            if cached_k != k:
                cached_k = k
                zpath = rroot / "yolo_sq192_640" / f"frame_{k:04d}.png"
                zoom_input = cv2.imread(str(zpath))
                if zoom_input is None:
                    raise RuntimeError(f"missing zoom input {zpath}")
            # inset = exact 640x640 model input resized to 360x360
            ix, iy, ins = 1500, 160, 360
            zoom = cv2.resize(zoom_input, (ins, ins), interpolation=cv2.INTER_AREA)
            if dets:
                d = dets[0]
                zb = d["bbox_sq192_640_xyxy"]
                s = ins / 640.0
                zx1, zy1, zx2, zy2 = [int(round(v * s)) for v in zb]
                cv2.rectangle(zoom, (zx1, zy1), (zx2, zy2), (5, 8, 12), 8)
                cv2.rectangle(zoom, (zx1, zy1), (zx2, zy2), GREEN, 4)
                R.text(zoom, f"PERSON {d['score']:.2f}", (max(4, zx1 - 2), max(24, zy1 - 12)), 0.62, GREEN, 2)
                # connector in original frame coordinates
                x2 = int(d["bbox_xyxy"][2]); y1 = int(d["bbox_xyxy"][1])
                cv2.line(frame, (x2, y1), (ix, iy + 90), (10, 30, 20), 5, cv2.LINE_AA)
                cv2.line(frame, (x2, y1), (ix, iy + 90), GREEN, 2, cv2.LINE_AA)
            frame[iy:iy + ins, ix:ix + ins] = zoom
            cv2.rectangle(frame, (ix - 3, iy - 3), (ix + ins + 3, iy + ins + 3), (5, 8, 12), 7)
            cv2.rectangle(frame, (ix - 1, iy - 1), (ix + ins + 1, iy + ins + 1), GREEN, 3)
            R.panel(frame, ix, iy - 42, ins, 40, color=(8, 18, 16), alpha=0.93)
            if dets:
                R.text(frame, "YOLOv5s ZOOM  |  PERSON", (ix + 10, iy - 11), 0.72, GREEN, 2)
                R.draw_box(frame, dets[0]["bbox_xyxy"], "person", dets[0]["score"])
            else:
                R.text(frame, "YOLOv5s ZOOM  |  no detection", (ix + 10, iy - 11), 0.68, (210, 220, 230), 2)
            caption(frame, i / fps, dets, doc["elapsed_ms"]["mean"])
            if i == 480:
                cv2.imwrite(str(rroot / "result_preview_yolo.jpg"), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            proc.stdin.write(frame.tobytes())
            i += 1
    finally:
        cap.release()
        if proc.stdin:
            proc.stdin.close()
        rc = proc.wait()
    print(f"RENDER_YOLO_DONE frames={i} fps={fps} rc={rc} out={out} size={out.stat().st_size}")


if __name__ == "__main__":
    main()
