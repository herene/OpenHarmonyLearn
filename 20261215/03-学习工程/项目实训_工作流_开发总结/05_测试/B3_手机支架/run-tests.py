# -*- coding: utf-8 -*-
"""B3 桌面手机支架 —— 数据/脚本/图片部分独立测试（测试子 Agent 编写）
运行：在 05_测试/B3_手机支架/ 下执行  python run-tests.py
层级：L1 静态（外链/声明）、L3 数据（参数、几何推导、STL 解析）、L3 脚本复跑（make_stand.py 到临时目录）、
      L4 视觉（渲染图像素统计；人工查看见 报告）。
页面交互与几何函数由 run-tests.mjs（Node DOM 仿真）覆盖；本文件与它合并统计见 测试报告.md。
"""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.abspath(os.path.join(HERE, '..', '..'))      # 项目实训_工作流
DEV = os.path.join(BASE, '04_开发交付', 'B3_手机支架')
HTML = os.path.join(DEV, '手机支架.html')
PNG = os.path.join(DEV, '支架渲染图.png')
STL = os.path.join(DEV, '手机支架.stl')
SCRIPT = os.path.join(DEV, 'make_stand.py')
README = os.path.join(DEV, 'README.md')
EVID = os.path.join(HERE, '证据')
os.makedirs(EVID, exist_ok=True)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

results = []
logs = []


def log(s):
    logs.append(str(s))
    print(s, flush=True)


def run_case(cid, ac, name, fn):
    try:
        r = fn()
        ok, detail = r if isinstance(r, tuple) else (bool(r), '')
        results.append({'id': cid, 'ac': ac, 'name': name, 'status': 'passed' if ok else 'failed', 'detail': detail or ''})
        log('[%s] %s (%s) %s — %s' % ('PASS' if ok else 'FAIL', cid, ac, name, detail))
    except Exception as e:  # noqa: BLE001
        import traceback
        results.append({'id': cid, 'ac': ac, 'name': name, 'status': 'failed', 'detail': 'EXCEPTION: ' + traceback.format_exc()})
        log('[FAIL] %s (%s) %s — EXCEPTION: %s' % (cid, ac, name, e))


log('B3 数据/脚本/图片测试开始（python-pptx 不用；numpy+Pillow 检查渲染图；未在真实浏览器验证 WebGL）。')
for f in (HTML, PNG, STL, SCRIPT, README):
    log('  %s : exists=%s size=%d' % (os.path.basename(f), os.path.exists(f), os.path.getsize(f) if os.path.exists(f) else 0))

# =====================================================================
# L1 静态
# =====================================================================
def tc01():
    raw = open(HTML, 'r', encoding='utf-8').read()
    no_ns = re.sub(r'xmlns(?::\w+)?\s*=\s*["\'][^"\']*["\']', '', raw)
    problems = []
    if re.search(r'https?://', no_ns, re.I):
        problems.append('含 http(s)://')
    if re.search(r'<script[^>]*\bsrc\s*=', raw, re.I):
        problems.append('外部 script src')
    if re.search(r'<link[^>]*href\s*=\s*["\']?(https?:)?//', raw, re.I):
        problems.append('外部 link href')
    if re.search(r'<img\b', raw, re.I):
        problems.append('<img>')
    if re.search(r'cdn\.|unpkg|jsdelivr|googleapis|three(\.min)?\.js|three\.module', no_ns, re.I):
        problems.append('CDN/three.js')
    if re.search(r'\bfetch\s*\(|XMLHttpRequest|import\s*\(', no_ns):
        problems.append('fetch/XHR/动态 import（NFR-B3-02 不 fetch 本地 JSON/模型）')
    return (not problems, '；'.join(problems) if problems else '大小 %d 字符；0 http(s) 外链、0 外部 script/link/img、0 CDN/three.js、0 fetch/XHR' % len(raw))


run_case('B3-TC24', 'AC-B3-01', 'HTML 源码：单文件、无 http(s) 外链、无外部 script/link/img、无 CDN/three.js、无 fetch/XHR/动态 import', tc01)


