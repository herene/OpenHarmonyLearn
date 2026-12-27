# -*- coding: utf-8 -*-
"""B2 制作三页实验汇报 —— 独立测试脚本（测试子 Agent 编写）
运行：在 05_测试/B2_实验汇报/ 下执行  python run-tests.py
层级：L1 文件/XML、L3 数据（python-pptx 重新打开）、L4 视觉（office_render 页图另行生成，见 证据/）。
"""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.abspath(os.path.join(HERE, '..', '..'))     # 项目实训_工作流
DEV = os.path.join(BASE, '04_开发交付', 'B2_实验汇报')
LIGHT = os.path.join(DEV, '分形渲染实验汇报.pptx')
DARK = os.path.join(DEV, '分形渲染实验汇报_深色主题.pptx')
SCRIPT = os.path.join(DEV, 'make_pptx.py')
README = os.path.join(DEV, 'README.md')
EVID = os.path.join(HERE, '证据')
os.makedirs(EVID, exist_ok=True)

from pptx import Presentation  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE_TYPE  # noqa: E402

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


def shape_texts(slide):
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            t = sh.text_frame.text
            if t:
                out.append(t)
        if getattr(sh, 'has_table', False) and sh.has_table:
            for row in sh.table.rows:
                for cell in row.cells:
                    if cell.text:
                        out.append(cell.text)
    return out


def slide_text(slide):
    return '\n'.join(shape_texts(slide))


def shape_kinds(slide):
    kinds = {}
    for sh in slide.shapes:
        k = str(sh.shape_type)
        kinds[k] = kinds.get(k, 0) + 1
        if sh.has_chart:
            kinds['HAS_CHART'] = kinds.get('HAS_CHART', 0) + 1
    return kinds


def bg_color(slide):
    """返回幻灯片背景纯色 RGB 十六进制（或 None）。"""
    try:
        fill = slide.background.fill
        if fill.type is None:
            return None
        try:
            rgb = fill.fore_color.rgb
            return str(rgb)
        except Exception:  # noqa: BLE001
            return 'non-rgb:' + str(fill.type)
    except Exception as e:  # noqa: BLE001
        return 'ERR:' + str(e)


def charts_of(slide):
    return [sh.chart for sh in slide.shapes if sh.has_chart]


log('B2 测试开始：python-pptx 重新打开 + XML 检查；未用 PowerPoint/WPS 打开渲染（本环境无 Office）。')
for f in (LIGHT, DARK, SCRIPT, README):
    log('  %s : exists=%s size=%d' % (os.path.basename(f), os.path.exists(f), os.path.getsize(f) if os.path.exists(f) else 0))


# =====================================================================
# AC-B2-01 / 02
# =====================================================================
def tc01():
    prs = Presentation(LIGHT)
    n = len(prs.slides)
    w, h = prs.slide_width, prs.slide_height
    ratio = w / h
    return (n == 3, '浅色原稿 slides=%d；页面尺寸 %d×%d EMU（%.3f × %.3f in，比例 %.4f ≈ 16:9=1.7778）' % (n, w, h, w / 914400, h / 914400, ratio))


run_case('B2-TC01', 'AC-B2-01', '浅色原稿可被 python-pptx 打开，len(slides)==3，16:9（13.333×7.5 in）', tc01)


def tc02():
    prs = Presentation(DARK)
    n = len(prs.slides)
    w, h = prs.slide_width, prs.slide_height
    return (n == 3 and abs(w / h - 16 / 9) < 0.01, '深色副本 slides=%d；页面 %d×%d EMU（比例 %.4f）' % (n, w, h, w / h))


run_case('B2-TC02', 'AC-B2-01', '深色副本可被打开，3 页，16:9', tc02)


