# -*- coding: utf-8 -*-
"""Lead 自查：把 B1 两个 SVG 的曲线 + 文字位置粗略光栅化，用于视觉核对。
只依赖 Pillow，解析 <path d="M x y L ... Z"> 与 <text> 标签。
"""
import re, sys, os
from PIL import Image, ImageDraw, ImageFont

def render(svg_path, out_path, title):
    src = open(svg_path, encoding="utf-8").read()
    m = re.search(r'viewBox="0 0 (\d+) (\d+)"', src)
    W, H = (int(m.group(1)), int(m.group(2))) if m else (1200, 900)
    img = Image.new("RGB", (W, H), "#0b1220")
    d = ImageDraw.Draw(img)
    # background rect fill (first rect)
    for rm in re.finditer(r'<rect[^>]*x="0"[^>]*y="0"[^>]*width="(\d+)"[^>]*height="(\d+)"[^>]*fill="(#[0-9a-fA-F]{6})"', src):
        d.rectangle([0, 0, int(rm.group(1)), int(rm.group(2))], fill=rm.group(3))
    # paths
    for pm in re.finditer(r'<path[^>]*>', src):
        tag = pm.group(0)
        dm = re.search(r'(?<![-\w])d="([^"]+)"', tag)
        if not dm:
            continue
        dattr, rest = dm.group(1), tag
        cm = re.search(r'stroke="(#[0-9a-fA-F]{6})"', rest)
        wm = re.search(r'stroke-width="([\d.]+)"', rest)
        if not cm:
            continue
        color = cm.group(1); sw = float(wm.group(1)) if wm else 1.5
        # 只取 d 属性内部（M/L/Z 开头，逗号分隔），不要抓到 id 里的数字
        nums = re.findall(r'(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)', dattr)
        pts = [(float(a), float(b)) for a, b in nums]
        if len(pts) > 1:
            d.line(pts, fill=color, width=max(1, int(round(sw))))
    # text
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)
    except Exception:
        font = ImageFont.load_default()
    for tm in re.finditer(r'<text[^>]*x="([\d.]+)"[^>]*y="([\d.]+)"[^>]*?(?:fill="(#[0-9a-fA-F]{6})")?[^>]*>([^<]+)</text>', src):
        x, y, color, txt = float(tm.group(1)), float(tm.group(2)), tm.group(3) or "#fff", tm.group(4)
        d.text((x, y), txt, fill=color, font=font)
    img.save(out_path)
    print("rendered", out_path, img.size, "paths:", len(re.findall(r'<path', src)))

if __name__ == "__main__":
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "04_开发交付", "B1_曲线海报")
    outdir = os.path.dirname(os.path.abspath(__file__))
    render(os.path.join(base, "相位之舞.svg"), os.path.join(outdir, "预览_相位之舞.png"), "3:2")
    render(os.path.join(base, "相位之舞_5x4.svg"), os.path.join(outdir, "预览_相位之舞_5x4.png"), "5:4")