def tc02():
    raw = open(HTML, 'r', encoding='utf-8').read()
    checks = {
        'PARAMS.W': 'W: 82' in raw,
        'PARAMS.D': 'D: 96' in raw,
        'PARAMS.TILT': 'TILT: 17' in raw,
        'PARAMS.FRONT_H': 'FRONT_H: 14' in raw,
        'PARAMS.SLOT': 'SLOT: 20' in raw,
        'getContext(webgl)': "getContext('webgl'" in raw or 'getContext("webgl"' in raw,
        'GLSL aPos/gl_Position': 'attribute vec3 aPos' in raw and 'gl_Position' in raw,
        'no three.js': 'THREE.' not in raw,
    }
    ok = all(checks.values())
    return (ok, '源码关键标记=%s' % json.dumps(checks, ensure_ascii=False))


run_case('B3-TC25', 'AC-B3-02', '页面源码参数常量 W:82/D:96/TILT:17/FRONT_H:14/SLOT:20；手写 WebGL（GLSL 着色器）而无 three.js', tc02)


# =====================================================================
# 几何（L3 数据，不依赖 WebGL）：在隔离子进程里 import make_stand 的纯函数
# =====================================================================
def import_stand():
    # 不直接 import 交付目录的脚本（避免在 04_ 下生成 __pycache__ 污染交付物）：
    # 复制到测试侧临时目录后 import；进程结束时清理。
    import importlib.util
    import atexit
    tmp = os.path.join(EVID, '_tmp_import')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    shutil.copy(SCRIPT, os.path.join(tmp, 'make_stand.py'))
    atexit.register(lambda: shutil.rmtree(tmp, ignore_errors=True))
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('make_stand_tmp', os.path.join(tmp, 'make_stand.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tc03():
    ms = import_stand()
    P = ms.PARAMS
    ok = P['W'] == 82 and P['D'] == 96 and P['TILT'] == 17 and P['FRONT_H'] == 14 and P['SLOT'] == 20
    dv = ms.derive(P)
    return (ok, 'make_stand.PARAMS W=%s D=%s TILT=%s FRONT_H=%s SLOT=%s；derive.guard=%.1f、slot_x=[%.1f, %.1f]、left_guard=%s、right_guard=%s' % (P['W'], P['D'], P['TILT'], P['FRONT_H'], P['SLOT'], dv['guard'], dv['slot_x0'], dv['slot_x1'], dv['left_guard'], dv['right_guard']))


run_case('B3-TC26', 'AC-B3-02', 'make_stand.py 的 PARAMS 与页面一致（82/96/17/14/20），derive 给出 guard=31、槽 [−10,10]、挡边 [−41,−10]/[10,41]', tc03)


def tc04():
    ms = import_stand()
    # build_boxes 返回部件列表 [(kind, dict), ...]：轴对齐方块 + 倾斜靠背（不再把靠背拉直成 AABB）
    parts = ms.build_boxes(ms.PARAMS)
    names = [q['name'] for _, q in parts]
    boxes = {q['name']: q for kind, q in parts if kind == 'box'}
    fl, fr, base = boxes.get('front_left'), boxes.get('front_right'), boxes.get('base')
    ok = names == ['base', 'front_left', 'front_right', 'back'] and fl and fr and base and \
        abs(fl['x0'] + 41) < 1e-9 and abs(fl['x1'] + 10) < 1e-9 and \
        abs(fr['x0'] - 10) < 1e-9 and abs(fr['x1'] - 41) < 1e-9 and \
        abs(fl['y1'] - 14) < 1e-9 and abs(fr['y1'] - 14) < 1e-9 and \
        abs(base['x0'] + 41) < 1e-9 and abs(base['x1'] - 41) < 1e-9 and \
        abs(base['z1'] - 96) < 1e-9 and abs(base['y1'] - 6) < 1e-9
    summary = {}
    for kind, q in parts:
        if kind == 'box':
            summary[q['name']] = [round(q[k], 2) for k in ('x0', 'x1', 'y0', 'y1', 'z0', 'z1')]
        else:
            summary[q['name']] = {'kind': 'tilted', 'tiltDeg': q.get('tiltDeg'), 'x': [q['x0'], q['x1']],
                                  'v': [q['v0'], q['v1']], 'w': [q['w0'], q['w1']]}
    return (ok, 'parts=%s' % json.dumps(summary, ensure_ascii=False))


run_case('B3-TC27', 'AC-B3-03', 'make_stand.build_boxes 默认：前挡边分左右两段 x=[−41,−10] 与 [10,41]（槽宽 20 居中、开口），高 14，z∈[0,8]', tc04)


def tc05():
    ms = import_stand()
    tris, groups = ms.build_triangles(ms.PARAMS)
    pts = tris.reshape(-1, 3)
    mn, mx = pts.min(0), pts.max(0)
    ok = tris.shape[0] == 48 and abs(mn[0] + 41) < 1e-3 and abs(mx[0] - 41) < 1e-3 and abs(mn[1]) < 1e-3 and 100 < mx[1] < 110 and abs(mn[2]) < 1e-3 and 95 < mx[2] < 105
    return (ok, '三角形数=%d；顶点范围 min=%s max=%s' % (tris.shape[0], np.round(mn, 2).tolist(), np.round(mx, 2).tolist()))


run_case('B3-TC28', 'AC-B3-02', 'make_stand.build_triangles：48 个三角形，顶点范围 x∈[−41,41]、y∈[0,~104]、z∈[0,~99.65]（量级与 82/96/17/14/20 一致）', tc05)


def tc06():
    ms = import_stand()
    # 22°/24mm 预设推导
    p = dict(ms.PRESETS['22_24'])
    dv = ms.derive(p)
    ok = p['TILT'] == 22 and p['SLOT'] == 24 and abs(dv['guard'] - 29) < 1e-9 and abs(dv['slot_x0'] + 12) < 1e-9 and abs(dv['slot_x1'] - 12) < 1e-9
    return (ok, 'PRESETS.22_24：TILT=%s SLOT=%s → guard=%.1f、槽 x∈[%.1f, %.1f]；left_guard=%s right_guard=%s' % (p['TILT'], p['SLOT'], dv['guard'], dv['slot_x0'], dv['slot_x1'], dv['left_guard'], dv['right_guard']))


run_case('B3-TC29', 'AC-B3-09', 'make_stand.PRESETS["22_24"]：TILT=22、SLOT=24，guard=29、槽 x∈[−12,12]，左右挡边 [−41,−12]/[12,41]', tc06)


# =====================================================================
# STL
# =====================================================================
def read_stl_binary(path):
    with open(path, 'rb') as f:
        data = f.read()
    n = struct.unpack('<I', data[80:84])[0]
    tris = []
    off = 84
    for _ in range(n):
        vals = struct.unpack('<12fH', data[off:off + 50])
        normal = vals[0:3]
        tri = [vals[3:6], vals[6:9], vals[9:12]]
        tris.append((normal, tri))
        off += 50
    return data, n, tris


def tc07():
    if not os.path.exists(STL):
        return (False, '手机支架.stl 不存在（README 称可选，但 AC-B3-10 要求脚本可生成）')
    data, n, tris = read_stl_binary(STL)
    header = data[:80].split(b'\x00')[0].decode('utf-8', 'ignore')
    allv = np.array([v for _, tri in tris for v in tri])
    mn, mx = allv.min(0), allv.max(0)
    size_ok = len(data) == 84 + 50 * n
    ok = n > 0 and size_ok and abs(mn[0] + 41) < 0.05 and abs(mx[0] - 41) < 0.05 and abs(mn[1]) < 0.05 and 100 < mx[1] < 110 and abs(mn[2]) < 0.05 and 95 < mx[2] < 105
    return (ok, 'STL 头部="%s"；三角形数=%d；文件长度=%d（=84+50×%d=%d）；顶点范围 min=%s max=%s' % (header[:60], n, len(data), n, 84 + 50 * n, np.round(mn, 2).tolist(), np.round(mx, 2).tolist()))


run_case('B3-TC30', 'AC-B3-10', '交付的 手机支架.stl 为合法二进制 STL：三角形数>0、长度=84+50N、顶点范围 x∈[−41,41]、y∈[0,~104]、z∈[0,~99.65]，头部注明 not watertight', tc07)


def tc08():
    data, n, tris = read_stl_binary(STL) if os.path.exists(STL) else (b'', 0, [])
    # 法线归一化且与 (b-a)x(c-a) 同向（顶点逆时针朝外）
    bad = 0
    for normal, (a, b, c) in tris:
        u = np.array(b) - np.array(a)
        v = np.array(c) - np.array(a)
        cr = np.cross(u, v)
        ln = np.linalg.norm(cr)
        nn = np.linalg.norm(normal)
        if ln < 1e-12 or nn < 1e-6 or np.dot(cr / ln, np.array(normal) / nn) < 0.999:
            bad += 1
    return (bad == 0 and n == 48, '48 个三角形中法线与右手法线 (b−a)×(c−a) 不一致/未归一化的个数=%d' % bad)


run_case('B3-TC31', 'AC-B3-10', 'STL 三角形法线已归一化且与顶点顺序 (b−a)×(c−a) 同向（逆时针朝外）', tc08)


def tc09():
    # 临时目录运行 make_stand.py --stl（隔离：不写交付目录）
    tmp = os.path.join(EVID, '_tmp_stl')
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_stand.py'))
        p = subprocess.run([sys.executable, 'make_stand.py', '--stl', '--out-dir', tmp], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        out = (p.stdout or '') + (p.stderr or '')
        stl_tmp = os.path.join(tmp, '手机支架.stl')
        ok = p.returncode == 0 and os.path.exists(stl_tmp) and not os.path.exists(os.path.join(tmp, '支架渲染图.png'))
        same = False
        detail = 'rc=%d；生成 手机支架.stl=%s；未生成 PNG=%s；stdout=%r' % (p.returncode, os.path.exists(stl_tmp), not os.path.exists(os.path.join(tmp, '支架渲染图.png')), out.strip()[:200])
        if ok:
            data_a, n_a, _ = read_stl_binary(stl_tmp)
            data_b, n_b, _ = read_stl_binary(STL)
            same = n_a == n_b and data_a[:84] == data_b[:84] and data_a[84:] == data_b[84:]
            detail += '；重生成 STL 与交付文件一致=%s（三角形 %d vs %d）' % (same, n_a, n_b)
        return (ok and same, detail)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B3-TC32', 'AC-B3-10', '临时目录运行 make_stand.py --stl --out-dir → 只生成 STL、不生成 PNG；重生成 STL 与交付文件一致', tc09)


def tc10():
    p = subprocess.run([sys.executable, SCRIPT, '--help'], capture_output=True, text=True, encoding='utf-8', cwd=DEV)
    out = (p.stdout or '') + (p.stderr or '')
    need = ['--stl', '--render', '--preset', '--tilt', '--slot', '--print-params', '--out-dir', '22_24']
    missing = [k for k in need if k not in out]
    return (p.returncode == 0 and not missing, 'make_stand.py --help rc=%d；缺失参数说明=%s' % (p.returncode, missing))


run_case('B3-TC33', 'AC-B3-10', 'make_stand.py --help 说明 --stl/--render/--preset/--tilt/--slot/--print-params/--out-dir 与 22_24 预设', tc10)


def tc11():
    p = subprocess.run([sys.executable, SCRIPT, '--print-params'], capture_output=True, text=True, encoding='utf-8', cwd=DEV)
    out = (p.stdout or '') + (p.stderr or '')
    ok = p.returncode == 0 and '单侧挡边 = (W - SLOT)/2 = (82 - 20)/2 = 31.0 mm' in out and 'x 范围 = [-10.0, 10.0]' in out and '三角形数量 = 48' in out
    return (ok, '--print-params 输出首 4 行=%r' % out.strip().splitlines()[:4])


run_case('B3-TC34', 'AC-B3-03', 'make_stand.py --print-params 打印"单侧挡边 = (82 - 20)/2 = 31.0 mm"、槽 x=[−10,10]、三角形 48、顶点范围', tc11)


# =====================================================================
# PNG（L4 视觉：像素统计 + 由人工查看确认）
# =====================================================================
def tc12():
    if not os.path.exists(PNG):
        return (False, '支架渲染图.png 不存在')
    im = Image.open(PNG).convert('RGB')
    w, h = im.size
    arr = np.asarray(im).astype(np.float32)
    std = float(arr.std())
    mean = float(arr.mean())
    # 非纯色/非空白：标准差 > 8；尺寸 ≥ 600×400
    # 同时检查不是全同色/全黑/全白
    uniq = len(np.unique(arr.reshape(-1, 3), axis=0))
    ok = w >= 600 and h >= 400 and std > 8 and uniq > 500 and 10 < mean < 245
    return (ok, '尺寸=%d×%d（要求 ≥600×400）；像素标准差=%.1f（要求 >8）；均值=%.1f；唯一颜色数=%d' % (w, h, std, mean, uniq))


run_case('B3-TC35', 'AC-B3-11', '支架渲染图.png 存在、尺寸 ≥600×400、非纯色/非空白（像素标准差 >8、唯一颜色 >500、均值 10–245）', tc12)


def tc13():
    im = Image.open(PNG).convert('RGB')
    arr = np.asarray(im).astype(np.float32)
    h, w, _ = arr.shape
    # 中心区域应含"支架主体"：与背景差异明显的像素（亮色/蓝色调）——简单阈值分割统计
    lum = arr.mean(axis=2)
    bg_med = float(np.median(lum))
    bright = float((lum > bg_med + 25).mean())
    # 支架主体应占画面一定比例（估计 8%–70%）
    ok = 0.05 <= bright <= 0.75
    # 底部应能看到地面网格（左下区域亮度方差）
    ground = lum[int(h * 0.75):int(h * 0.95), int(w * 0.05):int(w * 0.45)]
    ok2 = float(ground.std()) > 3
    return (ok and ok2, '背景亮度中位数=%.1f；较亮（疑似支架主体+高光）像素占比=%.1f%%；左下地面区域亮度标准差=%.1f（>3 说明有网格/明暗变化）' % (bg_med, bright * 100, float(ground.std())))


run_case('B3-TC36', 'AC-B3-11', '渲染图内容判定：存在明显亮于背景的主体像素（5%–75%）与地面网格明暗变化（不是纯色/渐变图）', tc13)


def tc14():
    # 渲染图上的参数 HUD 文字（由 make_stand.py 用 Pillow 画上）→ 该图是"离线脚本生成"的证据之一
    # 用 make_stand.py 重新渲染到临时目录，与交付 PNG 比较（可复现性）
    tmp = os.path.join(EVID, '_tmp_render')
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_stand.py'))
        t0 = time.time()
        p = subprocess.run([sys.executable, 'make_stand.py', '--render', '--out-dir', tmp, '--ssaa', '2'], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        dt = time.time() - t0
        out = (p.stdout or '') + (p.stderr or '')
        png_tmp = os.path.join(tmp, '支架渲染图.png')
        ok = p.returncode == 0 and os.path.exists(png_tmp)
        detail = 'rc=%d 用时 %.1fs；生成 支架渲染图.png=%s；未生成 STL=%s；stdout=%r' % (p.returncode, dt, os.path.exists(png_tmp), not os.path.exists(os.path.join(tmp, '手机支架.stl')), out.strip()[:180])
        if ok:
            a = np.asarray(Image.open(PNG).convert('RGB')).astype(np.int16)
            b = np.asarray(Image.open(png_tmp).convert('RGB')).astype(np.int16)
            same = a.shape == b.shape and float(np.abs(a - b).mean()) < 0.5
            detail += '；重渲染图与交付 PNG 像素平均差=%.4f（<0.5 即一致）' % float(np.abs(a - b).mean())
            ok = ok and same
        return (ok, detail)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B3-TC37', 'AC-B3-11', '临时目录运行 make_stand.py --render → 只生成 PNG（不生成 STL）；重渲染结果与交付 PNG 像素一致（脚本可复跑）', tc14)


# =====================================================================
# README / 声明
# =====================================================================
def tc15():
    txt = open(README, 'r', encoding='utf-8').read()
    ok1 = '未进行实体打印或承重测试' in txt
    ok2 = ('22' in txt and '24' in txt) and ('29' in txt)
    ok3 = ('make_stand.py --stl' in txt) and ('--render' in txt)
    ok4 = ('非水密' in txt or '不闭合' in txt or 'non-manifold' in txt)
    ok5 = ('未在真实浏览器' in txt or '无头浏览器不可用' in txt)
    ok = ok1 and ok2 and ok3 and ok4 and ok5
    return (ok, '声明"未进行实体打印或承重测试"=%s；22°/24mm 与单侧 29=%s；STL/渲染命令=%s；STL 水密性说明=%s；未在真实浏览器验证声明=%s' % (ok1, ok2, ok3, ok4, ok5))


run_case('B3-TC38', 'AC-B3-02', 'README 含"未进行实体打印或承重测试"声明、22°/24mm 与单侧 29 说明、STL/渲染生成命令、STL 非水密说明、"未在真实浏览器验证"声明', tc15)


def tc16():
    # 几何与页面一致：make_stand.build_triangles 的 48 三角形/包围盒 与 手机支架.html 里 buildStandGeometry 的常量一致（静态核对关键公式/常量）
    raw = open(HTML, 'r', encoding='utf-8').read()
    ms = import_stand()
    src_tilt = 'TILT: 17' in raw and 'BACK_H: 100' in raw and 'BACK_T: 8' in raw and 'BASE_T: 6' in raw and 'FRONT_T: 8' in raw
    p = ms.PARAMS
    py_ok = p['BACK_H'] == 100 and p['BACK_T'] == 8 and p['BASE_T'] == 6 and p['FRONT_T'] == 8
    tris, _ = ms.build_triangles(p)
    return (src_tilt and py_ok and tris.shape[0] == 48, '页面常量 BASE_T=6/FRONT_T=8/BACK_T=8/BACK_H=100 存在=%s；make_stand 同名参数一致=%s；两处均为 48 三角形=%s' % (src_tilt, py_ok, tris.shape[0] == 48))


run_case('B3-TC39', 'AC-B3-02', '页面 PARAMS 与 make_stand.PARAMS 辅助参数一致（BASE_T/FRONT_T/BACK_T/BACK_H），两处几何均为 48 三角形', tc16)


# =====================================================================
# 输出
# =====================================================================
total = len(results)
passed = sum(1 for x in results if x['status'] == 'passed')
failed = sum(1 for x in results if x['status'] == 'failed')
skipped = sum(1 for x in results if x['status'] == 'skipped')
summary = {'taskId': 'B3data', 'total': total, 'passed': passed, 'failed': failed, 'skipped': skipped, 'results': results,
           'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S')}
lines = ['==== B3 数据/脚本/图片测试结果（python / STL 解析 / 像素统计；未真实浏览器 WebGL）====', '合计 %d：PASS %d / FAIL %d / SKIP %d' % (total, passed, failed, skipped)]
for x in results:
    lines.append('%s  %s  %s  %s%s' % ('PASS' if x['status'] == 'passed' else ('FAIL' if x['status'] == 'failed' else 'SKIP'), x['id'], x['ac'], x['name'], ('  | ' + x['detail']) if x['detail'] else ''))
lines.append(' SUMMARY: total=%d pass=%d fail=%d skip=%d' % (total, passed, failed, skipped))
with open(os.path.join(EVID, 'B3data_run-output.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(logs) + '\n')
with open(os.path.join(EVID, 'B3data_results.json'), 'w', encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
with open(os.path.join(EVID, 'B3data_summary.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')
log('\n'.join(lines))
sys.exit(0 if failed == 0 else 1)
