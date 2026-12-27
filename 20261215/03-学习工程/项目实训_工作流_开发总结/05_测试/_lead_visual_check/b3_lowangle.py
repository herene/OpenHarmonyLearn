import sys, os
sys.path.insert(0, r"F:\work\OpenHarmony\20261215\03-学习工程\项目实训_工作流_开发总结\04_开发交付\B3_手机支架")
import make_stand as M
import numpy as np, math
p = dict(M.PARAMS)
# 仅用于探索：近平面（斜视）看料槽与斜度
import types
orig = M.render_scene
def rs(P, width=800, height=600, ssaa=1, with_shadow=True):
    tris, groups = M.build_triangles(P)
    normals = M.face_normals(tris)
    yaw, pitch = math.radians(10.0), math.radians(8.0)
    dist = 430.0
    target = np.array([0.0, 40.0, 44.0])
    cam_dir = np.array([math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch)])
    eye = target + cam_dir*dist
    eye, s, u, f = M.look_at(eye, target, np.array([0.0,1.0,0.0]))
    W2,H2 = width, height
    focal = 1.05 * W2 * 0.62
    cx, cy = W2*0.52, H2*0.62
    base_colors = np.array([[0.36,0.56,0.72],[0.47,0.72,0.88],[0.47,0.72,0.88],[0.40,0.64,0.82]], dtype=np.float32)
    light_dir = np.array([-0.45,0.80,0.42]); light_dir/=np.linalg.norm(light_dir)
    bg = M.render_ground_and_shadow(tris, groups, P, eye, s, u, f, focal, cx, cy, W2, H2, light_dir, base_colors, with_shadow=False)
    flat = tris.reshape(-1,3)
    sx, sy, zc = M.project(flat, eye, s, u, f, focal, cx, cy)
    tris_screen = np.stack([sx,sy],axis=1).reshape(-1,3,2); tris_depth = zc.reshape(-1,3)
    color, zbuf = M.rasterize(tris_screen, tris_depth, normals, groups, W2, H2, base_colors, light_dir)
    mask = zbuf > -1e25
    out = bg.copy(); out[mask] = color[mask]
    return (np.clip(out,0,1)*255+0.5).astype(np.uint8), None, None
M.render_scene = rs
arr, info, cam = M.make_render(r"F:\work\OpenHarmony\20261215\03-学习工程\项目实训_工作流_开发总结\05_测试\_lead_visual_check\b3_low_angle.png", p, width=800, height=600, ssaa=1)
print("ok")
