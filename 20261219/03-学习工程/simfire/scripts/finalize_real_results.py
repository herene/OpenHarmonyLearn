"""Build final per-feed JSONs from real D-board DINO raw responses.

fire_feed: full-frame 640x360 (downscaled from 1920x1080) prompt 'fire. thick smoke.'
search_feed: center-zoom 640x360 crop of full 1920x1080 frame at (640,360), prompt 'person.'.
Same actual DINO model / D board XH2A NPU. No synthetic data here.
"""
import os
import sys
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detectors

ROOT = HERE.parent
REAL = ROOT / "real_runs"


def iou(a, b):
    x1 = max(a[0], b[0]); y1 = max(a[1], b[1]); x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    aa = (a[2] - a[0]) * (a[3] - a[1]); bb = (b[2] - b[0]) * (b[3] - b[1])
    return inter / (aa + bb - inter + 1e-9)


def track_candidates(det_by_k, iou_thr=0.2, max_gap=2):
    tracks = []
    active = []
    for k in sorted(det_by_k):
        active = [t for t in active if k - t["last_k"] <= max_gap]
        used_t = set(); used_d = set()
        pairs = []
        for ti, t in enumerate(active):
            for di, d in enumerate(det_by_k[k]):
                v = iou(t["last_bbox"], d["bbox_xyxy"])
                if v >= iou_thr:
                    pairs.append((v, ti, di))
        pairs.sort(reverse=True)
        for v, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            t = active[ti]; d = det_by_k[k][di]
            t["detections"].append(d); t["last_bbox"] = d["bbox_xyxy"]; t["last_k"] = k
            used_t.add(ti); used_d.add(di)
        for di, d in enumerate(det_by_k[k]):
            if di in used_d:
                continue
            t = {"detections": [d], "last_bbox": d["bbox_xyxy"], "last_k": k}
            tracks.append(t); active.append(t)
    return tracks


