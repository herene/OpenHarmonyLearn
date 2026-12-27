"""End-to-end synthetic fire-safety pipeline.

Stages:
  1) detector backend -> 2D boxes per frame (oracle / GroundingDINO HTTP / optional DeepSeek / RKNN partial)
  2) NMS + track association
  3) 2D detection + LiDAR-like scan -> map XYZ + virtual WGS84
  4) outputs: detections, events, metrics, overlays, annotated GIF, map view.

The default `oracle` backend uses synthetic GT boxes. It validates the geometry and
output plumbing, NOT a perception model. Use `--backend dino_http --dino-url ...`
when the board's GroundingDINO /detect service is available.
"""
import os
import sys
import json
import argparse
import math
import statistics
from collections import defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import scene_spec as S
import detectors
import geometry
import visualize

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
DEFAULT_OUT = os.path.join(ROOT, "outputs")
TARGET_LABELS = ("fire", "smoke", "person")


def load_api_key():
    key = os.environ.get("DEEPSEEK_API_KEY") or ""
    p = os.path.join(ROOT, "deepseek.local.key")
    if not key and os.path.exists(p):
        key = open(p, encoding="utf-8").read().strip()
    return key


def iou(a, b):
    return geometry.iou(a, b)


def track_detections(processed_frames):
    """Simple class-wise IoU tracker. Adds track_id to detections in place."""
    tracks = []
    next_id = 1
    active = []
    for fr in processed_frames:
        i = fr["frame"]
        # Forget stale tracks.
        active = [t for t in active if i - t["last_frame"] <= 2]
        used_active = set()
        dets = sorted([d for d in fr["detections"] if d["label"] in TARGET_LABELS], key=lambda d: d.get("score", 0), reverse=True)
        for det in dets:
            best = None; best_iou = 0.0
            for t in active:
                if t["label"] != det["label"] or id(t) in used_active:
                    continue
                v = iou(t["last_bbox"], det["bbox_xyxy"])
                if v > best_iou:
                    best_iou = v; best = t
            if best is not None and best_iou >= 0.20:
                best["detections"].append(det)
                best["last_bbox"] = det["bbox_xyxy"]
                best["last_frame"] = i
                det["track_id"] = best["id"]
                used_active.add(id(best))
            else:
                t = {"id": next_id, "label": det["label"], "detections": [det], "last_bbox": det["bbox_xyxy"], "last_frame": i}
                next_id += 1
                det["track_id"] = t["id"]
                tracks.append(t); active.append(t)
            det["frame"] = i
    return tracks


def evaluate(processed_frames, gt):
    """Box match and coordinate error against synthetic GT."""
    tp = defaultdict(int); fp = defaultdict(int); fn = defaultdict(int)
    coord_errors = defaultdict(list)
    per_frame = []
    for fr in processed_frames:
        i = fr["frame"]
        gt_objs = gt["frames"][i]["objects"]
        gts = []
        for gid, o in gt_objs.items():
            if o["label"] in TARGET_LABELS:
                gts.append({"gid": gid, "label": o["label"], "bbox_xyxy": o["box_xyxy"],
                            "target": o.get("target_map_xyz_ground")})
        dets = [d for d in fr["detections"] if d["label"] in TARGET_LABELS]
        used_d = set(); matched_gt = set()
        # Greedy best IoU matches, per label.
        for gi, g in enumerate(gts):
            best = None; best_iou = 0.0
            for di, d in enumerate(dets):
                if di in used_d or d["label"] != g["label"]:
                    continue
                v = iou(g["bbox_xyxy"], d["bbox_xyxy"])
                if v > best_iou:
                    best_iou = v; best = di
            if best is not None and best_iou >= 0.5:
                used_d.add(best); matched_gt.add(gi); tp[g["label"]] += 1
                d = dets[best]
                if g["target"] is not None and d.get("map_xyz") is not None:
                    ex = math.hypot(d["map_xyz"][0] - g["target"][0], d["map_xyz"][1] - g["target"][1])
                    coord_errors[g["label"]].append({"frame": i, "error_xy_m": round(ex, 4), "source": d.get("position_source")})
        for di, d in enumerate(dets):
            if di not in used_d:
                fp[d["label"]] += 1
        for gi, g in enumerate(gts):
            if gi not in matched_gt:
                fn[g["label"]] += 1
        per_frame.append({"frame": i, "tp": dict(tp), "fp": dict(fp), "fn": dict(fn)})
    labels = sorted(set(list(tp.keys()) + list(fp.keys()) + list(fn.keys())))
    per_label = {}
    for lab in labels:
        p = tp[lab] / max(1, tp[lab] + fp[lab]); r = tp[lab] / max(1, tp[lab] + fn[lab])
        errs = [e["error_xy_m"] for e in coord_errors[lab]]
        per_label[lab] = {"tp": tp[lab], "fp": fp[lab], "fn": fn[lab], "precision": round(p, 3), "recall": round(r, 3),
                          "coord_n": len(errs), "mean_xy_error_m": round(float(np.mean(errs)), 4) if errs else None,
                          "max_xy_error_m": round(float(np.max(errs)), 4) if errs else None,
                          "median_xy_error_m": round(float(np.median(errs)), 4) if errs else None}
    return {"per_label": per_label, "coord_errors": coord_errors}


