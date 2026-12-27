#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B3 桌面手机支架：几何生成 / STL 导出 / 离线软件渲染（不依赖浏览器）。

用法：
    python make_stand.py --all            # 生成 支架渲染图.png + 手机支架.stl（默认）
    python make_stand.py --render         # 只生成 支架渲染图.png
    python make_stand.py --stl            # 只生成 手机支架.stl
    python make_stand.py --print-params   # 只打印参数与几何校验数值

几何（单位 mm，坐标系：X 向右、Y 向上、Z 向前；底座以 X=0 居中，Z ∈ [0, D]）：
    底座      W × D × 6
    前挡边    Z ∈ [0, 8]，高 FRONT_H=14，被居中槽分成 [-41,-10] 与 [10,41] 两段（槽宽 20，中心 x=0）
    靠背      高 100，绕 X 轴向后倾 TILT=17°，与底座后端相连
    线槽      贯穿前挡边：槽底 6 mm 以上为空，充电线可从前方穿过
本脚本与 手机支架.html 的 buildStandGeometry(params) 使用同一套分块长方体几何。

依赖：numpy + Pillow（软件光栅化：z-buffer + 2x2 超采样 + Lambert/P 光照 + 地面投影 + 尺寸标注）。
"""
import argparse
import math
import os
import struct
import sys

import numpy as np

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception as exc:  # pragma: no cover
    Image = None
    _PIL_IMPORT_ERROR = exc

# ============================ 参数（与 手机支架.html 的 PARAMS 保持一致） ============================
PARAMS = {
    "W": 82.0,          # 底座宽 (mm)
    "D": 96.0,          # 底座深 (mm)
    "TILT": 17.0,       # 靠背后倾角 (度，与竖直方向夹角，向后倾)
    "FRONT_H": 14.0,    # 前挡边高 (mm)
    "SLOT": 20.0,       # 充电线槽宽 (mm)，居中：x ∈ [-SLOT/2, +SLOT/2]
    "BASE_T": 6.0,      # 底座厚 (mm)
    "FRONT_T": 8.0,     # 前挡边厚 (mm)
    "BACK_T": 8.0,      # 靠背厚 (mm)
    "BACK_H": 100.0,    # 靠背高 (mm)
}
PRESETS = {
    "default": dict(PARAMS),
    "22_24": {**PARAMS, "TILT": 22.0, "SLOT": 24.0},   # 扩展预设：22° + 槽宽 24mm（单侧挡边 29）
}
W, D, TILT, FRONT_H, SLOT = (PARAMS["W"], PARAMS["D"], PARAMS["TILT"],
                             PARAMS["FRONT_H"], PARAMS["SLOT"])
SIDE_GUARD = (W - SLOT) / 2.0     # 单侧挡边宽 = (82 - 20)/2 = 31 mm

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PNG = os.path.join(BASE_DIR, "支架渲染图.png")
OUT_STL = os.path.join(BASE_DIR, "手机支架.stl")


# ============================ 几何构造（与页面 JS 一致） ============================
def derive(p):
    """由参数推导出的派生量。"""
    w, d = float(p["W"]), float(p["D"])
    slot = float(p["SLOT"])
    guard = (w - slot) / 2.0               # 单侧挡边宽
    return {
        "guard": guard,
        "slot_x0": -slot / 2.0,
        "slot_x1": slot / 2.0,
        "left_guard": [-w / 2.0, -slot / 2.0],
        "right_guard": [slot / 2.0, w / 2.0],
    }


def build_boxes(p):
    """返回分块长方体列表 [(name, x0, x1, y0, y1, z0, z1), ...]（世界坐标，mm）。

    注意：靠背必须用世界坐标的**包围盒无法表达倾斜**——若把旋转后的 8 个角点再取 AABB，
    靠背会被"拉直"成一个直立的长方体（17° 倾角在渲染里就消失了）。
    因此这里返回"部件列表"：
      - base        : 轴对齐长方体 (x0,x1,y0,y1,z0,z1)
      - front_left/right : 轴对齐长方体
      - back        : 倾斜长方体（局部 (u,v,w) → 世界 (X, Y, Z) 的刚体变换）
    由 parts_to_triangles() 统一展开成三角形。
    """
    w, d = float(p["W"]), float(p["D"])
    tilt_deg = float(p["TILT"])
    tilt = math.radians(tilt_deg)
    fh = float(p["FRONT_H"])
    slot = float(p["SLOT"])
    bt = float(p["BASE_T"])
    ft = float(p["FRONT_T"])
    bkt = float(p["BACK_T"])
    bh = float(p["BACK_H"])
    guard = (w - slot) / 2.0

    parts = []
    # 1) 底座：X ∈ [-W/2, W/2]，Y ∈ [0, BASE_T]，Z ∈ [0, D]
    parts.append(("box", {"name": "base", "x0": -w / 2.0, "x1": w / 2.0,
                          "y0": 0.0, "y1": bt, "z0": 0.0, "z1": d}))

    # 2) 前挡边：Z ∈ [0, FRONT_T]，高 FRONT_H，被居中槽分成左右两段（槽宽 SLOT，中心 x=0）
    if guard > 0:
        parts.append(("box", {"name": "front_left", "x0": -w / 2.0, "x1": -slot / 2.0,
                              "y0": 0.0, "y1": fh, "z0": 0.0, "z1": ft}))
        parts.append(("box", {"name": "front_right", "x0": slot / 2.0, "x1": w / 2.0,
                              "y0": 0.0, "y1": fh, "z0": 0.0, "z1": ft}))
    else:
        # 极端参数：槽宽 >= 底座宽，无挡边
        parts.append(("box", {"name": "front_none", "x0": -w / 2.0, "x1": w / 2.0,
                              "y0": 0.0, "y1": 0.0, "z0": 0.0, "z1": ft}))

    # 3) 靠背：局部坐标 (u, v, w) = (X, 沿靠背向上, 厚度方向)，绕 X 轴向后倾 tilt 度
    #    世界坐标：Y = bt + v·cosθ + w·sinθ；Z = zAnchor − v·sinθ + w·cosθ   （y 增大时 z 减小 → 向后倾）
    #    8 个角点保留完整刚体变换，**不能**再取 AABB（那会把倾斜"拉直"）。
    s, c = math.sin(tilt), math.cos(tilt)
    parts.append(("back", {"name": "back",
                           "x0": -w / 2.0, "x1": w / 2.0,
                           "v0": 0.0, "v1": bh, "w0": 0.0, "w1": bkt,
                           "yBase": bt, "zAnchor": d - 4.0,
                           "sin": s, "cos": c, "tiltDeg": tilt_deg}))
    return parts


def part_corners_quads(part):
    """部件 → [(v8, faces)]，v8 为 8 个世界坐标顶点，faces 为 6 个面（逆时针，法线朝外）。"""
    kind, q = part
    if kind == "box":
        x0, x1, y0, y1, z0, z1 = q["x0"], q["x1"], q["y0"], q["y1"], q["z0"], q["z1"]
        v8 = [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),   # 0..3  z=z0 面
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),   # 4..7  z=z1 面
        ]
        faces = [
            (4, 5, 6, 7),   # z = z1（朝 +z，前）
            (1, 0, 3, 2),   # z = z0（朝 -z，后）
            (5, 1, 2, 6),   # x = x1（朝 +x）
            (0, 4, 7, 3),   # x = x0（朝 -x）
            (7, 6, 2, 3),   # y = y1（朝 +y，顶）
            (0, 1, 5, 4),   # y = y0（朝 -y，底）
        ]
        return v8, faces
    # kind == "back"：局部 (u,v,w) → 世界
    x0, x1 = q["x0"], q["x1"]
    v0, v1, w0, w1 = q["v0"], q["v1"], q["w0"], q["w1"]
    s, c, yb, za = q["sin"], q["cos"], q["yBase"], q["zAnchor"]

    def to_world(u, v, ww):
        return (u, yb + v * c + ww * s, za - v * s + ww * c)

    v8 = [
        to_world(x0, v0, w0), to_world(x1, v0, w0), to_world(x1, v1, w0), to_world(x0, v1, w0),  # w=w0 背面
        to_world(x0, v0, w1), to_world(x1, v0, w1), to_world(x1, v1, w1), to_world(x0, v1, w1),  # w=w1 正面
    ]
    # 与 box 相同的拓扑：(u,v,w) 局部坐标系是右手系 → 同样的面顺序在局部外法线朝外，
    # 刚体旋转保持手性，因此世界坐标下仍朝外。
    faces = [
        (4, 5, 6, 7),   # w = w1（朝 +w 局部前向）
        (1, 0, 3, 2),   # w = w0（朝 -w）
        (5, 1, 2, 6),   # u = x1（朝 +u）
        (0, 4, 7, 3),   # u = x0（朝 -u）
        (7, 6, 2, 3),   # v = v1（朝 +v，靠背顶端）
        (0, 1, 5, 4),   # v = v0（朝 -v，靠背底端）
    ]
    return v8, faces


def parts_to_triangles(parts):
    """部件列表 → [(name, [tri, ...]), ...]。"""
    out = []
    for part in parts:
        name = part[1]["name"]
        v8, faces = part_corners_quads(part)
        tris = []
        for a, b, c_, d_ in faces:
            tris.append((v8[a], v8[b], v8[c_]))
            tris.append((v8[a], v8[c_], v8[d_]))
        out.append((name, tris))
    return out


def box_corners_quads(box):
    """长方体 → 12 个三角形（世界坐标），顶点顺序使法线朝外。"""
    name, x0, x1, y0, y1, z0, z1 = box
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),   # 0..3  z=z0 面
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),   # 4..7  z=z1 面
    ]
    # 面（逆时针从外部看）
    faces = [
        (4, 5, 6, 7),   # z = z1（朝 +z，前）
        (1, 0, 3, 2),   # z = z0（朝 -z，后）
        (5, 1, 2, 6),   # x = x1（朝 +x）
        (0, 4, 7, 3),   # x = x0（朝 -x）
        (7, 6, 2, 3),   # y = y1（朝 +y，顶）
        (0, 1, 5, 4),   # y = y0（朝 -y，底）
    ]
    tris = []
    for a, b, c_, d_ in faces:
        tris.append((v[a], v[b], v[c_]))
        tris.append((v[a], v[c_], v[d_]))
    return tris


def build_triangles(p):
    """返回 (tris: np.ndarray (N,3,3), group: np.ndarray (N,))，group = 部件索引。"""
    tris = []
    groups = []
    for gi, (name, part_tris) in enumerate(parts_to_triangles(build_boxes(p))):
        for t in part_tris:
            tris.append(t)
            groups.append(gi)
    return np.array(tris, dtype=np.float64), np.array(groups, dtype=np.int32)


def face_normals(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    ln[ln == 0] = 1.0
    return n / ln


# ============================ STL ============================
def write_stl(path, p, name="phone_stand"):
    """二进制 STL（分块几何，非流形：块与块拼接面重复，README 已说明）。"""
    tris, _ = build_triangles(p)
    normals = face_normals(tris)
    header = ("B3 phone stand | W=%.0f D=%.0f tilt=%.0f front=%.0f slot=%.0f mm | block geometry (not watertight)"
              % (p["W"], p["D"], p["TILT"], p["FRONT_H"], p["SLOT"])).encode("ascii", "replace")[:80]
    header = header.ljust(80, b" ")
    with open(path, "wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(tris)))
        for i in range(len(tris)):
            n = normals[i]
            f.write(struct.pack("<3f", float(n[0]), float(n[1]), float(n[2])))
            for k in range(3):
                v = tris[i, k]
                f.write(struct.pack("<3f", float(v[0]), float(v[1]), float(v[2])))
            f.write(struct.pack("<H", 0))
    return len(tris)


def read_stl(path):
    """解析二进制 STL，返回 (tris (N,3,3), header)。"""
    with open(path, "rb") as f:
        header = f.read(80)
        count = struct.unpack("<I", f.read(4))[0]
        tris = np.zeros((count, 3, 3), dtype=np.float64)
        for i in range(count):
            data = f.read(50)
            vals = struct.unpack("<12fH", data)
            tris[i, 0] = vals[3:6]
            tris[i, 1] = vals[6:9]
            tris[i, 2] = vals[9:12]
    return tris, header


# ============================ 软件渲染 ============================
def look_at(eye, target, up):
    eye = np.asarray(eye, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    up = np.asarray(up, dtype=np.float64)
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    if np.linalg.norm(s) < 1e-9:
        s = np.cross(f, np.array([0.0, 0.0, 1.0]))
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    return eye, s, u, f


def project(points, eye, s, u, f, focal, cx, cy):
    """世界坐标 → 屏幕坐标 (x_px, y_px, depth)。depth 为相机空间 z（>0 在前方）。"""
    rel = points - eye
    xc = rel @ s
    yc = rel @ u
    zc = rel @ f
    zc = np.where(np.abs(zc) < 1e-6, 1e-6, zc)
    sx = cx + focal * xc / zc
    sy = cy - focal * yc / zc
    return sx, sy, zc


def pixel_bounds(xs, ys, w, h):
    x0 = int(max(0, math.floor(xs.min())))
    x1 = int(min(w - 1, math.ceil(xs.max())))
    y0 = int(max(0, math.floor(ys.min())))
    y1 = int(min(h - 1, math.ceil(ys.max())))
    return x0, x1, y0, y1


def rasterize(tris_screen, tris_depth, normals, groups, width, height,
              base_colors, light_dir, ambient=0.32, depth_bias=0.0):
    """z-buffer 光栅化：tris_screen (N,3,2)，tris_depth (N,3)（相机 z，越小越近）。"""
    color = np.zeros((height, width, 3), dtype=np.float32)
    zbuf = np.full((height, width), -1e30, dtype=np.float32)   # 用 -z 作为深度，越大越近
    for i in range(tris_screen.shape[0]):
        sx = tris_screen[i, :, 0]
        sy = tris_screen[i, :, 1]
        z = tris_depth[i, :]
        x0, x1, y0, y1 = pixel_bounds(sx, sy, width, height)
        if x1 < x0 or y1 < y0:
            continue
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        ax, ay = sx[0], sy[0]
        bx, by = sx[1], sy[1]
        cx_, cy_ = sx[2], sy[2]
        denom = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
        if abs(denom) < 1e-9:
            continue
        xs = np.arange(x0, x1 + 1, dtype=np.float64) + 0.5
        ys = np.arange(y0, y1 + 1, dtype=np.float64) + 0.5
        X, Y = np.meshgrid(xs, ys)
        w0 = ((by - cy_) * (X - cx_) + (cx_ - bx) * (Y - cy_)) / denom
        w1 = ((cy_ - ay) * (X - cx_) + (ax - cx_) * (Y - cy_)) / denom
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not inside.any():
            continue
        # 透视正确的深度插值（1/z 线性）
        inv_z = (w0 / max(z[0], 1e-6) + w1 / max(z[1], 1e-6) + w2 / max(z[2], 1e-6))
        inside &= inv_z > 1e-9
        depth = -(1.0 / np.where(inside, inv_z, 1.0)) + depth_bias    # 越大越近
        n = normals[i]
        ndotl = max(0.0, float(n @ light_dir))
        shade = ambient + 0.78 * ndotl
        base = base_colors[groups[i]]
        col = np.clip(base * shade + 0.05 * ndotl, 0.0, 1.0)
        region = zbuf[y0:y1 + 1, x0:x1 + 1]
        mask = inside & (depth > region)
        if mask.any():
            region[mask] = depth[mask]
            color[y0:y1 + 1, x0:x1 + 1][mask] = col.astype(np.float32)
    return color, zbuf


def render_scene(p, width=1200, height=900, ssaa=2, with_shadow=True):
    """返回 (image: np.ndarray (h,w,3) float32, info)。"""
    tris, groups = build_triangles(p)
    normals = face_normals(tris)

    # 相机放在"前侧 + 右侧"（yaw 小一些、z 正方向）：能同时看到倾斜靠背的背面斜度与
    # 前挡边中间的充电线槽（线槽在 z≈0 一侧，从正后上方看会被靠背挡住）。
    yaw, pitch = math.radians(24.0), math.radians(22.0)
    dist = 330.0
    target = np.array([0.0, 36.0, 40.0])
    cam_dir = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
    eye = target + cam_dir * dist
    eye, s, u, f = look_at(eye, target, np.array([0.0, 1.0, 0.0]))

    W2, H2 = width * ssaa, height * ssaa
    focal = 1.1 * W2 * 0.62
    cx, cy = W2 * 0.52, H2 * 0.57

    # 分块配色（青蓝色系，与页面一致）
    base_colors = np.array([
        [0.36, 0.56, 0.72],   # base 底座
        [0.47, 0.72, 0.88],   # front_left
        [0.47, 0.72, 0.88],   # front_right
        [0.40, 0.64, 0.82],   # back 靠背
    ], dtype=np.float32)
    light_dir = np.array([-0.45, 0.80, 0.42])
    light_dir = light_dir / np.linalg.norm(light_dir)

    # ---- 地面（水平面 y = 0，带棋盘格）+ 支架投影 ----
    bg = render_ground_and_shadow(tris, groups, p, eye, s, u, f, focal, cx, cy, W2, H2,
                                  light_dir, base_colors, with_shadow=with_shadow)

    # ---- 渲染支架本体（z-buffer，ssaa 超采样） ----
    flat = tris.reshape(-1, 3)
    sx, sy, zc = project(flat, eye, s, u, f, focal, cx, cy)
    tris_screen = np.stack([sx, sy], axis=1).reshape(-1, 3, 2)
    tris_depth = zc.reshape(-1, 3)
    color, zbuf = rasterize(tris_screen, tris_depth, normals, groups, W2, H2, base_colors, light_dir)

    # ---- 合成：有模型的地方覆盖地面 ----
    model_mask = zbuf > -1e25
    out = bg.copy()
    out[model_mask] = color[model_mask]

    # 2x2 超采样降采样（盒式滤波）
    if ssaa > 1:
        out = out.reshape(height, ssaa, width, ssaa, 3).mean(axis=(1, 3))
    img = np.clip(out, 0.0, 1.0)
    # 轻微 gamma
    img = np.power(img, 1.0 / 1.05)
    arr = (np.clip(img, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    info = {
        "eye": eye, "target": target, "light": light_dir,
        "focal": focal, "cx": cx, "cy": cy, "ssaa": ssaa,
        "tris": int(tris.shape[0]),
    }
    return arr, info, (eye, s, u, f, focal, cx, cy)


def render_ground_and_shadow(tris, groups, p, eye, s, u, f, focal, cx, cy, W2, H2,
                             light_dir, base_colors, with_shadow=True):
    """在 y=0 水平面上画渐变背景 + 参考网格 + 支架投影，然后叠加屏幕空间效果。"""
    yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
    t = yy / float(H2)
    top = np.array([0.060, 0.090, 0.150], dtype=np.float32)
    bot = np.array([0.120, 0.165, 0.250], dtype=np.float32)
    img = top[None, None, :] * (1 - t[..., None]) + bot[None, None, :] * t[..., None]
    # 中心柔和亮斑
    d = np.sqrt(((xx - W2 * 0.5) / (W2 * 0.55)) ** 2 + ((yy - H2 * 0.62) / (H2 * 0.55)) ** 2)
    img = img + np.clip(1.0 - d, 0.0, 1.0)[..., None] * np.array([0.05, 0.08, 0.12], dtype=np.float32)

    # 生成地面四边形（一大块平面，覆盖可视区域）
    gx, gz = 400.0, 400.0
    gy = -0.02
    plane = np.array([
        [-gx, gy, -gz], [gx, gy, -gz], [gx, gy, gz],
        [-gx, gy, -gz], [gx, gy, gz], [-gx, gy, gz],
    ], dtype=np.float64)
    target = np.array([0.0, 36.0, 46.0])
    hsx, hsy, hz = project(plane, eye, s, u, f, focal, cx, cy)   # 用于兜底
    # 地面着色：用屏幕像素反投影到 y=0 平面（射线与平面求交）
    fx = (xx - cx) / focal
    fy = -(yy - cy) / focal
    # 相机空间方向 (s, u, f) → 世界方向
    dirx = fx * s[0] + fy * u[0] + f[0]
    diry = fx * s[1] + fy * u[1] + f[1]
    dirz = fx * s[2] + fy * u[2] + f[2]
    with np.errstate(divide="ignore", invalid="ignore"):
        lam = (0.0 - eye[1]) / np.where(np.abs(diry) < 1e-9, 1e-9, diry)
    px = eye[0] + lam * dirx
    pz = eye[2] + lam * dirz
    hit = (lam > 0) & (np.abs(px) < gx) & (np.abs(pz) < gz)

    ground = np.maximum(img, 0.0)
    _ = ground
    # 地面：深色，近处更亮
    dist_fade = np.clip(1.0 - np.sqrt((px / 260.0) ** 2 + ((pz - 40.0) / 260.0) ** 2), 0.0, 1.0)
    gcol = (np.array([0.075, 0.105, 0.160], dtype=np.float32)[None, None, :]
            + dist_fade[..., None] * np.array([0.075, 0.110, 0.170], dtype=np.float32))
    # 网格线（每 20mm 一条）
    grid_x = np.abs(((px + 10.0) % 20.0) - 10.0)
    grid_z = np.abs(((pz + 10.0) % 20.0) - 10.0)
    # 线宽随距离（透视）缩放，避免近处网格线变成粗条；远处淡出
    lw = np.maximum(0.32, 0.9 * (lam / 330.0))
    line = ((grid_x < lw) | (grid_z < lw)) & hit
    gcol[line] = gcol[line] + np.array([0.030, 0.044, 0.062], dtype=np.float32) * (1.0 / (1.0 + (lam / 420.0) ** 2))[line][..., None]
    # 主轴线（x=0 与 z=0 稍亮）
    axis = ((np.abs(px) < 0.5) | (np.abs(pz) < 0.5)) & hit
    gcol[axis] = gcol[axis] + np.array([0.03, 0.04, 0.05], dtype=np.float32)

    # 投影：把三角形沿光线投到 y=0，再在屏幕空间光栅化（软阴影）
    if with_shadow:
        L = light_dir
        # 平面 y=0 上沿光线投影：P' = P - L * (P.y / L.y)
        sh_tris = tris.copy()
        denom = L[1]
        k = sh_tris[:, :, 1] / denom                      # (N,3)
        sh_tris[:, :, 0] -= L[0] * k
        sh_tris[:, :, 1] = 0.0
        sh_tris[:, :, 2] -= L[2] * k
        flat = sh_tris.reshape(-1, 3)
        sx, sy, zc = project(flat, eye, s, u, f, focal, cx, cy)
        t_screen = np.stack([sx, sy], axis=1).reshape(-1, 3, 2)
        t_depth = zc.reshape(-1, 3)
        # 由于阴影在地面上，深度用地面交点近似：直接不加偏置、用 "离相机更近者覆盖" 画灰黑半透明
        # 用一个仅记录阴影覆盖的 mask（不做 z-test，阴影之间不冲突）
        sh_mask = np.zeros((H2, W2), dtype=np.float32)
        for i in range(t_screen.shape[0]):
            sxi, syi = t_screen[i, :, 0], t_screen[i, :, 1]
            x0, x1, y0, y1 = pixel_bounds(sxi, syi, W2, H2)
            if x1 < x0 or y1 < y0:
                continue
            ax, ay = sxi[0], syi[0]
            bx, by = sxi[1], syi[1]
            cxx, cyy = sxi[2], syi[2]
            dnm = (by - cyy) * (ax - cxx) + (cxx - bx) * (ay - cyy)
            if abs(dnm) < 1e-9:
                continue
            xs = np.arange(x0, x1 + 1, dtype=np.float64) + 0.5
            ys = np.arange(y0, y1 + 1, dtype=np.float64) + 0.5
            X, Y = np.meshgrid(xs, ys)
            w0 = ((by - cyy) * (X - cxx) + (cxx - bx) * (Y - cyy)) / dnm
            w1 = ((cyy - ay) * (X - cxx) + (ax - cxx) * (Y - cyy)) / dnm
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if inside.any():
                sh_mask[y0:y1 + 1, x0:x1 + 1][inside] = 1.0
        # 软化：多次盒式模糊
        ksize = 9
        for _ in range(3):
            pad = ksize // 2
            padded = np.pad(sh_mask, pad, mode="edge")
            acc = np.zeros_like(sh_mask)
            for dy in range(ksize):
                for dx in range(ksize):
                    acc += padded[dy:dy + H2, dx:dx + W2]
            sh_mask = acc / (ksize * ksize)
        shadow_strength = 0.62
        gcol = gcol * (1.0 - shadow_strength * sh_mask[..., None])

    result = np.where(hit[..., None], gcol, ground)
    # 远处淡出到背景
    far = np.clip(1.0 - np.sqrt((px / 360.0) ** 2 + ((pz - 40.0) / 360.0) ** 2), 0.0, 1.0)
    fade = np.where(hit, 1.0, 0.0) * 0.35 + 0.65 * 1.0
    result = img * (1 - hit[..., None] * 0.92) + result * (hit[..., None] * 0.92)
    return result.astype(np.float32)


# ============================ 标注 / 输出 ============================
def load_font(size, bold=False):
    if Image is None:
        return None
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for c in candidates:
        try:
            if os.path.exists(c):
                return ImageFont.truetype(c, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def annotate(arr, p):
    """加 HUD / 标题 / 尺寸标注（Pillow 文字绘制）。"""
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    f_title = load_font(26, bold=True)
    f_sub = load_font(15)
    f_hud = load_font(17, bold=True)
    f_small = load_font(13)
    deriv = derive(p)

    # 左上角 HUD 卡片
    hud_lines = [
        ("参数 HUD", f_hud, (186, 230, 253)),
        ("底座宽 W = %.0f mm" % p["W"], f_small, (226, 232, 240)),
        ("底座深 D = %.0f mm" % p["D"], f_small, (226, 232, 240)),
        ("靠背后倾 θ = %.0f°" % p["TILT"], f_small, (226, 232, 240)),
        ("前挡边高 H = %.0f mm" % p["FRONT_H"], f_small, (226, 232, 240)),
        ("线槽宽 G = %.0f mm（居中，x = 0）" % p["SLOT"], f_small, (226, 232, 240)),
        ("左右挡边各 %.1f mm" % deriv["guard"], f_small, (134, 239, 172)),
    ]
    box_w, line_h = 268, 24
    box_h = 16 + line_h * len(hud_lines)
    draw.rounded_rectangle([28, 28, 28 + box_w, 28 + box_h], radius=12,
                           fill=(10, 18, 34, 205), outline=(51, 70, 100, 255))
    yy = 40
    for txt, font, col in hud_lines:
        draw.text((44, yy), txt, font=font, fill=col)
        yy += line_h

    # 标题（右上）
    title = "桌面手机支架"
    sub = "B3 · 参数化三维模型 · 软件离线渲染（未进行实体打印 / 承重测试）"
    tb = draw.textbbox((0, 0), title, font=f_title)
    draw.text((w - 36 - (tb[2] - tb[0]), 32), title, font=f_title, fill=(241, 245, 249))
    sb = draw.textbbox((0, 0), sub, font=f_sub)
    draw.text((w - 36 - (sb[2] - sb[0]), 68), sub, font=f_sub, fill=(148, 163, 184))

    # 底部说明
    footer = ("几何：底座 %.0f×%.0f×%.0f mm · 前挡边高 %.0f mm · 居中槽 %.0f mm · 线槽中心 x = 0 · 单侧挡边 (%.0f−%.0f)/2 = %.1f mm"
              % (p["W"], p["D"], p["BASE_T"], p["FRONT_H"], p["SLOT"], p["W"], p["SLOT"], deriv["guard"]))
    draw.text((36, h - 44), footer, font=f_sub, fill=(148, 163, 184))
    footer2 = ("渲染：make_stand.py 软件光栅化（z-buffer + 2×2 超采样 + Lambert 光照 + 投影阴影），不依赖浏览器。"
               " 模型为参数化分块几何，仅作造型展示。")
    draw.text((36, h - 22), footer2, font=f_small, fill=(100, 116, 139))
    # 几何注记（右上角小字，说明本视图能看到的结构）
    note = "靠背后倾 %.0f° · 前挡边居中留 %.0f mm 线槽（左右挡边各 %.1f mm）" % (p["TILT"], p["SLOT"], deriv["guard"])
    nb = draw.textbbox((0, 0), note, font=f_small)
    draw.text((w - 36 - (nb[2] - nb[0]), 100), note, font=f_small, fill=(127, 214, 255))
    return img


def make_render(out_path=OUT_PNG, params=None, width=1200, height=900, ssaa=2):
    p = dict(PARAMS if params is None else params)
    if Image is None:
        raise RuntimeError("缺少 Pillow，无法输出 PNG：%r" % (locals().get("_PIL_IMPORT_ERROR"),))
    arr, info, cam = render_scene(p, width=width, height=height, ssaa=ssaa)
    img = annotate(arr, p)
    img.save(out_path, optimize=True)
    return out_path, arr, info


# ============================ CLI ============================
def print_params(p):
    d = derive(p)
    print("PARAMS =", {k: p[k] for k in ("W", "D", "TILT", "FRONT_H", "SLOT")})
    print("单侧挡边 = (W - SLOT)/2 = (%.0f - %.0f)/2 = %.1f mm" % (p["W"], p["SLOT"], d["guard"]))
    print("线槽 x 范围 = [%.1f, %.1f]（中心 x = 0）" % (d["slot_x0"], d["slot_x1"]))
    print("左挡边 x 范围 = [%.1f, %.1f]；右挡边 x 范围 = [%.1f, %.1f]" %
          (d["left_guard"][0], d["left_guard"][1], d["right_guard"][0], d["right_guard"][1]))
    print("前挡边 x 两段：[-41, -10] 与 [10, 41]（槽宽 20 居中）")
    parts = build_boxes(p)
    for kind, q in parts:
        if kind == "box":
            print("  part %-12s x[%.1f, %.1f] y[%.1f, %.1f] z[%.1f, %.1f]" %
                  (q["name"], q["x0"], q["x1"], q["y0"], q["y1"], q["z0"], q["z1"]))
        else:
            # 倾斜靠背：打印真实世界坐标包围盒与倾角的几何证据
            v8, _ = part_corners_quads((kind, q))
            ys = [v[1] for v in v8]; zs = [v[2] for v in v8]
            print("  part %-12s（倾斜长方体，局部绕 X 后倾 %.0f°）x[%.1f, %.1f] y[%.1f, %.1f] z[%.1f, %.1f]" %
                  (q["name"], q["tiltDeg"], q["x0"], q["x1"], min(ys), max(ys), min(zs), max(zs)))
            top = [v for v in v8 if v[1] >= max(ys) - 1e-6]
            bot = [v for v in v8 if v[1] <= min(ys) + 1e-6]
            print("    靠背顶端 z ≈ %.2f（更靠后），底端 z ≈ %.2f；前后差 dz = %.2f mm（= BACK_H·sinθ）" %
                  (sum(v[2] for v in top) / len(top), sum(v[2] for v in bot) / len(bot),
                   (sum(v[2] for v in bot) / len(bot)) - (sum(v[2] for v in top) / len(top))))
    tris, _ = build_triangles(p)
    print("三角形数量 =", tris.shape[0], " 顶点范围 min=%s max=%s" % (tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)))
    print("（分块几何非流形：块与块拼接处的共享面重复，未做布尔合并/水密缝补）")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="B3 桌面手机支架：生成离线渲染图 PNG 与 STL（参数化几何）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python make_stand.py --all | python make_stand.py --render | python make_stand.py --stl | "
               "python make_stand.py --all --tilt 22 --slot 24 --suffix _22_24",
    )
    parser.add_argument("--all", action="store_true", help="生成 PNG + STL（默认行为）")
    parser.add_argument("--render", action="store_true", help="生成 支架渲染图.png")
    parser.add_argument("--stl", action="store_true", help="生成 手机支架.stl")
    parser.add_argument("--print-params", action="store_true", help="打印参数与几何校验")
    parser.add_argument("--preset", choices=["default", "22_24"], default="default", help="参数预设")
    parser.add_argument("--tilt", type=float, default=None, help="覆盖靠背后倾角（度）")
    parser.add_argument("--slot", type=float, default=None, help="覆盖线槽宽（mm）")
    parser.add_argument("--width", type=int, default=1200, help="渲染图宽（默认 1200）")
    parser.add_argument("--height", type=int, default=900, help="渲染图高（默认 900）")
    parser.add_argument("--ssaa", type=int, default=2, help="超采样倍数（1/2，默认 2）")
    parser.add_argument("--out-dir", default=None, help="输出目录（默认脚本所在目录）")
    parser.add_argument("--suffix", default="", help="文件名后缀，例如 _22_24")
    args = parser.parse_args(argv)

    p = dict(PRESETS[args.preset])
    if args.tilt is not None:
        p["TILT"] = args.tilt
    if args.slot is not None:
        p["SLOT"] = args.slot

    out_dir = args.out_dir or BASE_DIR
    os.makedirs(out_dir, exist_ok=True)
    png_path = os.path.join(out_dir, "支架渲染图%s.png" % args.suffix)
    stl_path = os.path.join(out_dir, "手机支架%s.stl" % args.suffix)

    if args.print_params:
        print_params(p)
        if not (args.render or args.stl):
            return 0

    do_render = args.render or args.all or not (args.stl)
    do_stl = args.stl or args.all or not (args.render)

    if do_stl:
        n = write_stl(stl_path, p)
        tris, _ = build_triangles(p)
        print("已生成 STL：%s（%d 个三角形，%d 字节）" % (stl_path, n, os.path.getsize(stl_path)))
        print("  顶点范围：min=%s max=%s" % (np.round(tris.reshape(-1, 3).min(0), 2), np.round(tris.reshape(-1, 3).max(0), 2)))
    if do_render:
        path, arr, info = make_render(png_path, p, width=args.width, height=args.height, ssaa=args.ssaa)
        print("已生成渲染图：%s（%d×%d，三角形 %d，均值 %.1f，标准差 %.1f）"
              % (path, arr.shape[1], arr.shape[0], info["tris"], float(arr.mean()), float(arr.std())))
    print_params(p) if args.print_params else None
    return 0


if __name__ == "__main__":
    sys.exit(main())
