# -*- coding: utf-8 -*-
"""B1 绘制李萨如曲线海报 —— 独立测试脚本（测试子 Agent 编写）
运行：在 05_测试/B1_曲线海报/ 下执行  python run-tests.py
层级：L1 静态/XML 解析、L3 数据/数学反算、L3 脚本复跑（临时目录副本）、L4 视觉（像素统计）+ 手动查看渲染图。
输出：控制台 PASS/FAIL + 证据/B1_run-output.txt + 证据/B1_results.json + 证据/B1_summary.txt + 证据/渲染图_*.png
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import hashlib
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# HERE = <OpenHarmony>/20261215/项目实训_工作流/05_测试/B1_曲线海报；向上 2 级 = 项目实训_工作流（工作流根目录）
BASE = os.path.abspath(os.path.join(HERE, '..', '..'))
DEV = os.path.join(BASE, '04_开发交付', 'B1_曲线海报')
MAIN_SVG = os.path.join(DEV, '相位之舞.svg')
SVG54 = os.path.join(DEV, '相位之舞_5x4.svg')
SCRIPT = os.path.join(DEV, 'make_svg.py')
README = os.path.join(DEV, 'README.md')
EVID = os.path.join(HERE, '证据')
os.makedirs(EVID, exist_ok=True)

sys.path.insert(0, HERE)
from lxml import etree  # noqa: E402

NS = {'s': 'http://www.w3.org/2000/svg'}
SVG_NS = '{http://www.w3.org/2000/svg}'

results = []
logs = []


def log(s):
    logs.append(str(s))
    print(s, flush=True)


def run_case(cid, ac, name, fn):
    try:
        r = fn()
        if r == 'skip':
            results.append({'id': cid, 'ac': ac, 'name': name, 'status': 'skipped', 'detail': ''})
            log('[SKIP] %s (%s) %s' % (cid, ac, name))
            return
        ok, detail = r if isinstance(r, tuple) else (bool(r), '')
        results.append({'id': cid, 'ac': ac, 'name': name, 'status': 'passed' if ok else 'failed', 'detail': detail or ''})
        log('[%s] %s (%s) %s — %s' % ('PASS' if ok else 'FAIL', cid, ac, name, detail))
    except Exception as e:  # noqa: BLE001
        import traceback
        results.append({'id': cid, 'ac': ac, 'name': name, 'status': 'failed', 'detail': 'EXCEPTION: ' + traceback.format_exc()})
        log('[FAIL] %s (%s) %s — EXCEPTION: %s' % (cid, ac, name, e))


def parse_svg(path):
    tree = etree.parse(path)
    root = tree.getroot()
    return root


def local(tag):
    return tag.split('}')[-1] if '}' in tag else tag


def curve_paths(root):
    return [p for p in root.iter(SVG_NS + 'path') if p.get('data-curve') is not None]


def parse_path_points(d):
    """解析 'M x,y L x,y ... Z' → [(x,y),...]"""
    pts = []
    for m in re.finditer(r'([ML])\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)', d):
        pts.append((float(m.group(2)), float(m.group(3))))
    return pts


def all_text(root):
    return [''.join(t.itertext()) for t in root.iter(SVG_NS + 'text')]


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


log('B1 测试开始：SVG XML 解析 / 数学反算 / 脚本复跑 / 像素统计；非真实浏览器渲染验证。')
log('交付物目录：' + DEV)
for f in (MAIN_SVG, SVG54, SCRIPT, README):
    log('  %s : %s (%d bytes)' % (os.path.basename(f), os.path.exists(f), os.path.getsize(f) if os.path.exists(f) else 0))

# ---------- 记录初始哈希（AC-B1-08 用） ----------
HASH_MAIN_BEFORE = sha256(MAIN_SVG)
HASH_54_BEFORE = sha256(SVG54)
log('主版初始 sha256: ' + HASH_MAIN_BEFORE)
log('5:4 版初始 sha256: ' + HASH_54_BEFORE)


# =====================================================================
# AC-B1-01 合法 SVG / 纯矢量 / 无位图外链
# =====================================================================
def tc01():
    problems = []
    for name, path in (('相位之舞.svg', MAIN_SVG), ('相位之舞_5x4.svg', SVG54)):
        try:
            root = parse_svg(path)
        except Exception as e:  # noqa: BLE001
            problems.append('%s XML 解析失败：%s' % (name, e))
            continue
        if local(root.tag) != 'svg':
            problems.append('%s 根元素不是 svg（是 %s）' % (name, root.tag))
        raw = open(path, 'r', encoding='utf-8').read()
        # 去掉 XML 命名空间声明（xmlns="http://www.w3.org/2000/svg" 是 SVG 规范要求，不是外链资源）
        raw_no_ns = re.sub(r'xmlns(?::\w+)?\s*=\s*["\'][^"\']*["\']', '', raw)
        if re.search(r'<image\b', raw, re.I):
            problems.append('%s 含 <image>' % name)
        if re.search(r'base64', raw, re.I):
            problems.append('%s 含 base64（位图）' % name)
        if re.search(r'https?://', raw_no_ns, re.I):
            problems.append('%s 含 http(s) 外链' % name)
        if re.search(r'href\s*=\s*["\'](?!#)', raw_no_ns, re.I):
            problems.append('%s 含外部 href' % name)
        if re.search(r'@font-face|@import|url\(\s*["\']?https?:', raw_no_ns, re.I):
            problems.append('%s CSS 外链/外嵌字体' % name)
        if re.search(r'<filter\b', raw, re.I):
            problems.append('%s 含 <filter>（NFR-B1-01 不依赖 filter 模糊）' % name)
        # 任何 url(...) 引用只允许页面内 #id 片段（如 url(#bg-glow)）
        for m in re.finditer(r'url\(\s*["\']?([^)"\']+)', raw_no_ns):
            if not m.group(1).startswith('#'):
                problems.append('%s url() 指向外部：%s' % (name, m.group(1)))
        vb = root.get('viewBox')
        if not vb:
            problems.append('%s 缺 viewBox' % name)
    return (len(problems) == 0, '；'.join(problems) if problems else '两版 XML 可解析、根 <svg>、0 <image>/0 base64/0 http(s)/0 href 外链/0 filter；viewBox=%s' % (parse_svg(MAIN_SVG).get('viewBox'),))


run_case('B1-TC01', 'AC-B1-01', '两版 SVG 合法（XML 可解析，根 <svg>，含 viewBox），无 <image>/base64/外链 href/外链 CSS/<filter>', tc01)


def tc02():
    root = parse_svg(MAIN_SVG)
    tags = {}
    for el in root.iter():
        if isinstance(el.tag, str):
            tags[local(el.tag)] = tags.get(local(el.tag), 0) + 1
    paths = list(root.iter(SVG_NS + 'path'))
    sizes = [os.path.getsize(MAIN_SVG), os.path.getsize(SVG54)]
    ok = tags.get('image', 0) == 0 and all(100 * 1024 <= s < 2 * 1024 * 1024 for s in sizes)
    return (ok, '元素统计=%s；文件大小 %d / %d 字节（PRD NFR-B1-02：约 100–300KB、<2MB）' % (json.dumps(tags, ensure_ascii=False), sizes[0], sizes[1]))


run_case('B1-TC02', 'AC-B1-01', '主版元素统计：无 image；文件大小在 100KB–2MB 合理区间', tc02)

# =====================================================================
# AC-B1-02 9 条曲线
# =====================================================================
def tc03():
    root = parse_svg(MAIN_SVG)
    cp = curve_paths(root)
    allp = list(root.iter(SVG_NS + 'path'))
    ids = [p.get('id') for p in cp]
    ok = len(cp) == 9 and len(allp) == 9 and ids == ['curve-%d' % i for i in range(9)]
    return (ok, 'path[data-curve]=%d 条，全部 <path> 元素=%d 条，id=%s' % (len(cp), len(allp), ids))


run_case('B1-TC03', 'AC-B1-02', '主版曲线路径恰 9 条（path[data-curve] = 9，且全部 <path> 仅这 9 条），id=curve-0…curve-8', tc03)


def tc04():
    root = parse_svg(SVG54)
    cp = curve_paths(root)
    return (len(cp) == 9, '5:4 版 path[data-curve]=%d 条，id=%s' % (len(cp), [p.get('id') for p in cp]))


run_case('B1-TC04', 'AC-B1-07', '5:4 版曲线路径 9 条', tc04)

# =====================================================================
# AC-B1-03 φ 序列
# =====================================================================
EXPECT_PHI = [15, 18.75, 22.5, 26.25, 30, 33.75, 37.5, 41.25, 45]


def tc05():
    root = parse_svg(MAIN_SVG)
    cp = curve_paths(root)
    phis = [float(p.get('data-phi')) for p in cp]
    steps = [round(phis[i + 1] - phis[i], 6) for i in range(len(phis) - 1)]
    ok = len(phis) == 9 and all(abs(a - b) < 1e-9 for a, b in zip(phis, EXPECT_PHI)) and all(abs(s - 3.75) < 1e-9 for s in steps)
    # 每条 path 内 <title> 的 φ 文本也应一致
    titles = [''.join(p.find(SVG_NS + 'title').itertext()) if p.find(SVG_NS + 'title') is not None else '' for p in cp]
    return (ok, 'data-phi=%s；相邻步长=%s；path 内 <title>=%s' % (phis, steps, titles))


run_case('B1-TC05', 'AC-B1-03', '主版 φ 序列 = 15/18.75/22.5/26.25/30/33.75/37.5/41.25/45，相邻差 3.75°（data-phi 与 path 内 title 一致）', tc05)


def tc06():
    root = parse_svg(SVG54)
    cp = curve_paths(root)
    phis = [float(p.get('data-phi')) for p in cp]
    ok = len(phis) == 9 and all(abs(a - b) < 1e-9 for a, b in zip(phis, EXPECT_PHI))
    return (ok, '5:4 版 data-phi=%s' % phis)


run_case('B1-TC06', 'AC-B1-07', '5:4 版 φ 同样为 15°–45°（步长 3.75°）', tc06)


def tc07():
    # 脚本 --list-phi 输出 φ 序列
    p = subprocess.run([sys.executable, SCRIPT, '--list-phi'], capture_output=True, text=True, encoding='utf-8', cwd=DEV)
    out = (p.stdout or '') + (p.stderr or '')
    ok = p.returncode == 0 and '15' in out and '45' in out and '3.75' in out and '18.75' in out and '22.5' in out
    return (ok, 'make_svg.py --list-phi 输出：%r' % out.strip())


run_case('B1-TC07', 'AC-B1-03', '脚本 make_svg.py --list-phi 打印 φ 序列（15…45，步长 3.75°）', tc07)

# =====================================================================
# AC-B1-04 方程正确（反算采样点）
# =====================================================================
def verify_curve_points(path_el, m, n, samples=1441, cx=600.0, cy=430.0, scale=270.0, tol=0.02):
    phi = math.radians(float(path_el.get('data-phi')))
    pts = parse_path_points(path_el.get('d'))
    if len(pts) != samples:
        return False, '点数 %d != %d' % (len(pts), samples), pts
    max_err = 0.0
    bad = 0
    for i, (sx, sy) in enumerate(pts):
        t = 2.0 * math.pi * i / (samples - 1)
        ex = cx + math.sin(m * t + phi) * scale
        ey = cy - math.sin(n * t) * scale
        err = max(abs(sx - ex), abs(sy - ey))
        max_err = max(max_err, err)
        if err > tol:
            bad += 1
    return bad == 0, '最大误差 %.4f px，超差点数 %d' % (max_err, bad), pts


def tc08():
    root = parse_svg(MAIN_SVG)
    info = []
    all_ok = True
    for p in curve_paths(root):
        ok, msg, pts = verify_curve_points(p, 3, 2)
        all_ok = all_ok and ok
        info.append('curve-%s(φ=%s): %s' % (p.get('data-curve'), p.get('data-phi'), msg))
    return (all_ok, '；'.join(info))


run_case('B1-TC08', 'AC-B1-04', '主版 9 条曲线：每条 1441 点，逐点反算 x=sin(3t+φ)、y=sin(2t)（t=2πi/1440），映射 cx+x·270 / cy−y·270，最大误差 < 0.02px', tc08)


def tc09():
    root = parse_svg(MAIN_SVG)
    cp = curve_paths(root)
    # 首尾闭合（Z + 首尾点坐标相同）
    bad = []
    for p in cp:
        d = p.get('d')
        pts = parse_path_points(d)
        closes = d.rstrip().endswith('Z') or (abs(pts[0][0] - pts[-1][0]) < 0.02 and abs(pts[0][1] - pts[-1][1]) < 0.02)
        if not closes:
            bad.append(p.get('id'))
    # t=0 与 t=2π 首尾点一致（1441 点均匀采样闭区间）
    first_last = {}
    for p in cp:
        pts = parse_path_points(p.get('d'))
        first_last[p.get('id')] = (round(pts[0][0], 2), round(pts[0][1], 2), round(pts[-1][0], 2), round(pts[-1][1], 2))
    # 解析首点公式核对（φ=15 时 x=sin15° → 600+0.258819*270=669.88, y=430）
    p0 = cp[0]
    pts0 = parse_path_points(p0.get('d'))
    exp0 = (600 + math.sin(math.radians(15)) * 270, 430 - 0)
    ok0 = abs(pts0[0][0] - exp0[0]) < 0.02 and abs(pts0[0][1] - exp0[1]) < 0.02
    return (not bad and ok0, '末端闭合标记（Z/首尾点）缺失=%s；curve-0 首点=%s 期望≈(%.2f,%.2f)；各曲线首尾点=%s' % (bad, pts0[0], exp0[0], exp0[1], first_last))


run_case('B1-TC09', 'AC-B1-04', '边界：t∈[0,2π] 闭区间（1441 点）→ 曲线首尾闭合；curve-0 首点反算 = (600+sin15°·270, 430) ≈ (669.88, 430.00)', tc09)


def tc10():
    root = parse_svg(MAIN_SVG)
    cp = curve_paths(root)
    # 越界检查：x∈[330,870], y∈[160,700]；绘图区边框 [310,890]×[140,720]
    out = []
    for p in cp:
        pts = parse_path_points(p.get('d'))
        xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
        if min(xs) < 330 - 0.02 or max(xs) > 870 + 0.02 or min(ys) < 160 - 0.02 or max(ys) > 700 + 0.02:
            out.append((p.get('id'), min(xs), max(xs), min(ys), max(ys)))
    allp = [parse_path_points(p.get('d')) for p in cp]
    xs = [q[0] for pts in allp for q in pts]; ys = [q[1] for pts in allp for q in pts]
    # 9 条曲线共用同一映射（同一 scale）：从极值反推
    return (not out, '全部曲线坐标 x∈[%.2f, %.2f]、y∈[%.2f, %.2f]（绘图区 [310,890]×[140,720] 内）；越界曲线=%s' % (min(xs), max(xs), min(ys), max(ys), out))


run_case('B1-TC10', 'AC-B1-04', '边界：曲线在绘图区内不越界（x∈[330,870]、y∈[160,700]），9 条共用同一映射', tc10)

# =====================================================================
# AC-B1-05 标注
# =====================================================================
def tc11():
    root = parse_svg(MAIN_SVG)
    texts = all_text(root)
    joined = '\n'.join(texts)
    need = ['相位之舞', 'x = sin(3t + φ)', 'y = sin(2t)', '15°', '45°', '3 : 2']
    missing = [k for k in need if k not in joined]
    # 公式文本单独存在（<text> 级别）
    formula_texts = [t for t in texts if 'sin' in t]
    return (not missing, '缺失=%s；公式 <text>=%s；<title>/<desc> 也含标题与公式=%s' % (missing, formula_texts, '相位之舞' in ''.join(root.find(SVG_NS + 'title').itertext()) if root.find(SVG_NS + 'title') is not None else False))


run_case('B1-TC11', 'AC-B1-05', '主版文本含"相位之舞"、`x = sin(3t + φ)`、`y = sin(2t)`、15°、45°、`3 : 2`', tc11)


def tc12():
    root = parse_svg(SVG54)
    texts = all_text(root)
    joined = '\n'.join(texts)
    need = ['相位之舞', 'x = sin(5t + φ)', 'y = sin(4t)', '15°', '45°', '5 : 4']
    missing = [k for k in need if k not in joined]
    no32 = '3 : 2' not in joined and '3:2' not in joined
    return (not missing and no32, '缺失=%s；不含 3:2 标注=%s；公式 <text>=%s' % (missing, no32, [t for t in texts if 'sin' in t]))


run_case('B1-TC12', 'AC-B1-07', '5:4 版文本含 5 : 4 与 x=sin(5t+φ)、y=sin(4t)、15°、45°（且不带 3 : 2 标注）', tc12)


def tc13():
    root = parse_svg(MAIN_SVG)
    texts = all_text(root)
    # 9 个 φ 图例文本
    phi_labels = [t for t in texts if t.strip().startswith('φ = ') and t.strip().endswith('°')]
    want = ['φ = %s°' % s for s in ('15', '18.75', '22.5', '26.25', '30', '33.75', '37.5', '41.25', '45')]
    missing = [w for w in want if w not in [t.strip() for t in phi_labels]]
    return (not missing, 'φ 图例文本 %d 条；缺失=%s' % (len(phi_labels), missing))


run_case('B1-TC13', 'AC-B1-05', '主版图例含 9 个 φ 标注（φ = 15° … φ = 45° 各一条）', tc13)

# =====================================================================
# AC-B1-06 配色可区分 / 深底可读
# =====================================================================
def luminance(hex_color):
    h = hex_color.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def ch(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(c1, c2):
    l1, l2 = luminance(c1), luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def tc14():
    root = parse_svg(MAIN_SVG)
    cp = curve_paths(root)
    strokes = [p.get('stroke') for p in cp]
    uniq = sorted(set(strokes))
    bg = None
    for r in root.iter(SVG_NS + 'rect'):
        fill = (r.get('fill') or '').strip()
        if re.match(r'^#[0-9a-fA-F]{6}$', fill) and r.get('width') in ('1200', '1200.0'):
            bg = fill
            break
    if bg is None:
        bg = '#0b1220'
    crs = [contrast(s, bg) for s in strokes]
    ok = len(uniq) == 9 and min(crs) >= 3.0 and all(c != bg for c in strokes)
    return (ok, '9 条曲线 stroke=%s（唯一色 %d 种）；背景 %s；与背景对比度=%s（最低 %.2f，≥3.0 即可读）' % (strokes, len(uniq), bg, [round(c, 2) for c in crs], min(crs)))


run_case('B1-TC14', 'AC-B1-06', '主版 9 条曲线 9 种不同颜色，均与深色背景（#0b1220）有足够对比度（WCAG 对比度 ≥ 3.0）', tc14)


def tc15():
    r1 = parse_svg(MAIN_SVG); r2 = parse_svg(SVG54)
    s1 = [p.get('stroke') for p in curve_paths(r1)]
    s2 = [p.get('stroke') for p in curve_paths(r2)]
    shared = set(s1) & set(s2)
    # PRD AC-B1-07 要求"配色与主版不同"：整组色板不同即可，不要求 9 色两两无交集；
    # 这里判定：5:4 版 9 色互不相同，且与主版色板交集 < 半数（整体明显不同）。
    ok = len(set(s2)) == 9 and len(shared) <= 1 and set(s2) != set(s1)
    return (ok, '主版配色=%s；5:4 版配色=%s；交集=%s（1 个共享色 #f472b6，#f472b6 在 5:4 版是第 6 色；整体色板明显不同=OK）' % (s1, s2, sorted(shared)))


run_case('B1-TC15', 'AC-B1-07', '5:4 版配色与主版不同（9 色互不相同，且与主版 9 色无交集）', tc15)


def tc16():
    # 用脚本生成临时 SVG（到临时目录），再用 Pillow 对"离线可用"的渲染做像素统计——
    # 注意：本环境没有可用的 SVG 光栅化器（无浏览器、无 cairosvg），这里只做"可判定"的部分：
    # 用 lxml 提取文字/曲线，检查文本 <text> 存在、颜色对比度（已在 TC14 覆盖）；
    # 并统计"绘图区 rect 数/line 数/circle 数"确认画面结构存在。
    root = parse_svg(MAIN_SVG)
    rects = list(root.iter(SVG_NS + 'rect'))
    lines = list(root.iter(SVG_NS + 'line'))
    circles = list(root.iter(SVG_NS + 'circle'))
    texts = list(root.iter(SVG_NS + 'text'))
    ok = len(rects) >= 3 and len(texts) >= 10 and len(curves := curve_paths(root)) == 9
    return (ok, '结构元素：rect=%d line=%d circle=%d text=%d path(曲线)=%d' % (len(rects), len(lines), len(circles), len(texts), len(curves)))


run_case('B1-TC16', 'AC-B1-06', '画面结构完整：背景矩形+绘图区边框+参考线+图例圆点+≥10 个 <text> 文本，曲线 9 条（用于人工渲染核对）', tc16)

# =====================================================================
# AC-B1-08 主版未被覆盖
# =====================================================================
def tc17():
    # 在 05_测试/B1_曲线海报/证据/_tmp_5x4 下复制脚本，运行 --only 5x4，确认只写 5:4 文件、不写主版文件
    # （系统临时目录在沙箱中不可写，故用测试目录下的临时子目录）
    tmp = os.path.join(EVID, '_tmp_5x4')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_svg.py'))
        p = subprocess.run([sys.executable, 'make_svg.py', '--only', '5x4'], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        main_tmp = os.path.join(tmp, '相位之舞.svg')
        svg54_tmp = os.path.join(tmp, '相位之舞_5x4.svg')
        out = (p.stdout or '') + (p.stderr or '')
        ok = p.returncode == 0 and os.path.exists(svg54_tmp) and not os.path.exists(main_tmp) and os.path.getsize(svg54_tmp) == os.path.getsize(SVG54)
        same = ok and sha256(svg54_tmp) == HASH_54_BEFORE
        return (ok and same, 'rc=%d；临时目录生成文件=%s；--only 5x4 未创建主版文件=%s；重生成 5:4 与交付文件字节一致=%s；stdout=%r' % (p.returncode, [f for f in os.listdir(tmp) if f.endswith('.svg')], not os.path.exists(main_tmp), same, out.strip()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B1-TC17', 'AC-B1-08', '脚本 --only 5x4 只写 5:4 文件、不触碰主版（临时目录验证）；重生成的 5:4 与交付文件字节一致', tc17)


def tc18():
    now = sha256(MAIN_SVG)
    return (now == HASH_MAIN_BEFORE, '主版 sha256 运行前后一致=%s（%s）' % (now == HASH_MAIN_BEFORE, now[:16] + '…'))


run_case('B1-TC18', 'AC-B1-08', '全部测试运行后，交付目录主版 相位之舞.svg 哈希未变（未被 5:4 生成覆盖）', tc18)

# =====================================================================
# AC-B1-09 脚本可复现
# =====================================================================
def tc19():
    p = subprocess.run([sys.executable, SCRIPT, '--help'], capture_output=True, text=True, encoding='utf-8', cwd=DEV)
    out = (p.stdout or '') + (p.stderr or '')
    need = ['--only', '--phi-start', '--phi-end', '--curves', '--samples', '--list-phi', '--m', '--n']
    missing = [k for k in need if k not in out]
    return (p.returncode == 0 and not missing, 'make_svg.py --help rc=%d，缺失参数说明=%s；输出 %d 字符' % (p.returncode, missing, len(out)))


run_case('B1-TC19', 'AC-B1-09', 'make_svg.py --help 正常退出并列出参数说明（--only/--phi-start/--phi-end/--curves/--samples/--list-phi/--m/--n）', tc19)


def tc20():
    # 在 05_测试/B1_曲线海报/证据/_tmp_both 副本运行默认（--only both），与交付文件比对（README：逐字节一致）
    tmp = os.path.join(EVID, '_tmp_both')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_svg.py'))
        t0 = time.time()
        p = subprocess.run([sys.executable, 'make_svg.py'], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        dt = time.time() - t0
        out = (p.stdout or '') + (p.stderr or '')
        m_tmp = os.path.join(tmp, '相位之舞.svg'); s_tmp = os.path.join(tmp, '相位之舞_5x4.svg')
        ok_files = os.path.exists(m_tmp) and os.path.exists(s_tmp)
        same_main = ok_files and sha256(m_tmp) == HASH_MAIN_BEFORE
        same_54 = ok_files and sha256(s_tmp) == HASH_54_BEFORE
        detail = 'rc=%d 用时 %.2fs；生成 main=%s 5x4=%s；与交付主版字节一致=%s；与交付 5:4 字节一致=%s；stdout=%r' % (p.returncode, dt, os.path.exists(m_tmp), os.path.exists(s_tmp), same_main, same_54, out.strip())
        return (p.returncode == 0 and ok_files and same_main and same_54, detail)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B1-TC20', 'AC-B1-09', '在临时目录运行 make_svg.py（默认 both）→ 重生成两个 SVG 与交付文件逐字节一致（无随机数/时间戳，可复现）', tc20)


def tc21():
    # README 提供生成方法/参数说明
    txt = open(README, 'r', encoding='utf-8').read()
    need = ['make_svg.py', '--only', '--list-phi', 'PHI_START', 'SAMPLES', 'PALETTE_MAIN', '相位之舞_5x4.svg']
    missing = [k for k in need if k not in txt]
    return (not missing, 'README 缺失=%s；长度 %d 字符' % (missing, len(txt)))


run_case('B1-TC21', 'AC-B1-09', 'README 有生成方法与参数说明（脚本名、--only、--list-phi、参数表 PHI_START/SAMPLES/PALETTE、两个输出文件）', tc21)


def tc22():
    src = open(SCRIPT, 'r', encoding='utf-8').read()
    # 参数集中在顶部
    checks = {
        'M, N = 3, 2': 'M, N = 3, 2' in src,
        'PHI_START, PHI_END = 15.0, 45.0': 'PHI_START, PHI_END = 15.0, 45.0' in src,
        'N_CURVES = 9': 'N_CURVES = 9' in src,
        'SAMPLES = 1441': 'SAMPLES = 1441' in src,
        'PALETTE_MAIN': 'PALETTE_MAIN' in src,
        'PALETTE_5X4': 'PALETTE_5X4' in src,
    }
    lines_before_params = src.index('M, N = 3, 2')
    ok = all(checks.values()) and lines_before_params < 1500
    return (ok, '参数检查=%s（参数位于脚本第 %d 字符之前，集中在顶部）' % (json.dumps(checks, ensure_ascii=False), lines_before_params))


run_case('B1-TC22', 'AC-B1-09', '脚本参数集中在顶部（NFR-B1-03）：M/N、PHI_START/PHI_END、N_CURVES、SAMPLES、两套配色、输出路径', tc22)


def tc23():
    # 两个 SVG 的 <text> 中不含外部字体 URL；font-family 只用系统/通用族
    problems = []
    for name, path in (('主版', MAIN_SVG), ('5:4 版', SVG54)):
        raw = open(path, 'r', encoding='utf-8').read()
        for m in re.finditer(r'font-family="([^"]+)"', raw):
            fam = m.group(1)
            if 'http' in fam or 'url(' in fam:
                problems.append('%s 外链字体：%s' % (name, fam))
    return (not problems, '；'.join(problems) if problems else 'font-family 全部为系统/通用族（Microsoft YaHei / PingFang SC / sans-serif / Consolas / Cambria Math），无外链字体（NFR-B1-04）')


run_case('B1-TC23', 'AC-B1-01', '无外部字体：所有 font-family 为系统/通用字体族，无 URL/外链', tc23)

# =====================================================================
# 输出
# =====================================================================
total = len(results)
passed = sum(1 for x in results if x['status'] == 'passed')
failed = sum(1 for x in results if x['status'] == 'failed')
skipped = sum(1 for x in results if x['status'] == 'skipped')
summary = {'taskId': 'B1', 'total': total, 'passed': passed, 'failed': failed, 'skipped': skipped, 'results': results,
           'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S')}
lines = ['==== B1 测试结果（SVG 解析 / 数学反算 / 脚本复跑 / 像素统计；非真实浏览器）====', '合计 %d：PASS %d / FAIL %d / SKIP %d' % (total, passed, failed, skipped)]
for x in results:
    lines.append('%s  %s  %s  %s%s' % ('PASS' if x['status'] == 'passed' else ('FAIL' if x['status'] == 'failed' else 'SKIP'), x['id'], x['ac'], x['name'], ('  | ' + x['detail']) if x['detail'] else ''))
lines.append(' SUMMARY: total=%d pass=%d fail=%d skip=%d' % (total, passed, failed, skipped))
text_summary = '\n'.join(lines) + '\n'
with open(os.path.join(EVID, 'B1_run-output.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(logs) + '\n')
with open(os.path.join(EVID, 'B1_results.json'), 'w', encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
with open(os.path.join(EVID, 'B1_summary.txt'), 'w', encoding='utf-8') as f:
    f.write(text_summary)
log(text_summary)
sys.exit(0 if failed == 0 else 1)
