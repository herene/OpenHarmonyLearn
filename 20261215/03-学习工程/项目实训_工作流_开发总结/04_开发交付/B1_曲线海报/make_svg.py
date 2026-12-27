#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""《相位之舞》李萨如曲线海报生成器（纯 Python 标准库，无需第三方依赖）。

用法：
    python make_svg.py                 # 生成 3:2 主版 + 5:4 扩展版
    python make_svg.py --only main     # 只生成主版 相位之舞.svg
    python make_svg.py --only 5x4      # 只生成扩展版 相位之舞_5x4.svg
    python make_svg.py --out 自定义.svg --m 7 --n 4 --phi-start 0 --phi-end 90

数学（3:2 主版）：
    x(t) = sin(3t + φ),  y(t) = sin(2t),  t ∈ [0, 2π], φ = 15°…45° 共 9 条（步长 3.75°）
数学（5:4 扩展版）：
    x(t) = sin(5t + φ),  y(t) = sin(4t),  t ∈ [0, 2π], φ = 15°…45° 共 9 条（步长 3.75°）
"""
import argparse
import math
import os
import sys

# ===================== 参数（集中在此，便于修改） =====================
M, N = 3, 2                    # 频率比（主版 3:2）：x = sin(M t + φ), y = sin(N t)
PHI_START, PHI_END = 15.0, 45.0  # 相位范围（度，含端点）
N_CURVES = 9                   # 曲线条数 → 步长 = (45-15)/(9-1) = 3.75°
SAMPLES = 1441                 # 每条曲线采样点数（t 取 [0, 2π] 闭区间，含首尾）
CANVAS_W, CANVAS_H = 1200, 900  # 画布（≤1600×1200 即可）
PLOT_CX, PLOT_CY = 600.0, 430.0  # 绘图区中心（SVG 坐标）
PLOT_SCALE = 270.0              # 振幅（sin 值 1）对应的像素数；曲线在 x∈[330,870], y∈[160,700]
BACKGROUND = "#0b1220"          # 深色背景
TITLE = "相位之舞"

# 主版配色：青 → 黄（9 色，按 φ 从小到大）
PALETTE_MAIN = [
    "#22d3ee", "#2dd4bf", "#4ade80", "#a3e635", "#facc15",
    "#fbbf24", "#fb923c", "#f472b6", "#a78bfa",
]
# 扩展版配色：蓝紫 → 橙红（与主版明显不同）
PALETTE_5X4 = [
    "#6366f1", "#818cf8", "#a855f7", "#c084fc", "#e879f9",
    "#f472b6", "#fb7185", "#f97316", "#ef4444",
]

# 输出路径（相对脚本所在目录）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_MAIN = os.path.join(BASE_DIR, "相位之舞.svg")
OUT_5X4 = os.path.join(BASE_DIR, "相位之舞_5x4.svg")
# =====================================================================


def phi_sequence():
    """返回 9 个 φ（度）：15, 18.75, 22.5, ..., 45。"""
    if N_CURVES < 2:
        return [PHI_START]
    step = (PHI_END - PHI_START) / (N_CURVES - 1)
    return [PHI_START + step * i for i in range(N_CURVES)]


def phi_label(phi):
    """把 φ 度数值格式化成可读标签：15 / 18.75 / 22.5 …"""
    s = ("%.2f" % phi).rstrip("0").rstrip(".")
    return s


def curve_points(phi_deg, m, n, samples, cx=PLOT_CX, cy=PLOT_CY, scale=PLOT_SCALE):
    """计算一条李萨如曲线的 SVG 坐标：x_svg = cx + x*scale, y_svg = cy - y*scale。

    t 在 [0, 2π] 闭区间上等距取 samples 个点（含首尾，因此首尾闭合）。
    """
    phi = math.radians(phi_deg)
    pts = []
    for i in range(samples):
        t = 2.0 * math.pi * i / (samples - 1)
        x = math.sin(m * t + phi)
        y = math.sin(n * t)
        pts.append((cx + x * scale, cy - y * scale))
    return pts


def points_to_path(pts):
    """折线 → SVG path（M x y L ... Z），坐标保留 2 位小数。"""
    parts = ["M%.2f,%.2f" % pts[0]]
    for p in pts[1:]:
        parts.append("L%.2f,%.2f" % p)
    parts.append("Z")
    return " ".join(parts)


def build_svg(m, n, palette, out_path, subtitle_ratio=None, background=BACKGROUND,
              n_curves=N_CURVES, samples=SAMPLES, seed_offset=0):
    """生成一张海报 SVG 并写入 out_path，返回 SVG 文本。"""
    phis = phi_sequence()
    if n_curves != len(phis):
        # 允许通过 n_curves 覆盖条数（例如对比测试）
        step = (PHI_END - PHI_START) / (n_curves - 1) if n_curves > 1 else 0
        phis = [PHI_START + step * i for i in range(n_curves)]
    ratio = subtitle_ratio or ("%d : %d" % (m, n))
    ratio_plain = "%d : %d" % (m, n)
    ratio_compact = "%d:%d" % (m, n)

    lines = []
    a = lines.append
    a('<?xml version="1.0" encoding="UTF-8"?>')
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
      'role="img" aria-label="相位之舞：%s 李萨如曲线海报">' % (CANVAS_W, CANVAS_H, CANVAS_W, CANVAS_H, ratio_plain))
    a('  <title>相位之舞 · 李萨如曲线 %s</title>' % ratio_plain)
    a('  <desc>深色背景矢量海报：%d 条李萨如曲线，x = sin(%dt + φ)，y = sin(%dt)，'
      't ∈ [0, 2π]，φ = %s°–%s°（步长 %.2f°），每条 %d 个采样点，纯矢量路径绘制。</desc>'
      % (n_curves, m, n, phi_label(PHI_START), phi_label(PHI_END), (PHI_END - PHI_START) / (n_curves - 1), samples))
    a('  <defs>')
    a('    <radialGradient id="bg-glow" cx="50%" cy="42%" r="70%">')
    a('      <stop offset="0%" stop-color="#152238"/>')
    a('      <stop offset="60%" stop-color="#0d1626"/>')
    a('      <stop offset="100%%" stop-color="%s"/>' % background)
    a('    </radialGradient>')
    a('    <linearGradient id="title-grad" x1="0" y1="0" x2="1" y2="0">')
    a('      <stop offset="0%%" stop-color="%s"/>' % palette[0])
    a('      <stop offset="50%%" stop-color="%s"/>' % palette[len(palette) // 2])
    a('      <stop offset="100%%" stop-color="%s"/>' % palette[-1])
    a('    </linearGradient>')
    a('  </defs>')
    # 背景
    a('  <rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (CANVAS_W, CANVAS_H, background))
    a('  <rect x="0" y="0" width="%d" height="%d" fill="url(#bg-glow)"/>' % (CANVAS_W, CANVAS_H))
    # 绘图区边框（细线，装饰）
    px0 = PLOT_CX - PLOT_SCALE - 20
    py0 = PLOT_CY - PLOT_SCALE - 20
    a('  <rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="#1e2c44" stroke-width="1"/>'
      % (px0, py0, (PLOT_SCALE + 20) * 2, (PLOT_SCALE + 20) * 2))
    # 坐标轴参考线（装饰）
    a('  <line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#16233a" stroke-width="1"/>'
      % (PLOT_CX - PLOT_SCALE - 14, PLOT_CY, PLOT_CX + PLOT_SCALE + 14, PLOT_CY))
    a('  <line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#16233a" stroke-width="1"/>'
      % (PLOT_CX, PLOT_CY - PLOT_SCALE - 14, PLOT_CX, PLOT_CY + PLOT_SCALE + 14))

    # 9 条曲线：每条一个 <path>，data-phi / data-curve 便于测试计数
    for i, phi in enumerate(phis):
        color = palette[i % len(palette)]
        pts = curve_points(phi, m, n, samples)
        d = points_to_path(pts)
        a('  <path id="curve-%d" data-curve="%d" data-phi="%s" d="%s" fill="none" stroke="%s" '
          'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" opacity="0.92">'
          % (i, i, phi_label(phi), d, color))
        a('    <title>φ = %s°</title>' % phi_label(phi))
        a('  </path>')
        # 相位标注（小字，贴着各自曲线的末端方向做了错位；保持画面可读）
        lx = 900.0 + (i % 3) * 92.0
        ly = 790.0 + (i // 3) * 26.0
        a('  <circle cx="%.1f" cy="%.1f" r="5" fill="%s"/>' % (lx, ly, color))
        a('  <text x="%.1f" y="%.1f" fill="%s" font-size="15" font-family="Consolas, monospace">φ = %s°</text>'
          % (lx + 12, ly + 5, color, phi_label(phi)))

    # 标题区
    a('  <text x="%d" y="86" fill="url(#title-grad)" font-size="62" font-weight="700" '
      'font-family="\'Microsoft YaHei\', \'PingFang SC\', sans-serif" letter-spacing="6">%s</text>'
      % (70, TITLE))
    a('  <text x="%d" y="128" fill="#cbd5e1" font-size="24" font-family="\'Microsoft YaHei\', \'PingFang SC\', sans-serif" '
      'letter-spacing="2">李萨如曲线 %s</text>' % (72, ratio_plain))
    a('  <text x="%d" y="160" fill="#7c8db0" font-size="14" font-family="Consolas, monospace">'
      'Lissajous / 相位网络 · 9 条曲线 · 步长 3.75°</text>' % 72)

    # 右上角公式区
    a('  <text x="%d" y="76" text-anchor="end" fill="#e2e8f0" font-size="21" '
      'font-family="\'Cambria Math\', Consolas, monospace">x = sin(%dt + φ)</text>' % (CANVAS_W - 70, m))
    a('  <text x="%d" y="106" text-anchor="end" fill="#e2e8f0" font-size="21" '
      'font-family="\'Cambria Math\', Consolas, monospace">y = sin(%dt)</text>' % (CANVAS_W - 70, n))
    a('  <text x="%d" y="136" text-anchor="end" fill="#7c8db0" font-size="15" '
      'font-family="Consolas, monospace">φ = 15°–45°</text>' % (CANVAS_W - 70))
    a('  <text x="%d" y="160" text-anchor="end" fill="#7c8db0" font-size="15" '
      'font-family="Consolas, monospace">t ∈ [0, 2π] · %d samples</text>' % (CANVAS_W - 70, samples))

    # 底部说明
    a('  <line x1="70" y1="836" x2="1130" y2="836" stroke="#1e2c44" stroke-width="1"/>')
    a('  <text x="70" y="872" fill="#8fa2c4" font-size="14" font-family="\'Microsoft YaHei\', sans-serif">'
      '相位 φ 从 15° 到 45° 等间隔 9 条（步长 3.75°），t 走完 0→2π 一个完整周期；纯矢量路径，可任意放大。</text>')
    a('  <text x="1130" y="872" text-anchor="end" fill="#8fa2c4" font-size="14" '
      'font-family="Consolas, monospace">%s · %d pts</text>' % (ratio_compact, samples))
    a('</svg>')

    svg = "\n".join(lines) + "\n"
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    return svg


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="生成《相位之舞》李萨如曲线 SVG 海报（3:2 主版 与 5:4 扩展版）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python make_svg.py  |  python make_svg.py --only 5x4  |  "
               "python make_svg.py --out out.svg --m 7 --n 4",
    )
    global PHI_START, PHI_END, N_CURVES, SAMPLES  # noqa: PLW0603 （命令行覆盖默认参数）
    parser.add_argument("--only", choices=["main", "5x4", "both"], default="both",
                        help="生成哪一版（默认 both；只生成 5x4 时不会改动主版）")
    parser.add_argument("--out", default=None, help="自定义输出文件（配合 --m/--n 生成单张测试图）")
    parser.add_argument("--m", type=int, default=None, help="横向频率 m（默认主版 3，5:4 版 5）")
    parser.add_argument("--n", type=int, default=None, help="纵向频率 n（默认主版 2，5:4 版 4）")
    parser.add_argument("--phi-start", type=float, default=PHI_START, help="φ 起始角（度），默认 15")
    parser.add_argument("--phi-end", type=float, default=PHI_END, help="φ 结束角（度），默认 45")
    parser.add_argument("--curves", type=int, default=N_CURVES, help="曲线条数，默认 9")
    parser.add_argument("--samples", type=int, default=SAMPLES, help="每条曲线采样点数，默认 1441")
    parser.add_argument("--list-phi", action="store_true", help="只打印 φ 序列并退出")
    args = parser.parse_args(argv)

    PHI_START, PHI_END = args.phi_start, args.phi_end
    N_CURVES = args.curves
    SAMPLES = args.samples

    phis = phi_sequence()
    if args.list_phi:
        print("φ 序列（度）：", ", ".join(phi_label(p) for p in phis))
        return 0

    written = []
    if args.out:
        m = args.m if args.m is not None else M
        n = args.n if args.n is not None else N
        palette = PALETTE_MAIN if (m, n) == (3, 2) else PALETTE_5X4
        build_svg(m, n, palette, args.out, samples=SAMPLES)
        written.append(args.out)
    else:
        if args.only in ("main", "both"):
            m = args.m if args.m is not None else M
            n = args.n if args.n is not None else N
            build_svg(m, n, PALETTE_MAIN, OUT_MAIN, samples=SAMPLES)
            written.append(OUT_MAIN)
        if args.only in ("5x4", "both"):
            m = args.m if args.m is not None else 5
            n = args.n if args.n is not None else 4
            build_svg(m, n, PALETTE_5X4, OUT_5X4, samples=SAMPLES)
            written.append(OUT_5X4)

    print("φ 序列（度）：", ", ".join(phi_label(p) for p in phis))
    for w in written:
        try:
            size = os.path.getsize(w)
        except OSError:
            size = 0
        print("已生成：%s（%d 字节）" % (w, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())