"""Run the actual board-A RKNN YOLOv5s demo on search_feed sq192 center crops.

Input per sampled frame: original 1080p square crop (960,540) +/-96px -> resized640x640.
YOLO returns boxes in640x640 space; mapped back to original 1920x1080 by:
  orig = center_origin + box * (192/640)
Saves raw and final detection JSONs. Run with bundled python (numpy/Pillow).
"""
import os
import sys
import json
import time
import statistics
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detectors
ROOT = HERE.parent
RROOT = ROOT / "real_runs" / "search_feed"
TARGET = "10.77.0.11:8710"
SIDE = 192
ORIGIN = (960 - SIDE // 2, 540 - SIDE // 2)  # (864,444)
SCALE = SIDE / 640.0


def main():
    meta = json.loads((RROOT / "samples.json").read_text(encoding="utf-8"))
    paths = [str(RROOT / "yolo_sq192_640" / f"frame_{k:04d}.png") for k in range(100)]
    t0 = time.time()
    raw = detectors.rknn_yolo_detections(paths, target=TARGET)
    print("YOLO_SEARCH_DONE requests", len(raw), "seconds", round(time.time() - t0, 1), flush=True)
    raw_doc = {"target": TARGET, "model": "vendor rknn_yolov5_demo / yolov5s-640-640.rknn (COCO)", "input": "square crop 192x192 at original(864,444)-(1056,636), resized640x640", "frames": raw}
    (RROOT / "raw_yolo_sq192.json").write_text(json.dumps(raw_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    frames = []
    for k, o in enumerate(raw):
        dets = []
        for d in o.get("detections", []):
            if d.get("label") != "person":
                continue
            b = d["bbox_xyxy"]
            mapped = [round(ORIGIN[i % 2] + float(v) * SCALE, 2) for i, v in enumerate(b)]
            dets.append({"label": "person", "raw_label": d.get("raw_label", "person"), "score": round(float(d["score"]), 4),
                         "bbox_xyxy": mapped, "bbox_sq192_640_xyxy": [round(float(v), 1) for v in b]})
        frames.append({"k": k, "time_s": meta["samples"][k]["time_s"], "source_frame": meta["samples"][k]["source_frame"],
                       "rknn_avg_ms_50loops": o.get("rknn_avg_ms_50loops"), "detections": dets})
    vals = [(fr["k"], fr["time_s"], fr["detections"][0]["score"]) for fr in frames if fr["detections"]]
    ms = [fr["rknn_avg_ms_50loops"] for fr in frames if fr.get("rknn_avg_ms_50loops") is not None]
    if vals:
        events = [{"event_id": "person-yolo-1", "label": "person", "detected_frames": len(vals), "total_samples": len(frames),
                   "first_time_s": vals[0][1], "last_time_s": vals[-1][1],
                   "mean_conf": round(statistics.mean(v[2] for v in vals), 3),
                   "min_conf": round(min(v[2] for v in vals), 3), "max_conf": round(max(v[2] for v in vals), 3)}]
    else:
        events = []
    # continuity summary (missing sample k in detection range)
    have = {k for k, _, _ in vals}
    if vals:
        missing = [k for k in range(vals[0][0], vals[-1][0] + 1) if k not in have]
    else:
        missing = []
    doc = {"feed": "search_feed", "source_video": meta["source"],
           "media_info": {"width": meta["width"], "height": meta["height"], "fps": meta["fps"], "duration_s": meta["duration_s"],
                          "sample_fps": meta["sample_fps"], "sample_count": meta["sample_count"]},
           "model": {"name": "RKNN YOLOv5s (vendor built-in COCO model)", "provider": "rknn_yolov5_demo", "board": "A board 10.77.0.11:8710 (RK3588 NPU)",
                     "device": "RK3588 built-in NPU (not XH2)", "prompt": None, "classes": "COCO80; only person retained",
                     "input": "square center zoom 192x192 at original (864,444)-(1056,636), resized640x640 (person ~3.33x larger than full-frame)",
                     "threshold": "demo's built-in thresholds; returned boxes retained (no extra custom score filter)",
                     "selection": "actual rknn_yolov5_demo detections on each sampled frame; mapped back to 1920x1080",
                     "note": "First checked full-frame and 96/128/192/256/320/384 square crops on samples; 192px square crop detected person earliest (sample k50 / t10s), so used for full search video."},
           "coordinate_system": "2D pixel xyxy in original1920x1080 frame only; no camera calibration/depth -> no 3D/map/WGS84.",
           "frames": frames, "events": events, "missing_k_between_first_last": missing,
           "elapsed_ms": {"stat": "rknn_yolo_demo's own 50-loop average per image (includes model run only; excludes startup/image load/HDC)",
                          "mean": round(statistics.mean(ms), 2) if ms else None,
                          "min": round(min(ms), 2) if ms else None, "max": round(max(ms), 2) if ms else None}}
    (RROOT / "final_detections_yolo.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("YOLO_FINAL events", json.dumps(events, ensure_ascii=False))
    print("YOLO_FINAL ms mean", doc["elapsed_ms"]["mean"], "missing", missing)


if __name__ == "__main__":
    main()