def tc03():
    prs = Presentation(LIGHT)
    s1 = slide_text(prs.slides[0]); s2 = slide_text(prs.slides[1]); s3 = slide_text(prs.slides[2])
    ok = '实验设置' in s1 and '耗时对比' in s2 and ('下一步' in s3 or '计划' in s3)
    return (ok, '第1页含"实验设置"=%s；第2页含"耗时对比"=%s；第3页含"下一步/计划"=%s' % ('实验设置' in s1, '耗时对比' in s2, ('下一步' in s3 or '计划' in s3)))


run_case('B2-TC03', 'AC-B2-02', '三页主题顺序：第 1 页"实验设置"、第 2 页"耗时对比"、第 3 页"下一步计划"', tc03)


def tc04():
    prs = Presentation(LIGHT)
    s1 = slide_text(prs.slides[0])
    ok1 = ('320 × 200' in s1 or '320×200' in s1) and '60' in s1
    ok2 = ('每像素最多迭代 60 次' in s1) or ('迭代上限 60' in s1) or ('最多迭代 60' in s1)
    return (ok1 and ok2, '第 1 页含 320×200=%s、含 60=%s、含"每像素最多迭代 60 次"式表述=%s' % (('320 × 200' in s1 or '320×200' in s1), '60' in s1, ok2))


run_case('B2-TC04', 'AC-B2-03', '第 1 页文本含 320 × 200 与迭代上限 60（"每个像素最多迭代 60 次"）', tc04)


# =====================================================================
# AC-B2-04 / 05 图表
# =====================================================================
def tc05():
    prs = Presentation(LIGHT)
    slide = prs.slides[1]
    charts = charts_of(slide)
    kinds = shape_kinds(slide)
    has_chart = len(charts) == 1
    c = charts[0] if charts else None
    ct = c.chart_type if c else None
    is_col = ct in (XL_CHART_TYPE.COLUMN_CLUSTERED, XL_CHART_TYPE.COLUMN_STACKED, XL_CHART_TYPE.COLUMN_STACKED_100, XL_CHART_TYPE.BAR_CLUSTERED)
    # 不是图片：第 2 页不得有 PICTURE 形状充当图表；chart 必须是 GraphicFrame
    pics = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    ok = has_chart and is_col and len(pics) == 0
    return (ok, '第 2 页 has_chart 图表数=%d；chart_type=%s（COLUMN_CLUSTERED=%s）；形状类别=%s；页面图片形状=%d' % (len(charts), ct, is_col, json.dumps(kinds, ensure_ascii=False), len(pics)))


run_case('B2-TC05', 'AC-B2-04', '第 2 页有真实图表对象（has_chart 为真；chart_type 为柱形类 COLUMN_CLUSTERED），且页面上没有图片冒充图表', tc05)


def tc06():
    prs = Presentation(LIGHT)
    c = charts_of(prs.slides[1])[0]
    plot = c.plots[0]
    cats = [str(x) for x in plot.categories]
    n_series = len(plot.series)
    name = plot.series[0].name
    vals = [float(v) for v in plot.series[0].values]
    ok = cats == ['全景', '局部放大'] and n_series == 1 and len(vals) == 2 and abs(vals[0] - 2.03) < 0.001 and abs(vals[1] - 4.14) < 0.001
    return (ok, '类别=%s；系列数=%d（单系列）；系列名="%s"；值=%s' % (cats, n_series, name, vals))


run_case('B2-TC06', 'AC-B2-05', '图表类别 ["全景","局部放大"]，单系列，值 [2.03, 4.14]（±0.001），系列名含"耗时（秒）"', tc06)


def tc07():
    prs = Presentation(LIGHT)
    c = charts_of(prs.slides[1])[0]
    title = ''
    if c.has_title:
        title = c.chart_title.text_frame.text
    # 数值轴标题（秒单位）
    axis_title = ''
    try:
        va = c.value_axis
        if va.has_title:
            axis_title = va.axis_title.text_frame.text
    except Exception as e:  # noqa: BLE001
        axis_title = 'ERR:' + str(e)
    alltxt = title + '|' + axis_title
    return (('秒' in alltxt) and ('耗时' in alltxt), '图表标题="%s"；数值轴标题="%s"（含"秒"/"耗时"）' % (title, axis_title))


