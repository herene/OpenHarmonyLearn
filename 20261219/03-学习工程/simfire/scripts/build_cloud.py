"""Build a synthetic LiDAR-like map + per-frame point clouds from scene_spec.

This is geometry simulation: points are sampled deterministically from the
scene surfaces (floor/walls/crates/tray/cone) and from the two human actors.
No actual LiDAR sensor is present. Fire/smoke are deliberately NOT represented
as reflective point-cloud surfaces in the scan (LiDAR returns from flames/smoke
are unreliable), so fusion must use a geometric fallback for fire.
"""
import os
import sys
import json
import math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import scene_spec as S

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
rng = np.random.default_rng(20261223)


def sample_box_surface(center, size, step=0.14):
    cx, cy, cz = center
    sx, sy, sz = size
    pts = []
    # X constant faces
    ys = np.arange(cy - sy / 2, cy + sy / 2 + 1e-6, step)
    zs = np.arange(cz - sz / 2, cz + sz / 2 + 1e-6, step)
    for yy in ys:
        for zz in zs:
            pts.append((cx - sx / 2, yy, zz)); pts.append((cx + sx / 2, yy, zz))
    # Y constant faces
    xs = np.arange(cx - sx / 2, cx + sx / 2 + 1e-6, step)
    for xx in xs:
        for zz in zs:
            pts.append((xx, cy - sy / 2, zz)); pts.append((xx, cy + sy / 2, zz))
    # Z constant faces
    for xx in xs:
        for yy in ys:
            pts.append((xx, yy, cz - sz / 2)); pts.append((xx, yy, cz + sz / 2))
    return np.array(pts, dtype=np.float32)


def sample_cone(base, radius, height, step=0.06):
    cx, cy, bz = base
    pts = []
    for z in np.arange(0.03, height, step):
        r = radius * (1.0 - z / height)
        if r < 0.015:
            continue
        n = max(8, int(2 * math.pi * max(r, 0.08) / 0.06))
        for k in range(n):
            a = 2 * math.pi * k / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), bz + z))
    # base disc
    for r in (0.0, radius * 0.45, radius * 0.9):
        for k in range(16):
            a = 2 * math.pi * k / 16
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), bz + 0.01))
    return np.array(pts, dtype=np.float32)


def sample_tray(center, radius, height):
    cx, cy, cz = center
    pts = []
    for r in (radius * 0.45, radius * 0.8):
        for z in (0.015, height - 0.02):
            for k in range(32):
                a = 2 * math.pi * k / 32
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a), cz + z))
    return np.array(pts, dtype=np.float32)


def sample_ellipsoid_local(center, radii, n=120):
    """Golden-angle spiral surface points in local coordinates."""
    i = np.arange(n, dtype=np.float64) + 0.5
    z = 1.0 - 2.0 * i / n
    rad = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    theta = i * math.pi * (3.0 - math.sqrt(5.0))
    x = rad * np.cos(theta) * radii[0] + center[0]
    y = rad * np.sin(theta) * radii[1] + center[1]
    zz = z * radii[2] + center[2]
    return np.stack([x, y, zz], axis=1)