def event_from_track(t, anchor, event_id):
    dets = t["detections"]
    positions = [d["map_xyz"] for d in dets if d.get("map_xyz") is not None]
    map_xyz = None; geo = None
    if positions:
        a = np.array(positions, dtype=float)
        m = a.mean(axis=0)
        map_xyz = [float(m[0]), float(m[1]), float(m[2])]
        geo = geometry.map_to_geo(map_xyz, anchor)
    sources = [d.get("position_source", "") for d in dets]
    src = max(set(sources), key=sources.count) if sources else "unknown"
    meanscore = float(np.mean([d.get("score", 0.0) for d in dets])) if dets else 0.0
    pts = [d.get("point_count", 0) for d in dets if d.get("point_count")]
    frames = [d["frame"] for d in dets]
    ev = {
        "event_id": event_id,
        "track_id": t["id"],
        "label": t["label"],
        "first_frame": min(frames), "last_frame": max(frames),
        "first_time_s": round(min(frames) / S.FPS, 2), "last_time_s": round(max(frames) / S.FPS, 2),
        "duration_s": round((max(frames) - min(frames)) / S.FPS, 2),
        "detection_count": len(dets),
        "mean_conf": round(meanscore, 3), "max_conf": round(max([d.get("score", 0.0) for d in dets] + [0.0]), 3),
        "map_xyz": map_xyz,
        "geo": geo,
        "position_source": src,
        "mean_point_count": round(float(np.mean(pts)), 1) if pts else 0,
        "localization_quality": max(set([d.get("localization_quality", "unknown") for d in dets]), key=[d.get("localization_quality", "unknown") for d in dets].count),
        "frames": frames,
    }
    if t["label"] == "smoke":
        ev["position_source"] = "no_direct_lidar_surface_for_smoke"
        ev["localization_quality"] = "unlocalized"
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="oracle", choices=["oracle", "dino_http", "deepseek", "rknn_yolo"])
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--frames", default=None)
    ap.add_argument("--prompt", default="fire. flames. smoke. person.")
    ap.add_argument("--threshold", type=float, default=0.30)
    ap.add_argument("--dino-url", default=os.environ.get("SIMFIRE_DINO_URL", ""))
    ap.add_argument("--deepseek-model", default=os.environ.get("SIMFIRE_DEEPSEEK_MODEL", "deepseek-flash"))
    ap.add_argument("--hdc", default=r"C:\Users\63558\AppData\Local\OpenHarmony\Sdk\23\toolchains\hdc.exe")
    ap.add_argument("--target", default=os.environ.get("SIMFIRE_HDC_TARGET", "51010144473658414bb200498127ac00"))
    ap.add_argument("--min-event-frames", type=int, default=1)
    ap.add_argument("--flame-pixel-filter", action="store_true",
                    help="Optional synthetic-scene guard: reject 'fire' boxes without a bright yellow/white flame core. Tune/remove for real imagery.")
    ap.add_argument("--flame-pixel-fraction", type=float, default=0.43,
                    help="Minimum fraction of pixels in a fire bbox with R>0.8 and G>0.45 when --flame-pixel-filter is enabled.")
    ap.add_argument("--title", default="")
    args = ap.parse_args()
    data = os.path.abspath(args.data); out = os.path.abspath(args.out)
    os.makedirs(os.path.join(out, "overlays"), exist_ok=True)
    with open(os.path.join(data, "gt", "camera.json"), encoding="utf-8") as f:
        cam_data = json.load(f)
    with open(os.path.join(data, "gt", "gt.json"), encoding="utf-8") as f:
        gt = json.load(f)
    with open(os.path.join(data, "map", "map_meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    K = cam_data["intrinsics"]; pose = cam_data["pose"]; C = np.array(pose["location"], float); R = np.array(pose["R_world_from_camera"], float)
    all_frames = list(range(gt["frame_count"]))
    if args.frames:
        all_frames = [int(x) for x in args.frames.split(",")]
    frame_paths = [os.path.join(data, "frames", f"frame_{i:03d}.png") for i in all_frames]

    # ------------------------------------------------------------------ backend
    backend_info = {}
    raw_frames = None
    if args.backend == "oracle":
        raw_frames = detectors.oracle_detections(data)
        raw_frames = [raw_frames[i] for i in all_frames]
        backend_info = {"name": "oracle_ground_truth", "is_ground_truth": True,
                        "description": "Uses synthetic scene GT boxes; validates geometry/output only, NOT a model."}
    elif args.backend == "dino_http":
        try:
            raw_frames = detectors.dino_http_detections(frame_paths, args.dino_url, args.prompt, args.threshold)
        except detectors.DetectorUnavailable as e:
            backend_info = {"name": "dino_http", "available": False, "error": str(e)}
            print("DETECTOR_UNAVAILABLE", e, flush=True)
            with open(os.path.join(out, "pipeline_error.json"), "w", encoding="utf-8") as f:
                json.dump({"backend": "dino_http", "error": str(e), "hint": "Start GroundingDINO OHOS service and pass --dino-url http://127.0.0.1:18083"}, f, ensure_ascii=False, indent=2)
            raise SystemExit(2)
        backend_info = {"name": "dino_http", "available": True, "url": args.dino_url, "prompt": args.prompt, "threshold": args.threshold,
                        "provider": (raw_frames[0].get("raw_payload", {}).get("provider") if raw_frames else None),
                        "board": (raw_frames[0].get("raw_payload", {}).get("board") if raw_frames else None),
                        "description": "GroundingDINO-tiny-360p via HTTP /detect; provider reported by service (OHOS XH2A/tcim_lite)."}
    elif args.backend == "deepseek":
        key = load_api_key()
        try:
            raw_frames = detectors.deepseek_detections(frame_paths, key, model=args.deepseek_model)
        except detectors.DetectorUnavailable as e:
            backend_info = {"name": "deepseek", "available": False, "error": str(e)}
            print("DETECTOR_UNAVAILABLE", e, flush=True)
            with open(os.path.join(out, "pipeline_error.json"), "w", encoding="utf-8") as f:
                json.dump({"backend": "deepseek", "error": str(e), "hint": "Set DEEPSEEK_API_KEY env or place ignored simfire/deepseek.local.key"}, f, ensure_ascii=False, indent=2)
            raise SystemExit(3)
        backend_info = {"name": "deepseek", "available": True, "model": args.deepseek_model, "description": "Optional cloud VLM fallback; generated boxes, not trained detector, not realtime/NPU."}
    elif args.backend == "rknn_yolo":
        try:
            raw_frames = detectors.rknn_yolo_detections(frame_paths, hdc=args.hdc, target=args.target)
        except detectors.DetectorUnavailable as e:
            with open(os.path.join(out, "pipeline_error.json"), "w", encoding="utf-8") as f:
                json.dump({"backend": "rknn_yolo", "error": str(e)}, f, ensure_ascii=False, indent=2)
            raise SystemExit(4)
        backend_info = {"name": "rknn_yolo", "available": True, "description": "Vendor RKNN YOLOv5s on RK3588 NPU; COCO person only, NO fire/smoke class.", "partial": True}
    backend_info["frame_indices"] = all_frames
    if args.flame_pixel_filter:
        backend_info["post_filter"] = {"name": "bright_flame_core_pixel_fraction", "min_fraction": args.flame_pixel_fraction,
                                       "note": "Synthetic-scene post-filter to reject orange cone decoys mistaken for fire by DINO; retune for real data."}

    # ----------------------------------------------------------- fuse each frame
    processed = []
    from PIL import Image as _PILImage
    for k, rf in enumerate(raw_frames):
        fi = all_frames[k]
        scan_path = os.path.join(data, "scans", f"scan_{fi:03d}.npz")
        scan_xyz = np.load(scan_path)["xyz"].astype(np.float64)
        raw = rf.get("detections", [])
        # normalize labels + normalize bounding boxes to list floats
        dets = []
        for d in raw:
            lab = detectors.normalize_label(d.get("label", d.get("raw_label")))
            if lab not in TARGET_LABELS:
                continue
            b = [float(x) for x in d["bbox_xyxy"]]
            if not (b[2] > b[0] and b[3] > b[1]):
                continue
            dets.append({"label": lab, "score": float(d.get("score", 0.0)), "bbox_xyxy": [round(x, 2) for x in b],
                         "raw_label": d.get("raw_label", d.get("label")), "frame": fi})
        dets = geometry.nms(dets, iou_thr=0.5)
        suppressed = []
        if args.flame_pixel_filter:
            arr = np.asarray(_PILImage.open(os.path.join(data, "frames", f"frame_{fi:03d}.png")).convert("RGB"), dtype=np.float32) / 255.0
            kept = []
            for d in dets:
                if d["label"] == "fire":
                    x1, y1, x2, y2 = [int(round(v)) for v in d["bbox_xyxy"]]
                    x1 = max(0, min(arr.shape[1] - 1, x1)); x2 = max(x1 + 1, min(arr.shape[1], x2))
                    y1 = max(0, min(arr.shape[0] - 1, y1)); y2 = max(y1 + 1, min(arr.shape[0], y2))
                    crop = arr[y1:y2, x1:x2]
                    r, g = crop[:, :, 0], crop[:, :, 1]
                    frac = float(((r > 0.8) & (g > 0.45)).mean())
                    d["flame_core_fraction"] = round(frac, 4)
                    if frac < args.flame_pixel_fraction:
                        suppressed.append({"label": "fire", "raw_label": d.get("raw_label"), "score": d.get("score"),
                                           "bbox_xyxy": d["bbox_xyxy"], "flame_core_fraction": round(frac, 4),
                                           "reason": "bright_yellow_white_flame_core_missing (orange decoy guard)"})
                        continue
                kept.append(d)
            dets = kept
        for d in dets:
            loc = geometry.localize_detection(d["label"], d["bbox_xyxy"], scan_xyz, K, C, R)
            d.update(loc)
            if d.get("map_xyz") is not None:
                d["geo"] = geometry.map_to_geo(d["map_xyz"], S.GEO_ANCHOR)
            else:
                d["geo"] = None
        ignored = []
        for d in raw:
            lab = detectors.normalize_label(d.get("label", d.get("raw_label")))
            if lab not in TARGET_LABELS:
                ignored.append({"raw_label": d.get("raw_label", d.get("label")), "score": d.get("score"), "bbox_xyxy": d.get("bbox_xyxy")})
        processed.append({"frame": fi, "time_s": round(fi / S.FPS, 3), "detections": dets,
                          "ignored_detections": ignored,
                          "suppressed_detections": suppressed,
                          "elapsed_ms": rf.get("elapsed_ms"), "rknn_avg_ms_50loops": rf.get("rknn_avg_ms_50loops")})

    # Tracks & events
    tracks = track_detections(processed)
    anchor = S.GEO_ANCHOR
    events = []
    for t in tracks:
        if len(t["detections"]) < args.min_event_frames:
            continue
        events.append(event_from_track(t, anchor, ""))
    events.sort(key=lambda e: (e["first_frame"], {"fire": 0, "smoke": 1, "person": 2}.get(e["label"], 9), e["track_id"]))
    for i, e in enumerate(events, 1):
        e["event_id"] = f"EV-{i:02d}"
    # Link smoke events to overlapping fire events.
    for e in events:
        if e["label"] != "smoke":
            continue
        for fe in events:
            if fe["label"] != "fire":
                continue
            if set(e["frames"]) & set(fe["frames"]):
                e["related_fire_event_id"] = fe["event_id"]
                fe.setdefault("smoke_event_ids", []).append(e["event_id"])
                break

    # Make per-frame detections include event_id via track->event map.
    track_event = {e["track_id"]: e["event_id"] for e in events}
    for fr in processed:
        for d in fr["detections"]:
            d["event_id"] = track_event.get(d.get("track_id"))

    # Output
    metrics = evaluate(processed, gt)
    el = [fr["elapsed_ms"] for fr in processed if fr.get("elapsed_ms") is not None]
    latency = {"samples_ms": el, "mean_ms": round(float(np.mean(el)), 1) if el else None,
               "p95_ms": round(float(np.percentile(el, 95)), 1) if el else None,
               "max_ms": round(float(max(el)), 1) if el else None}
    rk = [fr["rknn_avg_ms_50loops"] for fr in processed if fr.get("rknn_avg_ms_50loops") is not None]
    if rk:
        latency["rknn_avg_ms_50loops_mean"] = round(float(np.mean(rk)), 2)

    detection_doc = {"backend": backend_info, "prompt": args.prompt if args.backend == "dino_http" else None,
                     "threshold": args.threshold if args.backend == "dino_http" else None,
                     "frame_count": len(processed), "frames": processed}
    with open(os.path.join(out, "detections.json"), "w", encoding="utf-8") as f:
        json.dump(detection_doc, f, ensure_ascii=False, indent=2)
    events_doc = {"backend": backend_info, "anchor": anchor, "units": "metres; +X east,+Y north,+Z up",
                  "coordinate_status": "simulated_scene", "events": events,
                  "notes": "All positions are in the synthetic local map; lat/lon use a explicitly simulated anchor. No real camera, LiDAR or GNSS was used."}
    with open(os.path.join(out, "events.json"), "w", encoding="utf-8") as f:
        json.dump(events_doc, f, ensure_ascii=False, indent=2)
    metrics_doc = {"backend": backend_info, "box_evaluation": metrics, "latency": latency,
                   "detections_total": sum(len([d for d in fr["detections"] if d["label"] in TARGET_LABELS]) for fr in processed),
                   "ignored_raw_total": sum(len(fr["ignored_detections"]) for fr in processed),
                   "suppressed_raw_total": sum(len(fr.get("suppressed_detections", [])) for fr in processed),
                   "event_count": len(events)}
    with open(os.path.join(out, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics_doc, f, ensure_ascii=False, indent=2)

    # visuals
    overlays = []
    for idx, fr in enumerate(processed):
        img = frame_paths[idx]
        ov = os.path.join(out, "overlays", f"frame_{fr['frame']:03d}.jpg")
        note = f"backend={args.backend} | synthetic scene | coordinates in map frame"
        visualize.draw_frame(img, fr["detections"], ov, extra_note=note)
        overlays.append(ov)
    visualize.make_gif(overlays, os.path.join(out, "annotated_demo.gif"), duration=550)
    try:
        raw_gif = os.path.join(out, "raw_demo.gif")
        visualize.make_gif(frame_paths, raw_gif, duration=550)
    except Exception as e:
        print("raw gif skipped", e)
    visualize.draw_map_view(os.path.join(data, "map", "map_points.npz"), meta, events,
                            os.path.join(out, "map_view.png"), gt_targets=gt.get("targets"))
    print("PIPELINE_DONE", json.dumps({"backend": args.backend, "frames": len(processed), "events": len(events),
                                       "metrics": metrics["per_label"], "latency": latency}, ensure_ascii=False))


if __name__ == "__main__":
    main()