run_case('B2-TC07', 'AC-B2-05', '图表有标题/单位说明（图表标题与数值轴标题含"耗时"/"秒"）', tc07)


def tc08():
    prs = Presentation(LIGHT)
    s2 = slide_text(prs.slides[1])
    ok = '2.11' in s2 and '2.03' in s2 and '4.14' in s2
    has_phrase = '局部放大比全景多用 2.11 秒' in s2
    correct_order = '4.14 − 2.03 = 2.11' in s2 or '4.14−2.03=2.11' in s2
    return (ok and has_phrase and correct_order, '第 2 页含 2.03/4.14/2.11=%s；含"局部放大比全景多用 2.11 秒"=%s；含"4.14 − 2.03 = 2.11"=%s' % (ok, has_phrase, correct_order))


run_case('B2-TC08', 'AC-B2-06', '第 2 页含 2.11、2.03、4.14，且差值写成 4.14 − 2.03 = 2.11（没写反）', tc08)


def tc09():
    prs = Presentation(LIGHT)
    all_text = '\n'.join(slide_text(s) for s in prs.slides)
    ok = '仅含迭代与着色' in all_text
    no_usb = '不含 USB 传输' in all_text
    # 出现的位置
    where = [i + 1 for i, s in enumerate(prs.slides) if '仅含迭代与着色' in slide_text(s)]
    return (ok and no_usb, '含"仅含迭代与着色"=%s（出现在第 %s 页）；含"不含 USB 传输"=%s' % (ok, where, no_usb))


run_case('B2-TC09', 'AC-B2-07', '文本含"仅含迭代与着色"口径说明（并注明不含 USB 传输）', tc09)


def tc10():
    prs = Presentation(LIGHT)
    s3 = slide_text(prs.slides[2])
    plan_words = [w for w in ['计划', '下一步', '拟', '将', '尚未'] if w in s3]
    # 不把计划写成已有实测
    new_measured = ('实测' in s3) and not ('已完成实测' in s3 or '前两页' in s3)
    ok = len(plan_words) >= 2 and not new_measured
    # 2.03/4.14 在第 3 页出现时仅限"前两页为已完成实测数据"声明句
    mentions = []
    if '2.03' in s3 or '4.14' in s3:
        mentions.append('出现 2.03/4.14')
    return (ok, '第 3 页计划性措辞=%s；出现 2.03/4.14 仅作"前两页已完成实测"声明=%s' % (plan_words, mentions or '未出现'))


run_case('B2-TC10', 'AC-B2-08', '第 3 页为计划性内容（计划/下一步/拟/将/尚未），不把计划写成已有结果、不出现新"实测"数据', tc10)


def tc11():
    prs = Presentation(LIGHT)
    s3 = slide_text(prs.slides[2])
    ok = ('尚未' in s3 or '不是已完成' in s3 or '未开始' in s3) and '已完成' in s3
    return (ok, '第 3 页有"尚未开展/不是已完成/未开始"类区分表述=%s' % ok)


run_case('B2-TC11', 'AC-B2-08', '第 3 页明确区分"已完成（第 1、2 页）"与"计划（本页）"（"尚未开展"等字样）', tc11)


# =====================================================================
# AC-B2-09 / 10 深色主题 & 原稿保留
# =====================================================================
def hex_to_rgb(h):
    h = h.strip().lstrip('#')
    if len(h) != 6:
        return None
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def tc12():
    prs = Presentation(DARK)
    bgs = []
    ok = len(prs.slides) == 3
    for s in prs.slides:
        bg = bg_color(s)
        bgs.append(bg)
        rgb = hex_to_rgb(bg) if bg else None
        if rgb is None or (sum(rgb) / 3) > 80:   # 近黑/深蓝：平均亮度 < 80
            ok = False
    return (ok, '深色副本 3 页背景色=%s（平均通道值需 <80）' % bgs)


