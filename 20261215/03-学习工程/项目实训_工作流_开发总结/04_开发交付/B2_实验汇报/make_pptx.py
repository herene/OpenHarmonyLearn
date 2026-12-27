#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B2 分形渲染实验汇报 PPTX 生成器（python-pptx 1.0.2）。

三页固定顺序：实验设置 / 耗时对比 / 下一步计划。
第 2 页是真正的可编辑柱形图（add_chart，类别 ["全景","局部放大"]，单系列 [2.03, 4.14]）。

用法：
    python make_pptx.py                     # 一次生成浅色原稿 + 深色副本
    python make_pptx.py --theme light       # 只生成 分形渲染实验汇报.pptx
    python make_pptx.py --theme dark        # 只生成 分形渲染实验汇报_深色主题.pptx
    python make_pptx.py --out some.pptx --theme dark

依赖：python-pptx（1.0.2）。不需要联网，不使用外部图片/字体。
"""
import argparse
import os
import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

# ============================ 数据（课件给定数字，不得改动） ============================
RES_W, RES_H = 320, 200          # 两幅图都是 320 × 200 像素
MAX_ITER = 60                    # 每个像素最多迭代 60 次
TIME_FULL = 2.03                 # 全景耗时（秒）
TIME_ZOOM = 4.14                 # 局部放大耗时（秒）
TIME_DIFF = round(TIME_ZOOM - TIME_FULL, 2)   # 4.14 − 2.03 = 2.11 秒
CATEGORIES = ["全景", "局部放大"]
SERIES_NAME = "耗时（秒）"
SERIES_VALUES = [TIME_FULL, TIME_ZOOM]
TIMING_SCOPE = "板端实测，耗时仅含迭代与着色（不含 USB 传输）"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_LIGHT = os.path.join(BASE_DIR, "分形渲染实验汇报.pptx")
OUT_DARK = os.path.join(BASE_DIR, "分形渲染实验汇报_深色主题.pptx")

SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)   # 16:9

# ============================ 主题 ============================
THEMES = {
    "light": {
        "name": "浅色（原稿）",
        "bg": "FFFFFF",
        "panel": "F4F6FB",
        "ink": "1F2937",
        "muted": "475569",
        "subtle": "64748B",
        "accent": "1D4ED8",
        "accent2": "0F766E",
        "card_line": "CBD5E1",
        "chart_title": "1F2937",
        "chart_axis": "475569",
        "chart_grid": "CBD5E1",
        "plot_bg": "FFFFFF",
        "chart_bg": "FFFFFF",
        "bar_full": "2563EB",
        "bar_zoom": "F59E0B",
        "data_label": "1F2937",
        "table_head": "1D4ED8",
        "table_head_text": "FFFFFF",
        "table_row": "F8FAFC",
        "table_line": "CBD5E1",
        "note_bg": "FEF3C7",
        "note_ink": "92400E",
    },
    "dark": {
        "name": "深色（副本）",
        "bg": "0B1220",
        "panel": "131C31",
        "ink": "F1F5F9",
        "muted": "A9B6D0",
        "subtle": "7C8AAA",
        "accent": "38BDF8",
        "accent2": "2DD4BF",
        "card_line": "33415C",
        "chart_title": "F1F5F9",
        "chart_axis": "E2E8F0",
        "chart_grid": "3B4A66",
        "plot_bg": "131C31",
        "chart_bg": "131C31",
        "bar_full": "38BDF8",
        "bar_zoom": "FBBF24",
        "data_label": "F1F5F9",
        "table_head": "1D4ED8",
        "table_head_text": "FFFFFF",
        "table_row": "16203A",
        "table_line": "33415C",
        "note_bg": "3B2F12",
        "note_ink": "FDE68A",
    },
}

FONT = "Microsoft YaHei"


# ============================ 小工具 ============================
def rgb(hex_str):
    return RGBColor.from_string(hex_str)


def set_slide_bg(slide, hex_str):
    """把幻灯片背景设为纯色填充（改 slide 级 bg，不影响母版主题）。"""
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = rgb(hex_str)


def add_textbox(slide, x, y, w, h, text, *, size=16, color="1F2937", bold=False,
                align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15,
                font=FONT, italic=False):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    lines = text.split("\n") if isinstance(text, str) else list(text)
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line
        f = run.font
        f.name = font
        f.size = Pt(size)
        f.bold = bold
        f.italic = italic
        f.color.rgb = rgb(color)
    return box


# ============================ 动画（PowerPoint 原生 OOXML <p:timing>） ============================
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"

_ANIM_SEQ = [0]


def _next_anim_id():
    _ANIM_SEQ[0] += 1
    return _ANIM_SEQ[0]


def _el(tag, **attrs):
    from lxml import etree
    e = etree.Element("{%s}%s" % (P_NS, tag))
    for k, v in attrs.items():
        e.set(k, str(v))
    return e


def _sub(parent, tag, **attrs):
    e = _el(tag, **attrs)
    parent.append(e)
    return e


def _entr_effect(parent, spid, node_type="withEffect", delay="0", dur=800):
    """一个"进入 + 淡入"效果：<p:par> 包 cTn + p:set(style.visibility=visible) + p:animEffect(fade)。"""
    par = _sub(parent, "par")
    ctn = _sub(par, "cTn", id=_next_anim_id(), presetID=10, presetClass="entr",
               presetSubtype=0, fill="hold", grpId=0,
               nodeType=node_type, dur="indefinite")
    st = _sub(ctn, "stCondLst")
    _sub(st, "cond", delay=delay)
    ch = _sub(ctn, "childTnLst")
    # 1) 出现：style.visibility = visible
    s = _sub(ch, "set")
    cb = _sub(s, "cBhvr")
    c = _sub(cb, "cTn", id=_next_anim_id(), dur=1, fill="hold")
    st2 = _sub(c, "stCondLst")
    _sub(st2, "cond", delay="0")
    _sub(_sub(cb, "tgtEl"), "spTgt", spid=spid)
    an = _sub(cb, "attrNameLst")
    a = _sub(an, "attrName")
    a.text = "style.visibility"
    _sub(_sub(s, "to"), "strVal", val="visible")
    # 2) 淡入
    ae = _sub(ch, "animEffect", transition="in", filter="fade")
    cb2 = _sub(ae, "cBhvr")
    _sub(cb2, "cTn", id=_next_anim_id(), dur=dur)
    _sub(_sub(cb2, "tgtEl"), "spTgt", spid=spid)
    return par


def _click_group(parent, spids, delay="0", dur=800):
    """一次点击触发的一组效果：首位 clickEffect、其余 withEffect。"""
    par = _sub(parent, "par")
    ctn = _sub(par, "cTn", id=_next_anim_id(), fill="hold")
    st = _sub(ctn, "stCondLst")
    _sub(st, "cond", delay="indefinite")
    ch = _sub(ctn, "childTnLst")
    inner = _sub(ch, "par")
    ictn = _sub(inner, "cTn", id=_next_anim_id(), fill="hold")
    ist = _sub(ictn, "stCondLst")
    _sub(ist, "cond", delay=delay)
    ich = _sub(ictn, "childTnLst")
    for i, spid in enumerate(spids):
        _entr_effect(ich, spid, node_type="clickEffect" if i == 0 else "withEffect",
                     delay="0", dur=dur)
    return par


def attach_click_animations(slide, groups, *, chart_spid=None, build="allAtOnce", delay="0", dur=800):
    """给幻灯片加原生动画：groups = [[spid, ...], ...]，每组一次点击（组内同时）。

    - 第 2 页：<p:timing> 的 mainSeq 里依次放"全景柱 → 局部放大柱 → 差值卡/数据表"三个点击组；
    - chart_spid 不为 None 时，在 <p:bldLst> 里写 <p:bldGraphic spid><p:bldChart bld="category" bldCat="allAtOnce"/>
      （等价 PowerPoint "按类别"图表动画，两个类别分别出现）；build="asOne" 时写 <p:bldAsOne/>（整块出现）。
    """
    from lxml import etree
    if not groups:
        return None
    spid_all = [s for g in groups for s in g]
    sld = slide._element              # <p:sld>
    old = sld.find("{%s}timing" % P_NS)
    if old is not None:
        sld.remove(old)

    timing = etree.SubElement(sld, "{%s}timing" % P_NS)
    tnLst = _sub(timing, "tnLst")
    par0 = _sub(tnLst, "par")
    root = _sub(par0, "cTn", id=_next_anim_id(), dur="indefinite", restart="never", nodeType="tmRoot")
    ch0 = _sub(root, "childTnLst")
    seq = _sub(ch0, "seq", concurrent=1, nextAc="seek")
    sctn = _sub(seq, "cTn", id=_next_anim_id(), dur="indefinite", nodeType="mainSeq")
    sch = _sub(sctn, "childTnLst")
    for g in groups:
        _click_group(sch, g, delay=delay, dur=dur)
    prev = _sub(seq, "prevCondLst")
    c = _sub(prev, "cond", evt="onPrev", delay=0)
    _sub(_sub(c, "tgtEl"), "sldTgt")
    nxt = _sub(seq, "nextCondLst")
    c = _sub(nxt, "cond", evt="onNext", delay=0)
    _sub(_sub(c, "tgtEl"), "sldTgt")

    bld = _sub(timing, "bldLst")
    for spid in spid_all:
        if chart_spid is not None and spid == chart_spid:
            bg = _sub(bld, "bldGraphic", spid=spid, grpId=0, uiExpand=1)
            if build == "category":
                _sub(bg, "bldChart", bld="category", bldCat="allAtOnce")
            else:
                _sub(bg, "bldAsOne")
        else:
            _sub(bld, "bldP", spid=spid, grpId=0, build="allAtOnce")
    return timing


def add_rect(slide, x, y, w, h, fill_hex, *, line_hex=None, radius=False):
    from pptx.enum.shapes import MSO_SHAPE
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, x, y, w, h)
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill_hex)
    if line_hex:
        shp.line.color.rgb = rgb(line_hex)
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    if radius:
        try:
            shp.adjustments[0] = 0.08
        except Exception:
            pass
    return shp


def add_bullets(slide, x, y, w, h, items, *, t, size=17, color=None, bullet_color=None,
                gap=14, line_spacing=1.18):
    """items: list[str] 或 list[(str, bool_bold)] 或 list[{"text","size","bold","color"}]。"""
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, item in enumerate(items):
        if isinstance(item, dict):
            text = item.get("text", "")
            it_size = item.get("size", size)
            it_bold = item.get("bold", False)
            it_color = item.get("color", color or t["ink"])
            marker = item.get("marker", "•")
        else:
            if isinstance(item, tuple):
                text, it_bold = item[0], item[1]
            else:
                text, it_bold = item, False
            it_size, it_color, marker = size, (color or t["ink"]), "•"
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        p.space_after = Pt(gap)
        if marker:
            r0 = p.add_run()
            r0.text = marker + "  "
            r0.font.name = FONT
            r0.font.size = Pt(it_size)
            r0.font.bold = True
            r0.font.color.rgb = rgb(bullet_color or t["accent"])
        # 支持 **加粗** 内联
        for seg_i, seg in enumerate(str(text).split("**")):
            if seg == "":
                continue
            r = p.add_run()
            r.text = seg
            r.font.name = FONT
            r.font.size = Pt(it_size)
            r.font.bold = bool(it_bold or (seg_i % 2 == 1))
            r.font.color.rgb = rgb(it_color)
    return box


def add_footer(slide, text, t):
    add_textbox(slide, Inches(0.62), Inches(7.02), Inches(12.1), Inches(0.3),
                text, size=10.5, color=t["subtle"])


def add_title(slide, title_text, kicker, t):
    add_textbox(slide, Inches(0.62), Inches(0.36), Inches(12.0), Inches(0.34),
                kicker, size=12, color=t["accent"], bold=True)
    add_textbox(slide, Inches(0.62), Inches(0.68), Inches(12.1), Inches(0.72),
                title_text, size=30, color=t["ink"], bold=True)
    # 标题下装饰线
    add_rect(slide, Inches(0.64), Inches(1.44), Inches(1.5), Inches(0.055), t["accent"])


def style_chart(chart, t):
    """深/浅两套主题下的图表样式：绘图区、坐标轴、网格线、图例、数据标签。"""
    chart.has_legend = False
    chart.has_title = True
    chart.chart_title.text_frame.text = "耗时对比：全景 vs 局部放大（秒）"
    tp = chart.chart_title.text_frame.paragraphs[0]
    tp.alignment = PP_ALIGN.LEFT
    for run in tp.runs:
        run.font.name = FONT
        run.font.size = Pt(14)
        run.font.bold = True
        run.font.color.rgb = rgb(t["chart_title"])

    plot = chart.plots[0]
    plot.gap_width = 90
    plot.vary_by_categories = False
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = '0.00'
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.name = FONT
    dl.font.size = Pt(14)
    dl.font.bold = True
    dl.font.color.rgb = rgb(t["data_label"])

    # 单系列：逐点着色，让两根柱子颜色可区分
    series = plot.series[0]
    for idx, color_hex in enumerate([t["bar_full"], t["bar_zoom"]]):
        pt = series.points[idx]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(color_hex)
        pt.format.line.color.rgb = rgb(color_hex)
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = rgb(t["bar_full"])

    ca = chart.category_axis
    ca.has_major_gridlines = False
    ca.tick_labels.font.size = Pt(13)
    ca.tick_labels.font.name = FONT
    ca.tick_labels.font.color.rgb = rgb(t["chart_axis"])
    ca.format.line.color.rgb = rgb(t["chart_grid"])

    va = chart.value_axis
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb(t["chart_grid"])
    va.major_gridlines.format.line.width = Pt(0.75)
    try:
        va.major_gridlines.format.line.dash_style = None  # 实线
    except Exception:
        pass
    va.tick_labels.font.size = Pt(12)
    va.tick_labels.font.name = FONT
    va.tick_labels.font.color.rgb = rgb(t["chart_axis"])
    va.tick_labels.number_format = '0.00'
    va.tick_labels.number_format_is_linked = False
    va.format.line.color.rgb = rgb(t["chart_grid"])
    va.minimum_scale = 0
    va.maximum_scale = 5
    va.major_unit = 1
    va.has_title = True
    va.axis_title.text_frame.text = "耗时（秒）"
    at = va.axis_title.text_frame.paragraphs[0]
    for run in at.runs:
        run.font.name = FONT
        run.font.size = Pt(12)
        run.font.bold = False
        run.font.color.rgb = rgb(t["chart_axis"])

    # 图表区/绘图区背景：python-pptx 1.0.2 的 Chart/Plot 没有 .format，这里直接写 chartSpace XML
    _apply_chart_background(chart, t)


def _solid_fill_xml(color_hex):
    return ('<c:spPr xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
            '<a:ln w="9525"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:ln>'
            '</c:spPr>' % (color_hex, color_hex))


def _apply_chart_background(chart, t):
    """给 chartSpace / plotArea 补 spPr（图表区 / 绘图区背景），深色主题必须做，否则白底深字不可读。"""
    from pptx.oxml.ns import qn
    from lxml import etree

    cs = chart._chartSpace
    chart_el = cs.find(qn('c:chart'))
    plot_area = cs.find(qn('c:chart')).find(qn('c:plotArea'))

    # 1) 图表区背景：chartSpace/c:spPr（位于 c:chart 之前）
    old = cs.find(qn('c:spPr'))
    if old is not None:
        cs.remove(old)
    new_sp = etree.fromstring(_solid_fill_xml(t["chart_bg"]))
    cs.insert(list(cs).index(chart_el), new_sp)

    # 2) 绘图区背景：chartSpace/c:chart/c:plotArea/c:spPr（必须放在各图元之后、layout 之前/之后均可，
    #    CT_PlotArea 中 spPr 位于 plot 元素之后、extLst 之前）
    old_plot_sp = plot_area.find(qn('c:spPr'))
    if old_plot_sp is not None:
        plot_area.remove(old_plot_sp)
    plot_sp = etree.fromstring(
        '<c:spPr xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
        '<a:ln><a:noFill/></a:ln>'
        '</c:spPr>' % t["plot_bg"]
    )
    ext = plot_area.find(qn('c:extLst'))
    if ext is not None:
        plot_area.insert(list(plot_area).index(ext), plot_sp)
    else:
        plot_area.append(plot_sp)


# ============================ 三页内容 ============================
def slide_1(prs, t):
    slide = prs.slides.add_slide(prs.slide_layouts[6])   # 空白版式
    set_slide_bg(slide, t["bg"])
    add_title(slide, "实验设置", "B2 · 分形渲染实验汇报 · 01 / 03", t)

    # 左侧：设置要点
    add_bullets(slide, Inches(0.62), Inches(1.72), Inches(6.6), Inches(3.5), [
        {"text": "**两幅图**：曼德勃罗集「全景」与「局部放大」，均为 320 × 200 像素。", "size": 17},
        {"text": "**迭代上限 60**：每个像素最多迭代 60 次，达到上限即判定为集合内并着色。", "size": 17},
        {"text": "**渲染流程**：逐像素迭代 → 按逃逸次数着色 → 写入帧缓冲，两幅图使用同一套着色规则。", "size": 17},
        {"text": "**采集口径**：板端实测耗时仅含迭代与着色，不含 USB 传输时间。", "size": 17, "color": t["muted"]},
    ], t=t, gap=12)

    # 右侧：参数卡片
    card_x, card_y, card_w, card_h = Inches(7.55), Inches(1.72), Inches(5.15), Inches(3.62)
    add_rect(slide, card_x, card_y, card_w, card_h, t["panel"], line_hex=t["card_line"], radius=True)
    add_textbox(slide, card_x + Inches(0.28), card_y + Inches(0.2), card_w - Inches(0.56), Inches(0.34),
                "参数一览", size=13, color=t["accent"], bold=True)
    rows = [
        ("图像分辨率", "320 × 200 像素（两幅图相同）"),
        ("每像素迭代上限", "60 次"),
        ("全景耗时", "2.03 秒"),
        ("局部放大耗时", "4.14 秒"),
        ("差值", "4.14 − 2.03 = 2.11 秒"),
        ("耗时口径", "仅含迭代与着色，不含 USB 传输"),
    ]
    y = card_y + Inches(0.66)
    for k, v in rows:
        add_textbox(slide, card_x + Inches(0.28), y, Inches(1.62), Inches(0.42),
                    k, size=13, color=t["subtle"], bold=True)
        add_textbox(slide, card_x + Inches(1.92), y, card_w - Inches(2.2), Inches(0.42),
                    v, size=13.5, color=t["ink"], bold=(k in ("每像素迭代上限", "图像分辨率")))
        y += Inches(0.46)

    # 底部说明条
    add_rect(slide, Inches(0.62), Inches(5.68), Inches(12.08), Inches(0.9), t["note_bg"],
             line_hex=t["card_line"], radius=True)
    add_textbox(slide, Inches(0.88), Inches(5.8), Inches(11.6), Inches(0.7),
                "实验设置要点：两幅图都取 320 × 200 像素、每个像素最多迭代 60 次；"
                "两幅图仅视窗（全景 / 局部放大）不同，其余渲染参数保持一致，保证第 2 页耗时对比可比。",
                size=14, color=t["note_ink"], anchor=MSO_ANCHOR.MIDDLE)
    add_footer(slide, "B2 分形渲染实验汇报 · 第 1 页 实验设置（已完成实验的口径说明）", t)
    return slide


def slide_2(prs, t):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, t["bg"])
    add_title(slide, "耗时对比", "B2 · 分形渲染实验汇报 · 02 / 03", t)

    add_textbox(slide, Inches(0.62), Inches(1.6), Inches(12.1), Inches(0.4),
                "相同分辨率 320 × 200、每个像素最多迭代 60 次；板端实测，耗时仅含迭代与着色（不含 USB 传输）。",
                size=15, color=t["muted"])

    # ---- 真实可编辑柱形图 ----
    chart_x, chart_y, chart_w, chart_h = Inches(0.62), Inches(2.16), Inches(7.3), Inches(4.42)
    chart_data = CategoryChartData()
    chart_data.categories = CATEGORIES
    chart_data.add_series(SERIES_NAME, SERIES_VALUES)     # 单系列：耗时（秒）
    graphic_frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, chart_x, chart_y, chart_w, chart_h, chart_data
    )
    chart = graphic_frame.chart
    style_chart(chart, t)
    chart_spid = graphic_frame.shape_id          # 图表 shape id（用于动画 & bldChart）

    # ---- 右侧：差值卡片 + 数据表 ----
    px, py, pw = Inches(8.16), Inches(2.16), Inches(4.54)
    diff_card = add_rect(slide, px, py, pw, Inches(1.62), t["panel"], line_hex=t["card_line"], radius=True)
    diff_card.name = "diff_card"
    add_textbox(slide, px + Inches(0.26), py + Inches(0.16), pw - Inches(0.5), Inches(0.36),
                "差值", size=13, color=t["accent"], bold=True)
    add_textbox(slide, px + Inches(0.26), py + Inches(0.52), pw - Inches(0.5), Inches(0.6),
                "2.11 秒", size=30, color=t["ink"], bold=True)
    add_textbox(slide, px + Inches(0.26), py + Inches(1.14), pw - Inches(0.5), Inches(0.36),
                "4.14 − 2.03 = 2.11（局部放大比全景多用 2.11 秒）", size=12.5, color=t["muted"])

    # 数据表（可编辑表格）
    ty = Inches(4.0)
    add_textbox(slide, px, ty, pw, Inches(0.32), "数据表（表格可编辑）", size=12, color=t["subtle"], bold=True)
    rows, cols = 3, 2
    tbl_shape = slide.shapes.add_table(rows, cols, px, ty + Inches(0.36), pw, Inches(1.62))
    table = tbl_shape.table
    table.columns[0].width = Inches(2.03)
    table.columns[1].width = Inches(2.51)
    data = [
        ("视角", "耗时（秒）"),
        ("全景", "2.03"),
        ("局部放大", "4.14"),
    ]
    for r_i, row in enumerate(data):
        for c_i, val in enumerate(row):
            cell = table.cell(r_i, c_i)
            cell.text = val
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.1)
            fill = cell.fill
            fill.solid()
            fill.fore_color.rgb = rgb(t["table_head"] if r_i == 0 else t["table_row"])
            for p in cell.text_frame.paragraphs:
                p.alignment = PP_ALIGN.LEFT if c_i == 0 else PP_ALIGN.RIGHT
                for run in p.runs:
                    run.font.name = FONT
                    run.font.size = Pt(13)
                    run.font.bold = (r_i == 0)
                    run.font.color.rgb = rgb(t["table_head_text"] if r_i == 0 else t["ink"])

    add_footer(slide, "数据来源：板端实测，耗时仅含迭代与着色（不含 USB 传输）；两幅图同为 320 × 200、迭代上限 60。", t)
    return slide


def slide_3(prs, t):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, t["bg"])
    add_title(slide, "下一步计划", "B2 · 分形渲染实验汇报 · 03 / 03", t)

    # 计划性说明条（明确与已完成实验区分）
    add_rect(slide, Inches(0.62), Inches(1.7), Inches(12.08), Inches(0.86), t["note_bg"],
             line_hex=t["card_line"], radius=True)
    add_textbox(slide, Inches(0.88), Inches(1.8), Inches(11.6), Inches(0.66),
                "说明：以下均为尚未开展的计划事项，不是已完成实验的结论；前两页的 2.03 秒 / 4.14 秒为已完成实测数据。",
                size=14, color=t["note_ink"], anchor=MSO_ANCHOR.MIDDLE)

    cards = [
        ("01", "提高迭代上限",
         "计划在更高分辨率（如 640 × 400）下做对比，并准备把每像素迭代上限从 60 次提高到 120 次、240 次，观察细节变化与耗时增长。"),
        ("02", "优化渲染性能",
         "拟尝试对称性剪枝、内点快速判定与着色表缓存，评估能否在保证画质的前提下缩短每帧迭代与着色耗时。"),
        ("03", "细化耗时口径",
         "后续拟分别记录迭代、着色与 USB 传输耗时，把板端实测拆成更细的分项，便于分析性能瓶颈。"),
        ("04", "补充对比维度",
         "计划加入更多局部放大倍率与不同着色方案，形成更完整的耗时对比；相关数据将在下一轮实验后更新。"),
    ]
    x0 = Inches(0.62)
    y0 = Inches(2.78)
    cw, ch, gap = Inches(2.86), Inches(3.3), Inches(0.21)
    for i, (num, title, desc) in enumerate(cards):
        x = x0 + (cw + gap) * i
        add_rect(slide, x, y0, cw, ch, t["panel"], line_hex=t["card_line"], radius=True)
        add_textbox(slide, x + Inches(0.22), y0 + Inches(0.18), cw - Inches(0.44), Inches(0.4),
                    "计划 " + num, size=12, color=t["accent"], bold=True)
        add_textbox(slide, x + Inches(0.22), y0 + Inches(0.54), cw - Inches(0.44), Inches(0.5),
                    title, size=17, color=t["ink"], bold=True)
        add_textbox(slide, x + Inches(0.22), y0 + Inches(1.1), cw - Inches(0.44), ch - Inches(1.3),
                    desc, size=12.5, color=t["muted"], line_spacing=1.28)

    # 已完成 vs 计划 对照
    add_textbox(slide, Inches(0.62), Inches(6.28), Inches(12.1), Inches(0.4),
                "已完成（见第 1、2 页）：320 × 200 全景 / 局部放大两幅图的耗时实测。计划（本页）：如上四项，尚未开始，也不涉及对已测数据的新结论。",
                size=13, color=t["muted"])
    add_footer(slide, "B2 分形渲染实验汇报 · 第 3 页 下一步计划（计划性内容，非已完成结果）", t)
    return slide


def build(theme_name, out_path, anim=True):
    """生成一份 PPTX。anim=True 时给第 2 页加原生动画（两组数据按讲解顺序出现）。"""
    _ANIM_SEQ[0] = 0
    t = THEMES[theme_name]
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    slide_1(prs, t)
    s2 = slide_2(prs, t)
    slide_3(prs, t)
    if anim:
        # 第 2 页：把"全景柱 → 局部放大柱"的图表按类别动画 + 差值卡/数据表做成点击后的第二/第三步。
        # groups: 第一次点击 → 图表（category 构建：全景先出、局部放大后出）；
        #         第二次点击 → 差值卡（2.11 秒结论）；第三次点击 → 数据表。
        # 说明：图表内两个类别的先后由 <p:bldChart bld="category"> 控制（PowerPoint 的"按类别"构建）。
        chart_spid = None
        diff_card = None
        table_spid = None
        for shp in s2.shapes:
            if shp.has_chart:
                chart_spid = shp.shape_id
            if shp.has_table:
                table_spid = shp.shape_id
            if shp.name == "diff_card":
                diff_card = shp.shape_id
        groups = [[chart_spid]] if chart_spid else []
        if diff_card:
            groups.append([diff_card])
        if table_spid:
            groups.append([table_spid])
        try:
            attach_click_animations(s2, groups, chart_spid=chart_spid, build="category")
        except Exception as exc:  # 动画是可选增强，写失败不影响文件可打开
            print("警告：动画 XML 写入失败（不影响 PPTX 打开）：%r" % (exc,), file=sys.stderr)
    prs.save(out_path)
    return out_path


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="生成 B2《分形渲染实验汇报》三页 PPTX（浅色原稿 / 深色副本）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：python make_pptx.py | python make_pptx.py --theme dark | python make_pptx.py --theme light --out test.pptx",
    )
    parser.add_argument("--theme", choices=["light", "dark", "both"], default="both",
                        help="light=原稿 分形渲染实验汇报.pptx；dark=深色副本；both=两份都生成（默认）")
    parser.add_argument("--out", default=None, help="自定义输出文件（只生成一份时使用）")
    parser.add_argument("--no-anim", action="store_true", help="不生成第 2 页动画（默认生成）")
    parser.add_argument("--verbose", action="store_true", help="打印更多生成信息")
    args = parser.parse_args(argv)

    targets = []
    if args.out:
        if args.theme == "both":
            parser.error("--out 只能与 --theme light 或 --theme dark 一起使用")
        targets.append((args.theme, args.out))
    else:
        if args.theme in ("light", "both"):
            targets.append(("light", OUT_LIGHT))
        if args.theme in ("dark", "both"):
            targets.append(("dark", OUT_DARK))

    for theme_name, path in targets:
        build(theme_name, path, anim=not args.no_anim)
        print("已生成 [%s]：%s（%d 字节）%s" % (THEMES[theme_name]["name"], path, os.path.getsize(path),
                                               "" if args.no_anim else "（含第 2 页动画）"))
    print("数据：类别 %s，系列 [%s]，值 %s，差值 %.2f 秒" %
          (CATEGORIES, SERIES_NAME, SERIES_VALUES, TIME_DIFF))
    return 0


if __name__ == "__main__":
    sys.exit(main())
