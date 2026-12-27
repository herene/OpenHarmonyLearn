# -*- coding: utf-8 -*-
"""B3 诊断视图：从"背侧下方"与"前侧"各渲一张，验证靠背 17° 斜角可见、线槽开口可见。"""
import sys, math
sys.path.insert(0, r"F:\work\OpenHarmony\20261215\03-学习工程\项目实训_工作流_开发总结\04_开发交付\B3_手机支架")
import make_stand as M
import numpy as np

p = dict(M.PARAMS)


def render_from(yaw_deg, pitch_deg, dist, target, out, width=900, height=650, ssaa=1):
    tris, groups = M.build_triangles(p)
    normals = M.face_normals(tris)
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    tgt = np.array(target, dtype=np.float64)
    cam_dir = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
    eye = tgt + cam_dir * dist
    eye, s, u, f = M.look_at(eye, tgt, np.array([0.0, 1.0, 0.0]))
    W2, H2 = width, height
    focal = 1.05 * W2 * 0.62
    cx, cy = W2 * 0.52, H2 * 0.60
    base_colors = np.array([[0.36, 0.56, 0.72], [0.47, 0.72, 0.88], [0.47, 0.72, 0.88], [0.40, 0.64, 0.82]], dtype=np.float32)
    light_dir = np.array([-0.45, 0.80, 0.42]); light_dir /= np.linalg.norm(light_dir)
    bg = M.render_ground_and_shadow(tris, groups, p, eye, s, u, f, focal, cx, cy, W2, H2, light_dir, base_colors, with_shadow=False)
    flat = tris.reshape(-1, 3)
    sx, sy, zc = M.project(flat, eye, s, u, f, focal, cx, cy)
    tris_screen = np.stack([sx, sy], axis=1).reshape(-1, 3, 2)
    tris_depth = zc.reshape(-1, 3)
    color, zbuf = M.rasterize(tris_screen, tris_depth, normals, groups, W2, H2, base_colors, light_dir)
    mask = zbuf > -1e25
    out_img = bg.copy(); out_img[mask] = color[mask]
    arr = (np.clip(out_img, 0, 1) * 255 + 0.5).astype(np.uint8)
    from PIL import Image
    Image.fromarray(arr).save(out)
    print("saved", out)


import os
here = os.path.dirname(os.path.abspath(__file__))
# 1) 背侧偏后上方：看清靠背从底端到顶端的倾斜 17°
render_from(20, 28, 360, [0, 36, 44], os.path.join(here, "b3_view_back.png"))
# 2) 纯正前方俯视（yaw=0，pitch 高）：越过靠背向下看，看清前挡边中间的 20mm 充电线槽开口
render_from(0, 62, 360, [0, 8, 12], os.path.join(here, "b3_view_front.png"))