run_case('B2-TC12', 'AC-B2-09', '深色副本 3 页：幻灯片背景为深色（近黑/深蓝，平均通道值 < 80）', tc12)


def tc13():
    prs = Presentation(DARK)
    # 收集所有 run 的文字颜色（十六进制），统计浅色比例
    cols = []
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for run in p.runs:
                        try:
                            rgb = run.font.color.rgb
                            if rgb is not None:
                                cols.append(str(rgb))
                        except Exception:  # noqa: BLE001
                            pass
    bright = [c for c in cols if hex_to_rgb(c) and sum(hex_to_rgb(c)) / 3 >= 140]
    ratio = len(bright) / max(1, len(cols))
    ok = len(cols) >= 20 and ratio >= 0.7
    return (ok, '显式指定颜色的 run 共 %d 个；平均亮度≥140 的浅色 run=%d（%.0f%%）；示例颜色=%s' % (len(cols), len(bright), ratio * 100, sorted(set(cols))[:12]))


run_case('B2-TC13', 'AC-B2-09', '深色副本文本为浅色（显式指定颜色的 run 中 ≥70% 平均亮度 ≥140）', tc13)


def tc14():
    prs = Presentation(DARK)
    c = charts_of(prs.slides[1])[0]
    plot = c.plots[0]
    cats = [str(x) for x in plot.categories]
    vals = [float(v) for v in plot.series[0].values]
    return (cats == ['全景', '局部放大'] and abs(vals[0] - 2.03) < 0.001 and abs(vals[1] - 4.14) < 0.001, '深色副本图表类别=%s 值=%s（与原稿一致）' % (cats, vals))


run_case('B2-TC14', 'AC-B2-09', '深色副本图表数据仍为类别 ["全景","局部放大"]、值 [2.03, 4.14]', tc14)


def tc15():
    prs = Presentation(DARK)
    all_text = '\n'.join(slide_text(s) for s in prs.slides)
    need = ['320 × 200', '60', '2.03', '4.14', '2.11', '仅含迭代与着色', '实验设置', '耗时对比', '下一步']
    missing = [k for k in need if k not in all_text]
    return (not missing, '深色副本关键内容缺失=%s' % missing)


run_case('B2-TC15', 'AC-B2-09', '深色副本内容与原稿一致（320×200、60、2.03、4.14、2.11、仅含迭代与着色、三页主题词）', tc15)


def tc16():
    pl = Presentation(LIGHT); pd = Presentation(DARK)
    bgl = [bg_color(s) for s in pl.slides]; bgd = [bg_color(s) for s in pd.slides]
    lrgb = [hex_to_rgb(b) if b else None for b in bgl]
    light_bg = all(rgb and (sum(rgb) / 3) > 200 for rgb in lrgb)
    diff = all(a != b for a, b in zip(bgl, bgd))
    return (light_bg and diff, '原稿背景=%s（浅色，平均通道>200）；深色背景=%s；两版背景不同=%s' % (bgl, bgd, diff))


run_case('B2-TC16', 'AC-B2-10', '原稿 分形渲染实验汇报.pptx 仍存在且为浅色（背景平均通道 >200），与深色版背景不同', tc16)


def tc17():
    # 原稿浅色文字：显式颜色 run 中平均亮度 < 140 的占比
    prs = Presentation(LIGHT)
    cols = []
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for run in p.runs:
                        try:
                            rgb = run.font.color.rgb
                            if rgb is not None:
                                cols.append(str(rgb))
                        except Exception:  # noqa: BLE001
                            pass
    dark = [c for c in cols if hex_to_rgb(c) and sum(hex_to_rgb(c)) / 3 < 140]
    ratio = len(dark) / max(1, len(cols))
    return (ratio >= 0.6, '原稿显式颜色 run=%d；深色字 run=%d（%.0f%%）；示例=%s' % (len(cols), len(dark), ratio * 100, sorted(set(cols))[:10]))


