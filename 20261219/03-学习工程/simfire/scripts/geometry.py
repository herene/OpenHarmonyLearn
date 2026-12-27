"""Camera geometry, LiDAR/point-cloud association and ENU->WGS84 helpers."""
import math
import json
import numpy as np


def load_camera(path):
    with open(path, encoding="utf-8") as f:
        cam = json.load(f)
    K = cam["intrinsics"]
    pose = cam["pose"]
    C = np.array(pose["location"], dtype=np.float64)
    R = np.array(pose["R_world_from_camera"], dtype=np.float64)
    return cam, K, C, R


def project(points, K, C, R):
    """World points -> pixel u,v, positive depth. Matches Blender projection."""
    pts = np.asarray(points, dtype=np.float64)
    d = pts - C
    loc = d @ R  # camera axes columns of R: local = R^T d
    depth = -loc[:, 2]
    safe = np.where(np.abs(depth) > 1e-9, depth, 1e-9)
    u = K["cx"] + K["fx"] * loc[:, 0] / safe
    v = K["cy"] - K["fy"] * loc[:, 1] / safe
    return u, v, depth


def ray_ground(u, v, K, C, R, z_plane=0.0):
    """Intersect the camera ray through pixel (u,v) with horizontal plane z=z_plane."""
    local = np.array([(u - K["cx"]) / K["fx"], -(v - K["cy"]) / K["fy"], -1.0], dtype=np.float64)
    wd = R @ local
    if abs(wd[2]) < 1e-9:
        return None
    t = (z_plane - C[2]) / wd[2]
    if t <= 0 or t > 100.0:
        return None
    p = C + t * wd
    return [float(p[0]), float(p[1]), float(p[2])]


def iou(a, b):
    x1 = max(a[0], b[0]); y1 = max(a[1], b[1]); x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    aa = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    bb = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / (aa + bb - inter + 1e-12)


def nms(detections, iou_thr=0.5):
    """Class-wise greedy NMS. detections: list of dicts with label, score, bbox_xyxy."""
    out = []
    by = {}
    for d in detections:
        by.setdefault(d["label"], []).append(d)
    for label, arr in by.items():
        arr = sorted(arr, key=lambda d: d.get("score", 0.0), reverse=True)
        kept = []
        for d in arr:
            if all(iou(d["bbox_xyxy"], k["bbox_xyxy"]) < iou_thr for k in kept):
                kept.append(d)
        out.extend(kept)
    return out


def _cluster_person_points(pts, depths):
    """Select the dominant depth cluster of points inside a person box.

    The histogram-peak cluster rejects wall/background points behind the actor.
    Returns (selected_points, cluster_depth_range) or (None, None).
    """
    if len(pts) == 0:
        return None, None
    dmin, dmax = float(depths.min()), float(depths.max())
    if dmax - dmin < 0.05:
        return pts, [dmin, dmax]
    step = 0.25
    nbin = max(1, int(math.ceil((dmax - dmin) / step)))
    edges = dmin + np.arange(nbin + 1) * step
    cnt, edges = np.histogram(depths, bins=edges)
    peak = int(np.argmax(cnt))
    threshold = max(4, 0.20 * cnt[peak])
    left = right = peak
    while left > 0 and cnt[left - 1] >= threshold:
        left -= 1
    while right + 1 < len(cnt) and cnt[right + 1] >= threshold:
        right += 1
    lo, hi = float(edges[left]), float(edges[right + 1])
    m = (depths >= lo) & (depths <= hi)
    return pts[m], [lo, hi]


def localize_detection(label, bbox, scan_xyz, K, C, R):
    """Fuse a 2D detection with a synthetic LiDAR-like point cloud.

    Returns dict with fields:
      map_xyz (list or None), ground_xy (list or None), position_source,
      point_count, cluster_depth_m, estimated_error_note, localization_quality.
    """
    x1, y1, x2, y2 = [float(v) for v in bbox]
    res = {"map_xyz": None, "ground_xy": None, "position_source": "none",
           "point_count": 0, "cluster_depth_m": None, "localization_quality": "unknown"}
    if label == "person":
        u, v, depth = project(scan_xyz, K, C, R)
        m = (depth > 0.3) & (u >= x1) & (u <= x2) & (v >= y1) & (v <= y2)
        pts = scan_xyz[m]
        dd = depth[m]
        sel, drange = _cluster_person_points(pts, dd)
        if sel is not None and len(sel) >= 12:
            cen = sel.mean(axis=0)
            res["map_xyz"] = [float(cen[0]), float(cen[1]), float(cen[2])]
            res["ground_xy"] = [float(cen[0]), float(cen[1])]
            res["position_source"] = "pointcloud_bbox_depth_cluster_centroid"
            res["point_count"] = int(len(sel))
            res["cluster_depth_m"] = drange
            res["localization_quality"] = "good" if len(sel) >= 80 and (drange[1] - drange[0]) <= 1.2 else "fair"
            return res
        # Fallback: ray through lower edge centre to ground plane.
        g = ray_ground((x1 + x2) / 2.0, y1 + 0.97 * (y2 - y1), K, C, R)
        if g is not None:
            res["map_xyz"] = g
            res["ground_xy"] = [g[0], g[1]]
            res["position_source"] = "ground_ray_footprint_fallback"
            res["localization_quality"] = "approx"
        return res

    if label == "fire":
        # LiDAR usually has no reliable return from flames/smoke. Use ground-plane
        # support points (floor/tray/target stand) inside the box.
        u, v, depth = project(scan_xyz, K, C, R)
        m = (depth > 0.3) & (u >= x1) & (u <= x2) & (v >= y1) & (v <= y2) & (scan_xyz[:, 2] < 0.16)
        pts = scan_xyz[m]
        if len(pts) >= 15:
            xyz = np.median(pts, axis=0)
            res["map_xyz"] = [float(xyz[0]), float(xyz[1]), 0.0]
            res["ground_xy"] = [float(xyz[0]), float(xyz[1])]
            res["position_source"] = "pointcloud_ground_surface_inside_bbox"
            res["point_count"] = int(len(pts))
            res["localization_quality"] = "fair"
            return res
        g = ray_ground((x1 + x2) / 2.0, y1 + 0.97 * (y2 - y1), K, C, R)
        if g is not None:
            res["map_xyz"] = g
            res["ground_xy"] = [g[0], g[1]]
            res["position_source"] = "ground_ray_fallback"
            res["localization_quality"] = "approx"
        return res

    if label == "smoke":
        # Smoke is not a reflective surface. Do not invent a LiDAR point: report
        # no direct 3D coordinate; optionally linked to a fire event later.
        res["position_source"] = "no_direct_lidar_surface_for_smoke"
        res["localization_quality"] = "unlocalized"
        return res

    res["position_source"] = "not_a_target_class"
    return res


def enu_to_wgs84(x, y, anchor):
    lat0 = math.radians(anchor["lat0_deg"])
    Rearth = 6378137.0
    lat = anchor["lat0_deg"] + math.degrees(y / Rearth)
    lon = anchor["lon0_deg"] + math.degrees(x / (Rearth * math.cos(lat0)))
    return lat, lon


def map_to_geo(map_xyz, anchor):
    if map_xyz is None:
        return None
    lat, lon = enu_to_wgs84(map_xyz[0], map_xyz[1], anchor)
    return {"lat": round(lat, 7), "lon": round(lon, 7), "alt_m": round(map_xyz[2], 3),
            "status": anchor.get("status", "simulated_anchor")}