def sample_capsule_local(p1, p2, r, ax_step=0.035, n_around=12):
    p1 = np.array(p1, float); p2 = np.array(p2, float)
    v = p2 - p1
    L = float(np.linalg.norm(v))
    if L < 1e-9:
        return np.zeros((0, 3))
    u = v / L
    # perpendicular basis
    a = np.array([0.0, 0.0, 1.0]) if abs(u[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(u, a); e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    n_t = max(2, int(L / ax_step) + 1)
    pts = []
    for s in np.linspace(0, 1, n_t):
        c = p1 + s * v
        for k in range(n_around):
            ang = 2 * math.pi * k / n_around
            pts.append(c + r * (math.cos(ang) * e1 + math.sin(ang) * e2))
    return np.array(pts, dtype=np.float64)


def transform_local(points, root, yaw_deg):
    yaw = math.radians(yaw_deg)
    c, s = math.cos(yaw), math.sin(yaw)
    x = points[:, 0]; y = points[:, 1]; z = points[:, 2]
    wx = c * x - s * y + root[0]
    wy = s * x + c * y + root[1]
    wz = z + root[2]
    return np.stack([wx, wy, wz], axis=1)


def person_points(person):
    pts = []
    for nm, lc, radii, mat in S.PERSON_ELLIPSOIDS:
        n = {"torso": 220, "hips": 120, "head": 120, "helmet": 90}.get(nm, 44)
        q = sample_ellipsoid_local(lc, radii, n=n)
        pts.append(transform_local(q, person["root"], person["yaw_deg"]))
    for p1, p2, r, mat in S.PERSON_CAPSULES:
        q = sample_capsule_local(p1, p2, r)
        pts.append(transform_local(q, person["root"], person["yaw_deg"]))
    return np.concatenate(pts, axis=0).astype(np.float32)


def build_env():
    parts = []
    labels = []
    # floor
    xs = np.arange(-5.75, 5.76, 0.16)
    ys = np.arange(-5.15, 5.76, 0.16)
    for xx in xs:
        for yy in ys:
            parts.append((xx, yy, 0.0)); labels.append("floor")
    # walls
    for xx in np.arange(-5.75, 5.76, 0.18):
        for zz in np.arange(0.05, 3.16, 0.18):
            parts.append((xx, 5.8, zz)); labels.append("wall")
    for yy in np.arange(-4.9, 5.76, 0.24):
        for zz in np.arange(0.05, 3.16, 0.24):
            parts.append((-5.8, yy, zz)); labels.append("wall")
            parts.append((5.8, yy, zz)); labels.append("wall")
    # boxes / crates / table
    for b in S.BOXES:
        q = sample_box_surface(b["center"], b["size"], step=0.16)
        parts.extend(map(tuple, q)); labels.extend([b["kind"]] * len(q))
    # tray
    q = sample_tray(S.FIRE_TRAY["center"], S.FIRE_TRAY["radius"], S.FIRE_TRAY["height"])
    parts.extend(map(tuple, q)); labels.extend(["fire_tray"] * len(q))
    # safety cone
    q = sample_cone(S.SAFETY_CONE["base"], S.SAFETY_CONE["radius"], S.SAFETY_CONE["height"])
    parts.extend(map(tuple, q)); labels.extend(["safety_cone"] * len(q))
    return np.array(parts, dtype=np.float32), labels


def pcd_header(n):
    return ["# .PCD v0.7 - Point Cloud Data file format", "VERSION 0.7", "FIELDS x y z rgb", "SIZE 4 4 4 4",
            "TYPE F F F F", "COUNT 1 1 1 1", f"WIDTH {n}", "HEIGHT 1", "VIEWPOINT 0 0 0 1 0 0 0",
            f"POINTS {n}", "DATA ascii"]


def write_pcd(path, points, colors=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii") as f:
        for line in pcd_header(len(points)):
            f.write(line + "\n")
        if colors is None:
            colors = np.tile(np.array([[0.7, 0.7, 0.7]], dtype=np.float32), (len(points), 1))
        # PCD rgb is packed float32 bits (standard layout R|G<<8|B<<16)
        for p, c in zip(points, colors):
            r = int(max(0, min(255, c[0] * 255))); g = int(max(0, min(255, c[1] * 255))); b = int(max(0, min(255, c[2] * 255)))
            rgb = (r << 16) | (g << 8) | b
            f.write(f"{p[0]:.4f} {p[1]:.4f} {p[2]:.4f} {rgb}\n")


def color_for_label(lbl):
    table = {
        "floor": [0.46, 0.49, 0.53], "wall": [0.64, 0.67, 0.72], "crate": [0.58, 0.43, 0.29],
        "table": [0.30, 0.42, 0.48], "fire_tray": [0.12, 0.12, 0.13], "safety_cone": [1.0, 0.32, 0.06],
        "person_1": [1.0, 0.70, 0.10], "person_2": [0.30, 0.85, 0.45],
    }
    return np.array([table.get(lbl, [0.7, 0.7, 0.7])], dtype=np.float32)


def main():
    with open(os.path.join(DATA, "gt", "camera.json"), encoding="utf-8") as f:
        cam = json.load(f)
    with open(os.path.join(DATA, "gt", "gt.json"), encoding="utf-8") as f:
        gt = json.load(f)
    K = cam["intrinsics"]
    pose = cam["pose"]
    C = np.array(pose["location"], dtype=np.float64)
    R = np.array(pose["R_world_from_camera"], dtype=np.float64)

    env_pts, env_labels = build_env()
    print("env_points", len(env_pts))

    persons = {p["id"]: person_points(p) for p in S.PERSONS}
    for k, v in persons.items():
        print(k, "points", len(v))

    # Colored static map PCD
    map_cols = np.concatenate([color_for_label(lbl) for lbl in env_labels], axis=0)
    write_pcd(os.path.join(DATA, "map", "map.pcd"), env_pts, map_cols)
    np.savez_compressed(os.path.join(DATA, "map", "map_points.npz"), xyz=env_pts, labels=np.array(env_labels))

    def project(points):
        d = points.astype(np.float64) - C
        loc = d @ R  # R^T d, rows of output are camera local x/y/z
        depth = -loc[:, 2]
        ok = depth > 0.25
        u = K["cx"] + K["fx"] * loc[:, 0] / np.where(np.abs(depth) > 1e-9, depth, 1e-9)
        v = K["cy"] - K["fy"] * loc[:, 1] / np.where(np.abs(depth) > 1e-9, depth, 1e-9)
        ok &= (u > -20) & (u < K["width"] + 20) & (v > -20) & (v < K["height"] + 20)
        return u, v, depth, ok

    os.makedirs(os.path.join(DATA, "scans"), exist_ok=True)
    scan_summaries = []
    for fi in range(gt["frame_count"]):
        # Static environment + dynamic human actors. Fire/smoke deliberately absent.
        p_person = np.concatenate([persons["person_1"], persons["person_2"]], axis=0)
        p_lbl = ["person_1"] * len(persons["person_1"]) + ["person_2"] * len(persons["person_2"])
        pts = np.concatenate([env_pts, p_person], axis=0).astype(np.float32)
        labels = env_labels + p_lbl
        # simulate small sensor noise for dynamic points and env; deterministic per frame
        noise = rng.normal(0, 0.006, pts.shape).astype(np.float32)
        pts_noisy = pts + noise
        u, v, depth, ok = project(pts_noisy)
        idx = np.where(ok)[0]
        scan = pts_noisy[idx]
        # store labels only for evaluation? Keep algorithm input as points + optional gt eval labels file.
        np.savez_compressed(os.path.join(DATA, "scans", f"scan_{fi:03d}.npz"), xyz=scan.astype(np.float32), frame=fi)
        if fi == 0:
            # a sample PCD for inspection
            write_pcd(os.path.join(DATA, "scans", "scan_000.pcd"), scan, np.concatenate([color_for_label(labels[i]) for i in idx], axis=0))
        scan_summaries.append({"frame": fi, "points": int(len(scan))})
    print("scans", scan_summaries[:3], "... total", len(scan_summaries))

    # frame selection lists for each actor (using clean points, for evaluation only)
    actor_visibility = {}
    for fi in range(gt["frame_count"]):
        obj = gt["frames"][fi]["objects"]
        actor_visibility[fi] = {k: obj[k]["box_xyxy"] for k in obj if k in ("person_1", "person_2", "fire_1", "smoke_1", "cone_decoy")}

    meta = {
        "frame": "map",
        "units": "metres",
        "axes": "+X east(right), +Y north(away), +Z up",
        "camera": cam,
        "geo_anchor": S.GEO_ANCHOR,
        "fire_base_map_xyz": S.FIRE_BASE["map_xyz"],
        "persons": {p["id"]: {"root_xy": p["root"][:2], "yaw_deg": p["yaw_deg"]} for p in S.PERSONS},
        "simulation_note": "Synthetic scene only. Fire and smoke are intentionally not reflective surfaces in the simulated scan; LiDAR-like points include environment + human actors. No real sensor or real survey coordinate.",
        "map_statistics": {"points": int(len(env_pts)), "bounds_xyz": [float(env_pts[:, 0].min()), float(env_pts[:, 0].max()), float(env_pts[:, 1].min()), float(env_pts[:, 1].max()), float(env_pts[:, 2].min()), float(env_pts[:, 2].max())]},
        "scan_statistics": scan_summaries,
        "gt_frame_boxes": actor_visibility,
    }
    with open(os.path.join(DATA, "map", "map_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("CLOUD_DONE")


if __name__ == "__main__":
    main()