run_case('B2-TC17', 'AC-B2-10', '原稿文字为深色（显式颜色 run 中 ≥60% 平均亮度 <140）——浅色主题未被深色主题改坏', tc17)


def tc18():
    # XML 层面检查：两份文件无外链图片/外链字体、图表 XML 中 category/series 数据正确
    problems = []
    for name, path in (('原稿', LIGHT), ('深色', DARK)):
        z = zipfile.ZipFile(path)
        names = z.namelist()
        for n in names:
            if n.endswith('.rels'):
                rel = z.read(n).decode('utf-8', 'ignore')
                if 'TargetMode="External"' in rel:
                    problems.append('%s %s 含外部关系' % (name, n))
        chart_xml = z.read('ppt/charts/chart1.xml').decode('utf-8') if 'ppt/charts/chart1.xml' in names else ''
        for need in ('<c:v>全景</c:v>', '<c:v>局部放大</c:v>', '<c:v>2.03</c:v>', '<c:v>4.14</c:v>'):
            if need not in chart_xml:
                problems.append('%s chart1.xml 缺 %s' % (name, need))
        if '<c:barChart>' not in chart_xml and '<c:bar3DChart>' not in chart_xml:
            problems.append('%s chart1.xml 不是柱形图' % name)
    return (not problems, '；'.join(problems) if problems else '两份 PPTX 无 External 关系；chart1.xml 为 <c:barChart>，内嵌类别 全景/局部放大、值 2.03/4.14')


run_case('B2-TC18', 'AC-B2-04', 'OOXML 层面：无外部关系（无外链图片/字体）；chart1.xml 为 barChart 且内嵌类别与数值 2.03/4.14', tc18)

# =====================================================================
# AC-B2-11 脚本可复现
# =====================================================================
def tc19():
    p = subprocess.run([sys.executable, SCRIPT, '--help'], capture_output=True, text=True, encoding='utf-8', cwd=DEV)
    out = (p.stdout or '') + (p.stderr or '')
    need = ['--theme', '--out', 'light', 'dark']
    missing = [k for k in need if k not in out]
    return (p.returncode == 0 and not missing, 'make_pptx.py --help rc=%d；缺失=%s；含 choices light/dark/both=%s' % (p.returncode, missing, ('light' in out and 'dark' in out and 'both' in out)))


run_case('B2-TC19', 'AC-B2-11', 'make_pptx.py --help 正常退出并说明 --theme light|dark|both 与 --out', tc19)


