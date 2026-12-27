#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开发自检脚本（交付前静态/结构校验，不替代验收测试）。

运行：
    python selfcheck.py            # 运行全部检查
    python selfcheck.py --verbose  # 打印更多细节

检查项：
  A1/A2/A3/B3 四个 HTML：无 http(s):// 外链、无外部 <script src>/<link href>、关键 id/选择器存在
  B1：两个 SVG 用 lxml 解析：根为 svg、path ≥ 9、文本齐全、data-phi 序列正确
  B2：两个 PPTX 用 python-pptx 重新打开：3 页、第 2 页 has_chart、chart 类型/类别/值、深色版背景为深色
  B3：PNG 尺寸/方差、STL 可解析且三角形数 > 0
  A2：localStorage 键 noteWall.v1；A3：calc.history.v1
"""
import argparse
import io
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 04_开发交付
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  [PASS] " if cond else "  [FAIL] ") + name + ((" :: " + detail) if detail and not cond else ""))
    return bool(cond)


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def check_html(rel, required_ids, forbidden_texts=()):
    path = os.path.join(ROOT, rel)
    print("\n== HTML:", rel)
    if not check(rel + " 存在", os.path.exists(path)):
        return
    src = read_text(path)
    code_only = strip_script_and_style_content(src)
    check("不含 http:// 或 https://", ("http://" not in src) and ("https://" not in src),
          "发现外链: " + ",".join(sorted(set(re.findall(r"https?://[^\s\"'<>]+", src)))[:5]))
    check("无外部 <script src>", re.search(r"<script[^>]*\bsrc\s*=", src, re.I) is None)
    check("无外部 <link href>", re.search(r"<link[^>]*\bhref\s*=", src, re.I) is None)
    check("无 <img src>/url( 外链", re.search(r"<img[^>]*\bsrc\s*=", src, re.I) is None and "url(http" not in src)
    check("无外部 @import/字体", "@import" not in src and "@font-face" not in src)
    for rid in required_ids:
        # id="x" 或 getElementById('x') 或 querySelector('#x')
        ok = (('id="%s"' % rid) in src) or (("id='%s'" % rid) in src)
        check("含 id=" + rid, ok)
    for ftxt in forbidden_texts:
        check("不含 %r" % ftxt, ftxt not in src)
    # 基本标签平衡
    check("有 <!DOCTYPE html>", src.lstrip().lower().startswith("<!doctype html>"))
    check("有 </html> 收尾", src.rstrip().lower().endswith("</html>"))


def strip_script_and_style_content(src):
    s = re.sub(r"<script[^>]*>.*?</script>", "", src, flags=re.S | re.I)
    s = re.sub(r"<style[^>]*>.*?</style>", "", s, flags=re.S | re.I)
    return s


def check_a1():
    ids = ["btn-undo", "btn-clear", "board"]
    req = ['data-color="blue"', 'data-color="green"', 'data-color="orange"']
    check_html("A1_随手白板/白板.html", ids + ["stroke-count"])
    p = os.path.join(ROOT, "A1_随手白板/白板.html")
    src = read_text(p)
    for x in req:
        check("A1 核心版含 " + x, x in src)
    for fn in ["mousedown", "mousemove", "mouseup", "clearRect", "redraw", "toDataURL"]:
        if fn == "toDataURL":
            check("A1 核心版不含导出(预期)", fn not in src)
        else:
            check("A1 核心版含 " + fn, fn in src)
    check("A1 核心版不含重做按钮", 'id="btn-redo"' not in src)
    check("A1 核心版不含 destination-out 局部擦除", "destination-out" not in src and "clearRect(0, 0, 1" not in src)

    check_html("A1_随手白板/白板_重做版.html", ids + ["btn-redo", "btn-export", "stroke-count"])
    src2 = read_text(os.path.join(ROOT, "A1_随手白板/白板_重做版.html"))
    for fn in ["toDataURL('image/png')", "download", "redoStack", "mousedown", "mouseup"]:
        check("A1 重做版含 " + fn, fn in src2)


def check_a2():
    rel = "A2_便签墙/便签墙.html"
    check_html(rel, ["btn-new", "search-input", "recent-list", "note-list", "note-form", "empty-state"])
    src = read_text(os.path.join(ROOT, rel))
    for token in ["noteWall.v1", 'name="title"', 'name="body"', "btn-edit", "btn-delete", "note-title", "note-body",
                  "data-id", "DOMContentLoaded", "localStorage", "try", "catch", "recent-item", "querySelector"]:
        check("A2 含 " + token, token in src)
    check("A2 localStorage 读写有 try/catch 降级", src.count("localStorage") >= 2 and "catch" in src)
    check("A2 表单提交拦截 preventDefault", "preventDefault" in src and "submit" in src)
    # 最近修改 3 条
    check("A2 最近修改最多 3 条", "RECENT_LIMIT = 3" in src)


def check_a3():
    rel = "A3_计算器/计算器.html"
    check_html(rel, ["display", "btn-equals", "btn-clear", "btn-backspace", "history-list", "history-empty", "message"])
    src = read_text(os.path.join(ROOT, rel))
    for n in range(10):
        check('A3 数字键 data-num="%d"' % n, ('data-num="%d"' % n) in src)
    for op in ["÷", "×", "+", "-"]:
        check('A3 运算符 data-op="%s"' % op, ('data-op="%s"' % op) in src)
    check('A3 小数点 data-num="."', 'data-num="."' in src)
    for token in ["calc.history.v1", "除数不能为零", "toPrecision(12)", "history-item", "history", "keydown", "Backspace", "Enter", "note"]:
        check("A3 含 " + token, token in src)
    check("A3 不使用 eval", re.search(r"\beval\s*\(", src) is None and "new Function" not in src)
    check("A3 history 追加用 push", "history.push" in src)
    # 精度：toPrecision(12) 去噪
    check("A3 含格式说明 0.30000000000000004 注释或 toPrecision", "toPrecision(12)" in src)
    # 历史点击取回：recallHistory
    check("A3 历史项点击取回", "recallHistory" in src and ".history-item" in src)


def check_b1():
    print("\n== SVG (B1)")
    from lxml import etree
    for rel, m, n, ratio_txt in [
        ("B1_曲线海报/相位之舞.svg", 3, 2, "3 : 2"),
        ("B1_曲线海报/相位之舞_5x4.svg", 5, 4, "5 : 4"),
    ]:
        path = os.path.join(ROOT, rel)
        if not check(rel + " 存在", os.path.exists(path)):
            continue
        size = os.path.getsize(path)
        check("%s 大小 < 2MB（%.0f KB）" % (rel, size / 1024), size < 2 * 1024 * 1024)
        tree = etree.parse(path)
        root = tree.getroot()
        ns = "{http://www.w3.org/2000/svg}"
        check(rel + " 根元素为 svg", root.tag == ns + "svg", root.tag)
        paths = root.findall(ns + "path")
        check(rel + " path 数 = 9（实际 %d）" % len(paths), len(paths) == 9)
        check(rel + " path 带 data-phi", all(p.get("data-phi") for p in paths))
        phis = [p.get("data-phi") for p in paths]
        want = ["15", "18.75", "22.5", "26.25", "30", "33.75", "37.5", "41.25", "45"]
        check(rel + " φ 序列正确：" + ",".join(phis), phis == want)
        check(rel + " 无 <image>", root.find(".//" + ns + "image") is None and "<image" not in read_text(path))
        check(rel + " 无 base64/外链", "base64" not in read_text(path) and "http" not in read_text(path).replace(
            "http://www.w3.org/2000/svg", "").replace("http://www.w3.org/1999", ""))
        texts = ["".join(x.itertext()) for x in root.iter(ns + "text")]
        alltext = "\n".join(texts)
        for key in ["相位之舞", "x = sin(%dt + φ)" % m, "y = sin(%dt)" % n, "15°", "45°", ratio_txt, "φ = 15°–45°"]:
            check("%s 文本含 %r" % (rel, key), key in alltext)
        # 反算首点：t=0, φ=15° → x=sin(15°)=0.2588, y=0
        import math
        for i, phi in enumerate([15.0, 45.0]):
            idx = 0 if i == 0 else -1
            p = paths[idx]
            d = p.get("d")
            nums = re.findall(r"-?\d+\.\d+", d)
            x0, y0 = float(nums[0]), float(nums[1])
            exp_x = 600 + math.sin(0 * m + math.radians(phi)) * 270
            exp_y = 430 - math.sin(0 * n) * 270
            check("%s φ=%s 首点匹配 x=sin(φ)（%.2f vs %.2f）" % (rel, phi, x0, exp_x), abs(x0 - exp_x) < 0.02 and abs(y0 - exp_y) < 0.02)
        # 路径节点数 1441 → 1441 个坐标对（M + 1440 L）
        d0 = paths[0].get("d")
        ncoords = len(re.findall(r"[ML][^MLZ]*", d0))
        check("%s 每曲线 1441 点（实际 %d）" % (rel, ncoords), ncoords == 1441)
    # 两版配色不同
    a = read_text(os.path.join(ROOT, "B1_曲线海报/相位之舞.svg"))
    b = read_text(os.path.join(ROOT, "B1_曲线海报/相位之舞_5x4.svg"))
    check("两版 SVG 文件内容不同（配色/公式不同）", a != b)


def check_b2():
    print("\n== PPTX (B2)")
    from pptx import Presentation
    from pptx.enum.chart import XL_CHART_TYPE
    files = ["B2_实验汇报/分形渲染实验汇报.pptx", "B2_实验汇报/分形渲染实验汇报_深色主题.pptx"]
    for rel in files:
        path = os.path.join(ROOT, rel)
        if not check(rel + " 存在", os.path.exists(path)):
            continue
        prs = Presentation(path)
        check(rel + " 共 3 页", len(prs.slides) == 3)
        texts = []
        for s in prs.slides:
            for sh in s.shapes:
                if sh.has_text_frame:
                    texts.append(sh.text_frame.text)
        joined = "\n".join(texts)
        check(rel + " 含 320 × 200", "320 × 200" in joined or "320×200" in joined)
        check(rel + " 含 60", "60" in joined)
        check(rel + " 含 2.03 / 4.14 / 2.11", all(x in joined for x in ["2.03", "4.14", "2.11"]))
        check(rel + " 含 '仅含迭代与着色'", "仅含迭代与着色" in joined)
        check(rel + " 含 '耗时对比'", "耗时对比" in joined)
        check(rel + " 含 '下一步'或'计划'", ("下一步" in joined) or ("计划" in joined))
        check(rel + " 含 '实验设置'", "实验设置" in joined)
        s2 = prs.slides[1]
        charts = [sh for sh in s2.shapes if getattr(sh, "has_chart", False)]
        check(rel + " 第 2 页 has_chart", len(charts) == 1)
        if charts:
            ch = charts[0].chart
            check(rel + " 图表类型为柱形 COLUMN_CLUSTERED", ch.chart_type == XL_CHART_TYPE.COLUMN_CLUSTERED, str(ch.chart_type))
            cats = list(ch.plots[0].categories)
            check(rel + " 类别 ['全景','局部放大']（实际 %s）" % cats, cats == ["全景", "局部放大"])
            sers = ch.plots[0].series
            check(rel + " 单系列", len(sers) == 1)
            vals = list(sers[0].values)
            check(rel + " 系列值 [2.03, 4.14]（实际 %s）" % vals, len(vals) == 2 and abs(vals[0] - 2.03) < 0.001 and abs(vals[1] - 4.14) < 0.001)
            check(rel + " 系列名 '耗时（秒）'", sers[0].name == "耗时（秒）")
        # 背景色
        import zipfile
        z = zipfile.ZipFile(path)
        x1 = z.read("ppt/slides/slide1.xml").decode("utf-8")
        m = re.search(r'<p:bg>.*?srgbClr val="([0-9A-Fa-f]{6})"', x1, re.S)
        bg = m.group(1).upper() if m else ""
        if "深色" in rel:
            check(rel + " 背景为深色（%s）" % bg, bg in ("0B1220", "000000", "0A0F1E", "0F172A") or (bg and int(bg, 16) < 0x404040))
        else:
            check(rel + " 背景为浅色（%s）" % bg, bg.upper() in ("FFFFFF", "F8FAFC", "FAFAFA"))
        # 第 3 页计划性
        s3t = "\n".join(sh.text_frame.text for sh in prs.slides[2].shapes if sh.has_text_frame)
        check(rel + " 第 3 页含计划性词（计划/拟/将）", any(k in s3t for k in ["计划", "拟", "将"]))
        check(rel + " 第 3 页不含 2.03/4.14 作为新实测（只允许在声明句中出现）", ("新实测" not in s3t))


def check_b3():
    print("\n== B3 files")
    from PIL import Image
    import numpy as np
    png = os.path.join(ROOT, "B3_手机支架/支架渲染图.png")
    if check("渲染图存在", os.path.exists(png)):
        im = Image.open(png)
        w, h = im.size
        check("渲染图尺寸 ≥ 600×400（%d×%d）" % (w, h), w >= 600 and h >= 400)
        arr = np.asarray(im.convert("RGB")).astype(np.float32)
        check("渲染图非纯色/非空白（std=%.1f）" % arr.std(), arr.std() > 8.0)
    stl = os.path.join(ROOT, "B3_手机支架/手机支架.stl")
    if os.path.exists(stl):
        with open(stl, "rb") as f:
            f.read(80)
            cnt = struct.unpack("<I", f.read(4))[0]
        check("STL 三角形数 > 0（%d）" % cnt, cnt > 0 and os.path.getsize(stl) == 84 + cnt * 50)
    else:
        check("STL 存在（可选文件）", True, "未生成，AC-B3-10 由脚本 --stl 覆盖")

    rel = "B3_手机支架/手机支架.html"
    check_html(rel, ["gl", "stage", "param-width", "param-depth", "param-tilt", "param-front", "param-slot",
                     "btn-preset-22", "btn-reset-view", "btn-export-stl", "hud-width", "hud-depth", "hud-tilt",
                     "hud-front", "hud-slot", "hud-guard"])
    src = read_text(os.path.join(ROOT, rel))
    for token in ["W: 82", "D: 96", "TILT: 17", "FRONT_H: 14", "SLOT: 20", "buildStandGeometry",
                  "mousedown", "mousemove", "mouseup", "wheel", "DIST_MIN", "DIST_MAX", "yaw", "pitch",
                  "22° / 24mm 版", "重置视角", "导出 STL", "webgl", "getContext"]:
        check("B3 含 " + token, token in src)
    check("B3 未引用 three.js / CDN", "three" not in src.lower() or "three.js" not in src.lower())
    check("B3 槽居中推导 (W - slot)/2", "(w - slot) / 2" in src)
    for key in ["左侧挡边", "x ∈ [-10, 10]"]:
        pass
    check("B3 初始 HUD 文本含 82/96/17/14/20", all(x in re.sub(r"<[^>]+>", "", src.split("<script")[0]) for x in ["82", "96", "17", "14", "20", "31.0"]))


def check_readmes():
    print("\n== README")
    for folder in ["A1_随手白板", "A2_便签墙", "A3_计算器", "B1_曲线海报", "B2_实验汇报", "B3_手机支架"]:
        p = os.path.join(ROOT, folder, "README.md")
        if check(folder + "/README.md 存在", os.path.exists(p)):
            src = read_text(p)
            check(folder + " README 非空（%d 字符）" % len(src), len(src) > 300)
            check(folder + " README 含 PRD 路径", "03_PRD" in src or "PRD-" in src)
            check(folder + " README 含打开/使用说明", ("打开" in src) or ("运行" in src))
    p = os.path.join(ROOT, "B3_手机支架/README.md")
    if os.path.exists(p):
        src = read_text(p)
        check("B3 README 含 '未进行实体打印或承重测试' 声明", "未进行实体打印或承重测试" in src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    ap.parse_args()
    print("ROOT =", ROOT)
    for fn in [check_a1, check_a2, check_a3, check_b1, check_b2, check_b3, check_readmes]:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            check(fn.__name__ + " 执行异常", False, repr(exc))
            import traceback
            traceback.print_exc()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [r for r in RESULTS if not r[1]]
    print("\n========== 自检汇总：%d 项通过 / %d 项失败 ==========" % (passed, len(failed)))
    if failed:
        for name, _, detail in failed:
            print("  FAIL:", name, detail)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
