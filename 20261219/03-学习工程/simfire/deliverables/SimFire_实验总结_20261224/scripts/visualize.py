"""Visualization helpers: annotated frames, GIF, top-down point-cloud map."""
import os
import math
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Palette
C = {
    "fire": (255, 92, 32), "smoke": (170, 175, 180), "person": (38, 210, 140),
    "safety_cone": (255, 190, 60), "ignored": (140, 140, 140),
    "grid": (40, 54, 68), "bg": (9, 18, 28), "text": (235, 242, 247), "muted": (145, 165, 180),
    "floor": (92, 104, 118), "wall": (136, 146, 160), "crate": (150, 112, 72),
    "table": (74, 108, 124), "fire_tray": (38, 38, 42), "cone": (230, 110, 30),
    "gt": (240, 240, 220), "camera": (80, 210, 255),
}


def _font(size):
    for p in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def draw_frame(image_path, detections, out_path, extra_note=None):
    im = Image.open(image_path).convert("RGB")
    # Upscale 1.5x for easier reading of boxes/text.
    scale = 1.5
    W, H = int(im.width * scale), int(im.height * scale)
    im = im.resize((W, H), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    f = _font(15)
    fs = _font(12)
    for det in detections:
        label = det.get("label")
        if label not in ("person", "fire", "smoke"):
            continue
        x1, y1, x2, y2 = [int(round(v * scale)) for v in det["bbox_xyxy"]]
        color = C.get(label, C["ignored"])
        d.rectangle([x1, y1, x2, y2], outline=color, width=3)
        txt = f"{label} {det.get('score', 0):.2f}"
        tw = int(d.textlength(txt, font=f))
        ty = y1 - 19 if y1 >= 19 else y1 + 2
        d.rectangle([x1, ty, x1 + tw + 8, ty + 19], fill=(8, 16, 24, 215))
        d.text((x1 + 4, ty + 1), txt, fill=color, font=f)
        xyz = det.get("map_xyz")
        if xyz is not None:
            line2 = f"map=({xyz[0]:.2f}, {xyz[1]:.2f}, {xyz[2]:.2f}) m"
        elif label == "smoke":
            line2 = None
        else:
            line2 = "unlocalized"
        if line2 is not None:
            tw2 = int(d.textlength(line2, font=fs))
            ly = y2 + 2
            if ly + 15 > H:
                ly = y1 - 34
            d.rectangle([x1, ly, min(W - 2, x1 + tw2 + 8), ly + 15], fill=(8, 16, 24, 195))
            d.text((x1 + 4, ly), line2, fill=(225, 235, 240), font=fs)
    if extra_note:
        d.rectangle([0, H - 24, W, H], fill=(8, 16, 24, 200))
        d.text((8, H - 21), extra_note, fill=C["muted"], font=fs)
    im.save(out_path, quality=90)
    return out_path


def make_gif(frame_paths, out_path, duration=550):
    if not frame_paths:
        return None
    frames = [Image.open(p).convert("RGB") for p in frame_paths]
    frames[0].save(out_path, save_all=True, append_images=frames[1:], duration=duration, loop=0, optimize=False)
    return out_path


def _world_to_map(x, y, bounds, w, h, margin):
    xmin, xmax, ymin, ymax = bounds
    sx = (w - 2 * margin) / (xmax - xmin)
    sy = (h - 2 * margin) / (ymax - ymin)
    s = min(sx, sy)
    ox = margin + (w - 2 * margin - s * (xmax - xmin)) / 2.0
    oy = margin + (h - 2 * margin - s * (ymax - ymin)) / 2.0
    px = ox + (x - xmin) * s
    py = h - (oy + (y - ymin) * s)
    return px, py, s


def draw_map_view(map_npz, meta, events, out_path, gt_targets=None):
    """Top-down XY map: point cloud + camera + fused event positions + virtual geo anchor."""
    arr = np.load(map_npz)
    pts = arr["xyz"]; labels = arr["labels"]
    W, H = 1180, 880
    im = Image.new("RGB", (W, H), C["bg"])
    d = ImageDraw.Draw(im, "RGBA")
    f_title = _font(24); f = _font(15); fs = _font(13); fbig = _font(18)
    # Panel area for map: leave 250px right legend.
    map_w, map_h = 820, 800
    bounds = (-6.2, 6.2, -5.7, 6.3)
    margin = 18
    # background grid every 1m
    for gx in range(-6, 7):
        x1, y1, _ = _world_to_map(gx, -5.7, bounds, map_w, map_h, margin)
        x2, y2, _ = _world_to_map(gx, 6.3, bounds, map_w, map_h, margin)
        d.line([x1, y1, x2, y2], fill=C["grid"], width=1)
        d.text((x1 + 2, map_h - 16), f"{gx}m", fill=C["muted"], font=fs)
    for gy in range(-5, 7):
        x1, y1, _ = _world_to_map(-6.2, gy, bounds, map_w, map_h, margin)
        x2, y2, _ = _world_to_map(6.2, gy, bounds, map_w, map_h, margin)
        d.line([x1, y1, x2, y2], fill=C["grid"], width=1)
        d.text((4, y1 - 8), f"{gy}m", fill=C["muted"], font=fs)
    # point cloud points (subsample for speed, but enough detail)
    label_colors = {
        "floor": (58, 70, 84), "wall": (112, 122, 138), "crate": (150, 112, 72),
        "table": (74, 108, 124), "fire_tray": (105, 105, 110), "safety_cone": (255, 136, 56),
    }
    for (x, y, z), lbl in zip(pts, labels):
        if z > 2.3:
            continue  # keep map readable: top of walls faint/omitted, floor/crates/persons/tray shown
        px, py, s = _world_to_map(float(x), float(y), bounds, map_w, map_h, margin)
        col = label_colors.get(str(lbl), (130, 145, 160))
        # dim walls/floor, brighten objects
        alpha = 125 if str(lbl) in ("floor", "wall") else 230
        d.point((px, py), fill=col + (alpha,))
    # labels for walls/floor etc.
    def mp(x, y):
        return _world_to_map(x, y, bounds, map_w, map_h, margin)[:2]
    d.text((mp(0.0, 5.65)[0] - 20, mp(0, 5.65)[1] + 4), "back wall (y=5.8m)", fill=C["muted"], font=fs)
    d.text((mp(-5.7, -5.0)[0], mp(-5.7, -5.0)[1] - 22), "simulated local map (top-down XY)\n+Z up; units: metres", fill=C["text"], font=fs)
    # camera pose
    cam = meta["camera"]; pose = cam["pose"]; R = np.array(pose["R_world_from_camera"]); Cc = np.array(pose["location"])
    fwd_xy = -R[:2, 2]; right_xy = R[:2, 0]
    fwd_xy /= (np.linalg.norm(fwd_xy) + 1e-9)
    # points ahead of camera
    p0 = Cc[:2]; pleft = p0 + fwd_xy * 0.75 - right_xy * 0.38; pright = p0 + fwd_xy * 0.75 + right_xy * 0.38
    cp0 = mp(*p0); cpl = mp(*pleft); cpr = mp(*pright)
    d.polygon([cp0, cpl, cpr], fill=C["camera"] + (150,), outline=C["camera"])
    d.text((cp0[0] + 8, cp0[1] - 8), "camera", fill=C["camera"], font=fs)
    # ground-truth targets (if provided) as thin white circle/cross
    if gt_targets:
        for t in gt_targets:
            x, y = t["root_xy"] if "root_xy" in t else t["map_xyz"][:2]
            px, py = mp(float(x), float(y))
            d.ellipse([px - 10, py - 10, px + 10, py + 10], outline=C["gt"], width=1)
            d.text((px + 12, py + 8), "GT", fill=C["gt"], font=fs)
    # events: only located fire/person, plus smoke annotations without position
    colors = {"fire": C["fire"], "person": C["person"], "smoke": C["smoke"]}
    for ev in events:
        if ev.get("map_xyz") is None:
            continue
        x, y = ev["map_xyz"][0], ev["map_xyz"][1]
        px, py = mp(x, y)
        col = colors.get(ev["label"], (255, 255, 255))
        r = 13 if ev["label"] == "fire" else 11
        d.ellipse([px - r, py - r, px + r, py + r], fill=col + (205,), outline=(10, 16, 22))
        d.line([px - r, py, px + r, py], fill=(10, 16, 22), width=2)
        d.line([px, py - r, px, py + r], fill=(10, 16, 22), width=2)
        txt = f"{ev.get('event_id','?')} {ev['label']} ({x:.2f}, {y:.2f})"
        # position text offset away from marker
        tx, ty = px + 16, py - 28
        d.rectangle([tx - 3, ty - 2, tx + d.textlength(txt, font=f) + 4, ty + 18], fill=(8, 14, 22, 210))
        d.text((tx, ty), txt, fill=col, font=f)
    # legend / right panel
    lx = 850
    d.text((lx, 20), "Synthetic fire-safety map", fill=C["text"], font=f_title)
    d.text((lx, 58), "Top-down local map · simulated point cloud", fill=C["muted"], font=fs)
    y = 92
    for key, txt in [
        ("fire", "fire event / fire base (estimated)"),
        ("person", "person event (point-cloud centroid)"),
        ("smoke", "smoke observed (no direct 3D)"),
        ("camera", "camera pose"),
        ("cone", "safety cone (orange decoy)"),
        ("gt", "GT target from scene spec"),
    ]:
        col = colors.get(key, C[key])
        d.ellipse([lx, y + 4, lx + 12, y + 16], fill=col)
        d.text((lx + 22, y), txt, fill=C["text"], font=fs)
        y += 27
    y += 10
    d.text((lx, y), "Events:", fill=C["text"], font=fbig); y += 28
    for ev in events:
        col = colors.get(ev["label"], C["text"])
        d.text((lx, y), f"{ev.get('event_id','?')} {ev['label']}  frames {ev.get('first_frame','?')}-{ev.get('last_frame','?')}  n={ev.get('detection_count','?')}  conf={ev.get('mean_conf',0):.2f}", fill=col, font=fs)
        y += 20
        if ev.get("map_xyz") is not None:
            x, y2, z = ev["map_xyz"]
            d.text((lx + 18, y), f"map xyz = ({x:.2f}, {y2:.2f}, {z:.2f}) m", fill=C["text"], font=fs); y += 18
        if ev.get("geo") is not None:
            g = ev["geo"]
            d.text((lx + 18, y), f"sim WGS84 = ({g['lat']:.6f}, {g['lon']:.6f})", fill=C["muted"], font=fs); y += 18
        if ev.get("position_source"):
            src_short = {
                "pointcloud_ground_surface_inside_bbox": "ground/tray points under fire bbox",
                "pointcloud_bbox_depth_cluster_centroid": "point-cloud depth-cluster centroid",
                "no_direct_lidar_surface_for_smoke": "smoke: no LiDAR surface return",
                "ground_ray_fallback": "ground-ray fallback",
                "ground_ray_footprint_fallback": "ground-ray footprint fallback",
            }.get(ev["position_source"], ev["position_source"])
            d.text((lx + 18, y), f"source: {src_short}", fill=C["muted"], font=fs); y += 20
        y += 3
    anchor = meta["geo_anchor"]
    d.text((lx, H - 122), "Virtual geo anchor (SIMULATED):", fill=C["muted"], font=fs)
    d.text((lx, H - 101), f"lat0={anchor['lat0_deg']:.6f}  lon0={anchor['lon0_deg']:.6f}", fill=C["text"], font=fs)
    d.text((lx, H - 80), f"heading={anchor['heading_deg']}°  status={anchor['status']}", fill=C["muted"], font=fs)
    d.text((lx, H - 55), "All points, coordinates and geo positions are synthetic;", fill=(255, 200, 150), font=fs)
    d.text((lx, H - 35), "NOT measured by a real camera/LiDAR/GNSS.", fill=(255, 200, 150), font=fs)
    im.save(out_path)
    return out_path