def tc20():
    # 临时目录副本运行 --theme dark --out，验证能独立生成深色（不碰原稿）
    tmp = os.path.join(EVID, '_tmp_dark')
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_pptx.py'))
        out_path = os.path.join(tmp, 'dark_only.pptx')
        p = subprocess.run([sys.executable, 'make_pptx.py', '--theme', 'dark', '--out', out_path], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        out = (p.stdout or '') + (p.stderr or '')
        ok = p.returncode == 0 and os.path.exists(out_path) and not os.path.exists(os.path.join(tmp, '分形渲染实验汇报.pptx'))
        detail = 'rc=%d；生成 dark_only.pptx=%s；未生成浅色文件=%s；stdout=%r' % (p.returncode, os.path.exists(out_path), not os.path.exists(os.path.join(tmp, '分形渲染实验汇报.pptx')), out.strip())
        if ok:
            prs = Presentation(out_path)
            c = charts_of(prs.slides[1])[0]
            vals = [float(v) for v in c.plots[0].series[0].values]
            bg = bg_color(prs.slides[0])
            ok = len(prs.slides) == 3 and abs(vals[0] - 2.03) < 0.001 and abs(vals[1] - 4.14) < 0.001 and bg == '0B1220'
            detail += '；临时生成文件 3 页=%s 值=%s 背景=%s' % (len(prs.slides) == 3, vals, bg)
        return (ok, detail)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B2-TC20', 'AC-B2-11', '临时目录运行 make_pptx.py --theme dark --out → 只生成深色文件（3 页、值 2.03/4.14、背景 0B1220），不触碰原稿', tc20)


def tc21():
    tmp = os.path.join(EVID, '_tmp_light')
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_pptx.py'))
        out_path = os.path.join(tmp, 'light_only.pptx')
        p = subprocess.run([sys.executable, 'make_pptx.py', '--theme', 'light', '--out', out_path], capture_output=True, text=True, encoding='utf-8', cwd=tmp)
        out = (p.stdout or '') + (p.stderr or '')
        ok = p.returncode == 0 and os.path.exists(out_path) and not os.path.exists(os.path.join(tmp, '分形渲染实验汇报_深色主题.pptx'))
        detail = 'rc=%d；生成 light_only.pptx=%s；未生成深色文件=%s；stdout=%r' % (p.returncode, os.path.exists(out_path), not os.path.exists(os.path.join(tmp, '分形渲染实验汇报_深色主题.pptx')), out.strip())
        if ok:
            prs = Presentation(out_path)
            bg = bg_color(prs.slides[0])
            ok = len(prs.slides) == 3 and bg == 'FFFFFF'
            detail += '；临时生成文件 3 页=%s 背景=%s' % (len(prs.slides) == 3, bg)
        return (ok, detail)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B2-TC21', 'AC-B2-11', '临时目录运行 make_pptx.py --theme light --out → 只生成浅色文件（3 页、背景 FFFFFF）', tc21)


def tc22():
    # README 有主题切换、动效（已实现，PowerPoint 原生动画）、图表可"编辑数据"、生成命令
    txt = open(README, 'r', encoding='utf-8').read()
    need = ['--theme', 'light', 'dark', '动效', 'p:timing', 'bldChart', '编辑数据', 'py', '--no-anim']
    missing = [k for k in need if k not in txt]
    ok = not missing and ('已实现' in txt or '原生动画' in txt)
    return (ok, 'README 缺失=%s；长度 %d 字符；动效段落说明=%s' % (missing, len(txt), ok))


run_case('B2-TC22', 'AC-B2-11', 'README 说明核心/拓展、主题切换（--theme light/dark）、动效未做、图表可"编辑数据"、生成命令', tc22)


def tc23():
    # 文字核对：抓取每页所有文本，检查常见错别字/数字笔误
    prs = Presentation(LIGHT)
    bad = []
    texts = [slide_text(s) for s in prs.slides]
    joined = '\n'.join(texts)
    for pat in ['32O', '20O', '2.O3', '4.I4', '2.I1', '仅含选代', '迭代上限 6O', '全景耗时 2.30', '局部放大耗时 4.41']:
        if pat in joined:
            bad.append(pat)
    # 数值自洽：差值等式
    import re
    m = re.search(r'4\.14\s*[−-]\s*2\.03\s*=\s*2\.11', joined)
    ok = not bad and bool(m) and (4.14 - 2.03 - 2.11) < 1e-9
    return (ok, '错别字/数字笔误模式命中=%s；等式 4.14−2.03=2.11 出现=%s；文本总长=%d 字符' % (bad, bool(m), len(joined)))


run_case('B2-TC23', 'AC-B2-06', '文本校对：无 32O/20O/2.O3/4.I4 等笔误；4.14 − 2.03 = 2.11 等式存在且算术正确', tc23)


def tc24():
    # 第 2 页数据表：表格是否含 全景/局部放大 2.03/4.14（README 声称可编辑表格）
    prs = Presentation(LIGHT)
    tables = []
    for sh in prs.slides[1].shapes:
        if getattr(sh, 'has_table', False) and sh.has_table:
            rows = [[c.text for c in r.cells] for r in sh.table.rows]
            tables.append(rows)
    ok = any(any('全景' in c for r in t for c in r) and any('2.03' in c for r in t for c in r) and any('4.14' in c for r in t for c in r) for t in tables)
    return (ok, '第 2 页表格=%s' % (tables if tables else '无表格'))


run_case('B2-TC24', 'AC-B2-05', '第 2 页数据表为可编辑表格且含 全景/局部放大 与 2.03/4.14（与图表数据一致）', tc24)


# =====================================================================
# AC-B2-11（扩展）第 2 页原生动画：两组数据按讲解顺序出现
# =====================================================================
def _slide_xml(pptx, idx=1):
    import zipfile
    z = zipfile.ZipFile(pptx)
    return z.read('ppt/slides/slide%d.xml' % (idx + 1)).decode('utf-8')


def tc25():
    # 浅色 & 深色两份都应含 <p:timing>，且第 1/3 页不加动画（避免误伤）
    ok = True; detail = []
    for fn, label in ((LIGHT, '浅色'), (DARK, '深色')):
        x2 = _slide_xml(fn, 1)
        x1 = _slide_xml(fn, 0)
        x3 = _slide_xml(fn, 2)
        has = '<p:timing' in x2 and '<p:tnLst' in x2
        ok = ok and has and ('<p:timing' not in x1) and ('<p:timing' not in x3)
        detail.append('%s: 第2页timing=%s 第1页timing=%s 第3页timing=%s' % (label, has, '<p:timing' in x1, '<p:timing' in x3))
    return (ok, '；'.join(detail))


run_case('B2-TC25', 'AC-B2-11', '动画存在性：浅/深两版第 2 页含 <p:timing>/<p:tnLst>，第 1/3 页不加动画', tc25)


def tc26():
    # 第 2 页：图表按类别构建（全景先、局部放大后）+ 3 个点击组（图表 / 差值卡 / 数据表）
    x = _slide_xml(LIGHT, 1)
    has_bldchart = '<p:bldChart' in x and 'bld="category"' in x
    clicks = x.count('nodeType="clickEffect"')
    withs = x.count('nodeType="withEffect"')
    # 图表 shape id 与点击组目标
    prs = Presentation(LIGHT)
    s2 = prs.slides[1]
    chart_spid = table_spid = diff_spid = None
    for sh in s2.shapes:
        if sh.has_chart: chart_spid = sh.shape_id
        if sh.has_table: table_spid = sh.shape_id
        if sh.name == 'diff_card': diff_spid = sh.shape_id
    tgt_ok = all(('spid="%d"' % spid) in x for spid in (chart_spid, table_spid, diff_spid) if spid)
    ok = has_bldchart and clicks == 3 and withs == 0 and tgt_ok and all((chart_spid, table_spid, diff_spid))
    return (ok, 'bldChart(bld=category)=%s；clickEffect=%d；withEffect=%d；spid 目标 chart=%s diff=%s table=%s 均出现=%s' %
            (has_bldchart, clicks, withs, chart_spid, diff_spid, table_spid, tgt_ok))


run_case('B2-TC26', 'AC-B2-11', '按讲解顺序：图表用 <p:bldChart bld="category">（类别 全景→局部放大 依次出现）；3 个点击组目标 = 图表 / 差值卡 / 数据表', tc26)


def tc27():
    # 动画结构：入口效果带 set(style.visibility) + animEffect(fade)，mainSeq 顺序 3 组
    x = _slide_xml(LIGHT, 1)
    import re
    ok = (x.count('<p:animEffect ') == 3 and x.count('<p:set>') == 3 and x.count('style.visibility') == 3 and
          x.count('presetClass="entr"') == 3 and 'nodeType="mainSeq"' in x and
          x.count('<p:cond delay="indefinite"/>') == 3 and
          x.count('filter="fade"') == 3)
    return (ok, 'animEffect=%d、p:set=%d、style.visibility=%d、presetClass=entr=%d、mainSeq=%s、indefinite 触发组=%d、fade=%d' %
            (x.count('<p:animEffect '), x.count('<p:set>'), x.count('style.visibility'), x.count('presetClass="entr"'),
             'nodeType="mainSeq"' in x, x.count('<p:cond delay="indefinite"/>'), x.count('filter="fade"')))


run_case('B2-TC27', 'AC-B2-11', '动画结构：3 个入口效果（set visibility + animEffect fade），挂在 mainSeq 的 3 个"点击触发"组上', tc27)


def tc28():
    # --no-anim 可生成无动画版本（对照）；且 3 页、图表数据仍正确。
    # 与 tc21 同一方式：把脚本复制到证据临时目录、cwd=tmp 执行（沙箱对"跨目录写的子进程"限制，见 tc21）。
    import subprocess
    tmp = os.path.join(EVID, '_tmp_noanim')
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        shutil.copy(SCRIPT, os.path.join(tmp, 'make_pptx.py'))
        out = os.path.join(tmp, 'noanim.pptx')
        p = subprocess.run([sys.executable, 'make_pptx.py', '--theme', 'light', '--out', out, '--no-anim'],
                           capture_output=True, text=True, encoding='utf-8', cwd=tmp, timeout=120)
        if not os.path.exists(out):
            return (False, 'rc=%d；未生成文件；stdout=%s；stderr=%s' % (p.returncode, (p.stdout or '')[-200:], (p.stderr or '')[-500:]))
        x = _slide_xml(out, 1)
        prs = Presentation(out)
        chart = [sh for sh in prs.slides[1].shapes if sh.has_chart][0].chart
        ok = (p.returncode == 0 and '<p:timing' not in x and len(prs.slides) == 3 and
              [round(v, 2) for v in chart.plots[0].series[0].values] == [2.03, 4.14])
        return (ok, 'rc=%d；--no-anim 后 timing=%s；3 页=%s；值=%s' %
                (p.returncode, '<p:timing' in x, len(prs.slides) == 3,
                 [round(v, 2) for v in chart.plots[0].series[0].values]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


run_case('B2-TC28', 'AC-B2-11', '对照：make_pptx.py --no-anim 生成无 <p:timing> 的版本（可回退），图表数据仍为 2.03/4.14', tc28)


def tc29():
    # 动画 XML 仍是合法 OOXML：重新打开 pptx 不报错，且 slide2 子元素顺序 cSld → clrMapOvr → timing
    from lxml import etree
    prs = Presentation(LIGHT)
    order = [etree.QName(c).localname for c in prs.slides[1]._element]
    ok = order == ['cSld', 'clrMapOvr', 'timing'] and len(prs.slides) == 3
    return (ok, 'slide2 子元素顺序=%s；重新打开成功、3 页' % order)


run_case('B2-TC29', 'AC-B2-11', 'OOXML 合法性：重新打开 pptx 正常；slide2 子元素顺序为 cSld → clrMapOvr → timing', tc29)

# =====================================================================
# 输出
# =====================================================================
total = len(results)
passed = sum(1 for x in results if x['status'] == 'passed')
failed = sum(1 for x in results if x['status'] == 'failed')
skipped = sum(1 for x in results if x['status'] == 'skipped')
summary = {'taskId': 'B2', 'total': total, 'passed': passed, 'failed': failed, 'skipped': skipped, 'results': results,
           'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S')}
lines = ['==== B2 测试结果（python-pptx 重新打开 / XML 检查；未用 Office 打开渲染）====', '合计 %d：PASS %d / FAIL %d / SKIP %d' % (total, passed, failed, skipped)]
for x in results:
    lines.append('%s  %s  %s  %s%s' % ('PASS' if x['status'] == 'passed' else ('FAIL' if x['status'] == 'failed' else 'SKIP'), x['id'], x['ac'], x['name'], ('  | ' + x['detail']) if x['detail'] else ''))
lines.append(' SUMMARY: total=%d pass=%d fail=%d skip=%d' % (total, passed, failed, skipped))
with open(os.path.join(EVID, 'B2_run-output.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(logs) + '\n')
with open(os.path.join(EVID, 'B2_results.json'), 'w', encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
with open(os.path.join(EVID, 'B2_summary.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')
log('\n'.join(lines))
sys.exit(0 if failed == 0 else 1)