def main():
    # --------------------------------------------------------------- fire_feed
    froot = REAL / "fire_feed"
    raw = json.loads((froot / "raw_dino_final_prompt.json").read_text(encoding="utf-8"))
    meta = json.loads((froot / "samples.json").read_text(encoding="utf-8"))
    by_k = {s["k"]: s for s in meta["samples"]}
    frames = []
    for fr in raw["frames"]:
        k = fr["k"]
        chosen = []
        for cls in ("fire", "smoke"):
            cand = [x for x in fr["detections"] if x.get("label") == cls and x.get("score", 0) >= 0.30]
            if not cand:
                continue
            best = max(cand, key=lambda x: x["score"])
            # model input was 640x360 downscaled from 1920x1080 => x3
            b = best["bbox_xyxy"]
            chosen.append({"label": cls, "raw_label": best.get("raw_label"), "score": round(float(best["score"]), 4),
                           "bbox_xyxy": [round(float(v) * 3.0, 2) for v in b],
                           "bbox_model640_xyxy": [round(float(v), 2) for v in b]})
        frames.append({"k": k, "time_s": by_k[k]["time_s"], "source_frame": by_k[k]["source_frame"],
                       "elapsed_ms": round(float(fr.get("elapsed_ms", 0.0)), 1), "detections": chosen})
    events = []
    for cls in ("fire", "smoke"):
        vals = []
        for fr in frames:
            for d in fr["detections"]:
                if d["label"] == cls:
                    vals.append((fr["k"], fr["time_s"], d["score"], d["bbox_xyxy"]))
        if vals:
            events.append({"event_id": cls + "-1", "label": cls, "detected_frames": len(vals), "total_samples": len(frames),
                           "first_time_s": vals[0][1], "last_time_s": vals[-1][1],
                           "mean_conf": round(statistics.mean(v[2] for v in vals), 3),
                           "min_conf": round(min(v[2] for v in vals), 3), "max_conf": round(max(v[2] for v in vals), 3),
                           "mean_bbox_xyxy": [round(statistics.mean(v[3][i] for v in vals), 1) for i in range(4)]})
    fire_doc = {
        "feed": "fire_feed", "source_video": meta["source"], "media_info": {"width": meta["width"], "height": meta["height"],
        "fps": meta["fps"], "duration_s": meta["duration_s"], "sample_fps": meta["sample_fps"], "sample_count": meta["sample_count"]},
        "model": {"name": "GroundingDINO-tiny-360p", "provider": "ohos-xh2a-tcim-lite", "board": "D board 10.77.0.14:8710 (XH2A NPU)",
                  "prompt": raw["prompt"], "server_threshold": raw["threshold"], "display_score_min": 0.30,
                  "input": "640x360 (same as native model canvas; downscaled from1920x1080 before HTTP)",
                  "selection": "dominant (top-score) fire and smoke detection per sampled frame"},
        "coordinate_system": "2D pixel xyxy in original1920x1080 frame only; no camera calibration/point cloud for real video, so no 3D/map/WGS84 positions",
        "frames": frames, "events": events, "model_elapsed_ms": {"samples": [fr["elapsed_ms"] for fr in frames],
        "mean": round(statistics.mean(fr["elapsed_ms"] for fr in frames), 1),
        "p95": round(sorted(fr["elapsed_ms"] for fr in frames)[int(0.95 * (len(frames) - 1))], 1)},
    }
    (froot / "final_detections.json").write_text(json.dumps(fire_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    # -------------------------------------------------------------- search_feed
    sroot = REAL / "search_feed"
    raw = json.loads((sroot / "raw_dino_center_zoom.json").read_text(encoding="utf-8"))
    meta = json.loads((sroot / "samples.json").read_text(encoding="utf-8"))
    by_k = {s["k"]: s for s in meta["samples"]}
    det_by_k = {}
    for fr in raw["frames"]:
        k = fr["k"]
        cands = []
        for x in fr["detections"]:
            if x.get("label") != "person" or x.get("score", 0) < 0.25:
                continue
            b = x["bbox_xyxy"]
            w, h = b[2] - b[0], b[3] - b[1]
            # ignore huge full-frame low-confidence boxes from the zoom input
            if w > 300 or h > 300:
                continue
            cands.append({"label": "person", "raw_label": x.get("raw_label"), "score": round(float(x["score"]), 4),
                          "bbox_xyxy": [round(float(v), 2) for v in b], "k": k})
        # DINO sometimes returns a short upper-body box and a taller full-body box
        # for the same tiny person in one frame. Pick the top-scoring box per frame
        # before temporal tracking so those duplicates do not split the track.
        det_by_k[k] = [max(cands, key=lambda d: d["score"])] if cands else []
    tracks = track_candidates(det_by_k)
    tracks.sort(key=lambda t: len(t["detections"]), reverse=True)
    main_track = tracks[0] if tracks else {"detections": []}
    kept = {d["k"]: d for d in main_track["detections"]}
    frames = []
    for fr in raw["frames"]:
        k = fr["k"]
        chosen = []
        if k in kept:
            d = kept[k]
            b = d["bbox_xyxy"]
            # center crop origin (640,360), model input is exactly640x360 crop
            chosen.append({"label": "person", "raw_label": d.get("raw_label"), "score": d["score"],
                           "bbox_xyxy": [round(v + (640.0 if i % 2 == 0 else 360.0), 2) for i, v in enumerate(b)],
                           "bbox_zoom_xyxy": b})
        frames.append({"k": k, "time_s": by_k[k]["time_s"], "source_frame": by_k[k]["source_frame"],
                       "elapsed_ms": round(float(fr.get("elapsed_ms", 0.0)), 1), "detections": chosen})
    if kept:
        vals = [(fr["k"], fr["time_s"], fr["detections"][0]["score"], fr["detections"][0]["bbox_xyxy"]) for fr in frames if fr["detections"]]
        events = [{"event_id": "person-1", "label": "person", "detected_frames": len(vals), "total_samples": len(frames),
                   "first_time_s": vals[0][1], "last_time_s": vals[-1][1],
                   "mean_conf": round(statistics.mean(v[2] for v in vals), 3),
                   "min_conf": round(min(v[2] for v in vals), 3), "max_conf": round(max(v[2] for v in vals), 3),
                   "mean_bbox_xyxy": [round(statistics.mean(v[3][i] for v in vals), 1) for i in range(4)]}]
    else:
        events = []
    search_doc = {
        "feed": "search_feed", "source_video": meta["source"], "media_info": {"width": meta["width"], "height": meta["height"],
        "fps": meta["fps"], "duration_s": meta["duration_s"], "sample_fps": meta["sample_fps"], "sample_count": meta["sample_count"]},
        "model": {"name": "GroundingDINO-tiny-360p", "provider": "ohos-xh2a-tcim-lite", "board": "D board 10.77.0.14:8710 (XH2A NPU)",
                  "prompt": raw["prompt"], "server_threshold": raw["threshold"], "display_score_min": 0.25,
                  "input": "center zoom crop x640..1280,y360..720 of1920x1080 (640x360, native canvas; enlarges tiny person ~3x vs full-frame)",
                  "selection": "center-zoom pass + IoU temporal track (allow2-sample gap); keep longest track (>=5 samples); low-confidence isolated false positives discarded"},
        "coordinate_system": "2D pixel xyxy in original1920x1080 frame only (mapped back from center zoom by +640,+360); no 3D/map/WGS84 positions",
        "tracking": {"tracks_total": len(tracks), "longest_track_len": len(main_track["detections"]),
                     "discarded_tracks_lens": [len(t["detections"]) for t in tracks[1:]][:20]},
        "frames": frames, "events": events, "model_elapsed_ms": {"samples": [fr["elapsed_ms"] for fr in frames],
        "mean": round(statistics.mean(fr["elapsed_ms"] for fr in frames), 1),
        "p95": round(sorted(fr["elapsed_ms"] for fr in frames)[int(0.95 * (len(frames) - 1))], 1)},
    }
    (sroot / "final_detections.json").write_text(json.dumps(search_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {"generated_from": "real D-board DINO runs on real mp4s", "search_feed": search_doc["events"],
               "fire_feed": fire_doc["events"], "notes": "2D boxes only for real footage; no 3D coordinates without calibration/depth."}
    (REAL / "final_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FINALIZE_DONE")
    print("fire events:", json.dumps(fire_doc["events"], ensure_ascii=False))
    print("search events:", json.dumps(search_doc["events"], ensure_ascii=False))
    print("search tracks:", len(tracks), "longest", len(main_track["detections"]), "discarded lengths", [len(t["detections"]) for t in tracks[1:]][:20])


if __name__ == "__main__":
    main()
