// A1 可撤销的随手白板 —— 独立测试脚本（测试子 Agent 编写）
// 运行：在 05_测试/A1_随手白板/ 下执行  node run-tests.mjs
// 层级：L1 静态（源码/外链/选择器）、L2 DOM 仿真（Node vm + 测试侧最小 DOM 桩，非真实浏览器）。
// 输出：控制台 PASS/FAIL 汇总 + 证据/A1_run-output.txt + 证据/A1_results.json + 证据/A1_summary.txt
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadPage, readStatic, makeEvent, createRunner, projectPath } from '../_tools/dom_sim.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEV = projectPath('04_开发交付', 'A1_随手白板');
const CORE = path.join(DEV, '白板.html');
const REDO = path.join(DEV, '白板_重做版.html');
const r = createRunner('A1', HERE);

r.log('A1 测试开始：DOM 仿真（Node vm + 最小 DOM 桩）；NOT a real browser test.');
r.log('交付物：' + CORE);
r.log('交付物：' + REDO);

// ---------- 工具：加载一个页面并准备事件派发 ----------
function open(file) {
  const page = loadPage(file);
  const canvas = page.doc.getElementById('board');
  const app = page.win.__app;
  const ctx = page.canvasCtxs.get(canvas);
  const drawStroke = (points, color) => {
    // 画一笔：mousedown 在首点，mousemove 在其余点，mouseup 在 window
    const p0 = points[0];
    canvas.dispatchEvent(makeEvent('mousedown', { clientX: p0[0], clientY: p0[1], button: 0 }));
    for (const p of points.slice(1)) page.win.dispatchEvent(makeEvent('mousemove', { clientX: p[0], clientY: p[1], button: 0 }));
    page.win.dispatchEvent(makeEvent('mouseup', { clientX: points[points.length - 1][0], clientY: points[points.length - 1][1], button: 0 }));
  };
  const selColor = (c) => {
    const sw = page.doc.querySelector(`.swatch[data-color="${c}"]`);
    sw.click();
    return sw;
  };
  const clickId = (id) => page.doc.getElementById(id).click();
  return { page, canvas, app, ctx, drawStroke, selColor, clickId };
}

// =====================================================================
// L1 静态检查（AC-A1-01 等）
// =====================================================================
await r.run('A1-TC01', 'AC-A1-01', '两版均为单 HTML 文件，无 http(s) 外链、无外部 script/src、无外部 link/href、无 <img>', () => {
  const problems = [];
  for (const [name, file] of [['白板.html', CORE], ['白板_重做版.html', REDO]]) {
    if (!fs.existsSync(file)) { problems.push(name + ' 不存在'); continue; }
    const st = readStatic(file);
    if (/https?:\/\//i.test(st.html)) problems.push(name + ' 含 http(s):// 文本');
    const extScripts = st.scripts.filter(s => s.src);
    if (extScripts.length) problems.push(name + ' 含外部 <script src>');
    if (/\bsrc\s*=/i.test(st.html) && /<script[^>]*\bsrc\s*=/i.test(st.html)) problems.push(name + ' script src');
    if (st.links.some(l => /href\s*=\s*["']?(https?:)?\/\//i.test(l))) problems.push(name + ' 含外部 <link href>');
    if (st.imgs.length) problems.push(name + ' 含 <img>');
    if (/@import\s+url|url\(\s*["']?https?:/i.test(st.html)) problems.push(name + ' CSS 外链');
    if (st.html.includes('\u0000')) problems.push(name + ' NUL');
  }
  return [problems.length === 0, problems.length ? problems.join('; ') : '两文件均 0 外链；内联 script 数 ' + readStatic(CORE).scripts.length + '/' + readStatic(REDO).scripts.length];
});

await r.run('A1-TC02', 'AC-A1-01', '核心版 DOM 具备画布 canvas#board（2D 上下文）与工具栏：3 个颜色按钮、撤销、清空、笔画数', () => {
  const s = open(CORE);
  const hasCanvas = !!s.canvas && typeof s.canvas.getContext === 'function' && s.canvas.getContext('2d') !== null;
  const sw = s.page.doc.querySelectorAll('.swatch');
  const colors = sw.map(e => e.getAttribute('data-color'));
  const hasUndo = !!s.page.doc.getElementById('btn-undo') && s.page.doc.getElementById('btn-undo').textContent.includes('撤销');
  const hasClear = !!s.page.doc.getElementById('btn-clear') && s.page.doc.getElementById('btn-clear').textContent.includes('清空');
  const countOk = /笔画数/.test(s.page.doc.getElementById('stroke-count').textContent);
  const ok = hasCanvas && sw.length === 3 && ['blue', 'green', 'orange'].every(c => colors.includes(c)) && hasUndo && hasClear && countOk && s.page.errors.length === 0;
  return [ok, `canvas=${hasCanvas} swatches=${JSON.stringify(colors)} undo=${hasUndo} clear=${hasClear} count=${countOk} initErrors=${s.page.errors.length}`];
});

await r.run('A1-TC03', 'AC-A1-01', '两版初始化执行内联脚本无异常（无控制台 error、无未捕获异常）', () => {
  const a = open(CORE), b = open(REDO);
  const ok = a.page.errors.length === 0 && b.page.errors.length === 0 && a.page.consoleStub._errors.length === 0 && b.page.consoleStub._errors.length === 0;
  return [ok, `core errors=${a.page.errors.length}, redo errors=${b.page.errors.length}`];
});

// =====================================================================
// L2 DOM 仿真：绘制与笔画（AC-A1-02）
// =====================================================================
await r.run('A1-TC04', 'AC-A1-02', 'mousedown → 2×mousemove → mouseup 生成 1 笔；该笔 points 长度=3（按下点+2 移动点）；笔画数=1', () => {
  const s = open(CORE);
  s.drawStroke([[120, 120], [180, 160], [240, 200]]);
  const st = s.app.getStrokes();
  const ok = st.length === 1 && st[0].points.length === 3 && st[0].color === 'blue' &&
    s.page.doc.getElementById('stroke-count').textContent === '笔画数：1';
  return [ok, `strokes=${st.length} points=${st[0] && st[0].points.length} color=${st[0] && st[0].color} count="${s.page.doc.getElementById('stroke-count').textContent}"`];
});

await r.run('A1-TC05', 'AC-A1-02', '鼠标按下→拖动画 3 笔：每笔一条独立路径（画布上 stroke 次数=3，每条 path 点数与笔一致）', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20], [30, 30]]);
  s.drawStroke([[100, 100], [110, 110]]);
  s.drawStroke([[200, 50], [220, 80], [240, 110], [260, 140]]);
  const st = s.app.getStrokes();
  const draws = s.ctx._ops.filter(o => o.op === 'stroke');
  // 每次重绘都会重画全部笔，所以取"最后一次重绘的 3 条 stroke"
  const last3 = draws.slice(-3).map(d => d.path.length);
  const ok = st.length === 3 && st.every(x => x.points.length >= 2) && last3.length === 3 && last3[0] === 3 && last3[1] === 2 && last3[2] === 4;
  return [ok, `strokes=${st.length} 每笔点数=${JSON.stringify(st.map(x => x.points.length))} 最后重绘 3 条 path 点数=${JSON.stringify(last3)}`];
});

await r.run('A1-TC06', 'AC-A1-02', 'mouseup 之后再 mousemove 不增加该笔线段（笔画数仍 1、点数不变）', () => {
  const s = open(CORE);
  s.drawStroke([[50, 50], [100, 100], [150, 150]]);
  const before = JSON.stringify(s.app.getStrokes());
  for (const p of [[160, 160], [170, 180], [180, 200]]) s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: p[0], clientY: p[1] }));
  const after = JSON.stringify(s.app.getStrokes());
  const cnt = s.ctx._ops.filter(o => o.op === 'stroke').length;
  const ok = before === after && s.app.getStrokes().length === 1 && s.app.getStrokes()[0].points.length === 3;
  return [ok, `before==after:${before === after}; strokes=${s.app.getStrokes().length}; points=${s.app.getStrokes()[0].points.length}; stroke 调用次数=${cnt}`];
});

await r.run('A1-TC07', 'AC-A1-02', '边界：未经 mousedown 直接 mousemove 不画线（笔画数 0，无 stroke 调用）', () => {
  const s = open(CORE);
  const strokesBefore = s.ctx._ops.filter(o => o.op === 'stroke').length;
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 10, clientY: 10 }));
  s.canvas.dispatchEvent(makeEvent('mousemove', { clientX: 20, clientY: 20 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 30, clientY: 30 }));
  const ok = s.app.getStrokes().length === 0 && s.ctx._ops.filter(o => o.op === 'stroke').length === strokesBefore;
  return [ok, `strokes=${s.app.getStrokes().length}; stroke调用仍=${s.ctx._ops.filter(o => o.op === 'stroke').length}`];
});

await r.run('A1-TC08', 'AC-A1-02', '边界：mouseup 在 canvas 之外（window 上）触发也结束当前笔；之后 mousemove 不再追加', () => {
  const s = open(CORE);
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 50, clientY: 50, button: 0 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 80, clientY: 80 }));   // 画布外移动仍连线（README 取舍）
  s.page.win.dispatchEvent(makeEvent('mouseup', { clientX: 900, clientY: 900, button: 0 }));  // 画布外松开
  const n1 = s.app.getStrokes()[0].points.length;
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 300, clientY: 300 }));
  const n2 = s.app.getStrokes()[0].points.length;
  const ok = s.app.getStrokes().length === 1 && n1 === 2 && n2 === 2;
  return [ok, `松开后点数=${n2}（松开前 ${n1}，松开后移动不应再增）`];
});

await r.run('A1-TC09', 'AC-A1-02', '边界：右键（button=2）mousedown 不开始笔画', () => {
  const s = open(CORE);
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 50, clientY: 50, button: 2 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 80, clientY: 80 }));
  s.page.win.dispatchEvent(makeEvent('mouseup', { clientX: 80, clientY: 80 }));
  const ok = s.app.getStrokes().length === 0;
  return [ok, `右键后 strokes=${s.app.getStrokes().length}`];
});

// =====================================================================
// L2：颜色（AC-A1-03）
// =====================================================================
await r.run('A1-TC10', 'AC-A1-03', '3 个颜色选项（蓝/绿/橙），初始选中蓝色；点击绿色后选中态切换（.selected + aria-pressed）', () => {
  const s = open(CORE);
  const sw = s.page.doc.querySelectorAll('.swatch');
  const init = s.app.getCurrentColor();
  const blueSel = s.page.doc.querySelector('.swatch[data-color="blue"]').classList.contains('selected');
  const green = s.page.doc.querySelector('.swatch[data-color="green"]');
  green.click();
  const after = s.app.getCurrentColor();
  const ok = sw.length === 3 && init === 'blue' && blueSel && after === 'green' && green.classList.contains('selected') &&
    green.getAttribute('aria-pressed') === 'true' &&
    !s.page.doc.querySelector('.swatch[data-color="blue"]').classList.contains('selected') &&
    s.page.doc.querySelector('.swatch[data-color="blue"]').getAttribute('aria-pressed') === 'false';
  return [ok, `初始=${init} 点绿后=${after} 绿selected=${green.classList.contains('selected')} aria=${green.getAttribute('aria-pressed')}`];
});

await r.run('A1-TC11', 'AC-A1-03', '选色后画的笔记录该颜色：蓝→绿→橙 三笔颜色分别为 blue/green/orange，且重绘用对应色', () => {
  const s = open(CORE);
  s.selColor('blue'); s.drawStroke([[10, 10], [20, 20]]);
  s.selColor('green'); s.drawStroke([[30, 30], [40, 40]]);
  s.selColor('orange'); s.drawStroke([[50, 50], [60, 60]]);
  const st = s.app.getStrokes();
  const colors = st.map(x => x.color);
  const lastStrokes = s.ctx._ops.filter(o => o.op === 'stroke').slice(-3).map(o => o.strokeStyle);
  const m = { blue: '#3b82f6', green: '#22c55e', orange: '#f97316' };
  const ok = JSON.stringify(colors) === JSON.stringify(['blue', 'green', 'orange']) &&
    JSON.stringify(lastStrokes) === JSON.stringify([m.blue, m.green, m.orange]);
  return [ok, `笔颜色=${JSON.stringify(colors)} 重绘 strokeStyle=${JSON.stringify(lastStrokes)}`];
});

await r.run('A1-TC12', 'AC-A1-03', '切色不改已画笔颜色（已画蓝线在后续绿笔重绘后仍以蓝色描边）', () => {
  const s = open(CORE);
  s.selColor('blue'); s.drawStroke([[10, 10], [20, 20]]);
  s.selColor('green'); s.drawStroke([[30, 30], [40, 40]]);
  const draws = s.ctx._ops.filter(o => o.op === 'stroke');
  const lastTwo = draws.slice(-2).map(d => d.strokeStyle);
  const ok = JSON.stringify(s.app.getStrokes().map(x => x.color)) === '["blue","green"]' && lastTwo[0] === '#3b82f6' && lastTwo[1] === '#22c55e';
  return [ok, `最后重绘的 2 次 stroke 颜色=${JSON.stringify(lastTwo)}`];
});

// =====================================================================
// L2：撤销（AC-A1-04 / 05）
// =====================================================================
await r.run('A1-TC13', 'AC-A1-04', '画 3 笔后点一次"撤销"→ 笔数 2（撤掉最后一整笔）；再点一次 → 1', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20], [30, 30]]);
  s.drawStroke([[40, 40], [50, 50], [60, 60]]);
  s.drawStroke([[70, 70], [80, 80], [90, 90]]);
  s.clickId('btn-undo');
  const n1 = s.app.getStrokes().length;
  const c1 = s.page.doc.getElementById('stroke-count').textContent;
  s.clickId('btn-undo');
  const n2 = s.app.getStrokes().length;
  const c2 = s.page.doc.getElementById('stroke-count').textContent;
  const ok = n1 === 2 && n2 === 1 && c1 === '笔画数：2' && c2 === '笔画数：1';
  return [ok, `撤 1 次后 笔数=${n1}（${c1}）；撤 2 次后 笔数=${n2}（${c2}）`];
});

await r.run('A1-TC14', 'AC-A1-04', '撤销粒度是"整笔"不是"1 个点"：最后被撤的笔有 5 个采样点，撤销后该笔整条消失（笔数 2→1）、第一笔采样点完整', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20]]);
  s.drawStroke([[30, 30], [40, 40], [50, 50], [60, 60], [70, 70]]);
  const first = JSON.parse(JSON.stringify(s.app.getStrokes()[0]));
  const second = JSON.parse(JSON.stringify(s.app.getStrokes()[1]));
  s.clickId('btn-undo');
  const st = s.app.getStrokes();
  const ok = st.length === 1 && JSON.stringify(st[0].points) === JSON.stringify(first.points) && st[0].points.length === 2 &&
    second.points.length === 5;
  return [ok, `画 2 笔（点数 ${first.points.length}+${second.points.length}）；撤销 1 次后笔数=${st.length}、剩余笔点数=${st[0] && st[0].points.length}（若按"点"撤销会剩 7 点/或 2 笔共 7 点，这里整笔消失）`];
});

await r.run('A1-TC15', 'AC-A1-05', '蓝线 A 与绿线 B 相交；撤销 B 后 A 的所有采样点仍在（数据层 + 重绘路径层）', () => {
  const s = open(CORE);
  const A = [[100, 20], [100, 60], [100, 100], [100, 140], [100, 180]];   // 竖直蓝线
  const B = [[20, 100], [60, 100], [100, 100], [140, 100], [180, 100]];   // 水平绿线（相交于 100,100）
  s.selColor('blue'); s.drawStroke(A);
  s.selColor('green'); s.drawStroke(B);
  const aBefore = JSON.parse(JSON.stringify(s.app.getStrokes()[0].points));
  s.clickId('btn-undo');
  const st = s.app.getStrokes();
  const lastStroke = s.ctx._ops.filter(o => o.op === 'stroke').slice(-1)[0];
  const ok = st.length === 1 && st[0].color === 'blue' &&
    JSON.stringify(st[0].points) === JSON.stringify(aBefore) &&
    lastStroke && lastStroke.strokeStyle === '#3b82f6' &&
    lastStroke.path.length === 5 &&
    lastStroke.path.every(p => p.x === 100) &&
    lastStroke.path.map(p => p.y).join(',') === '20,60,100,140,180';
  return [ok, `撤销后笔数=${st.length} 颜色=${st[0] && st[0].color} 采样点=${JSON.stringify(st[0] && st[0].points)}；重绘最后一笔路径=${lastStroke ? JSON.stringify(lastStroke.path.map(p => [p.x, p.y])) : 'none'}`];
});

await r.run('A1-TC16', 'AC-A1-05', '绘制方式为整笔重绘：一次撤销触发全屏 clearRect + fillRect 后按 strokes 顺序重画全部笔；源码无 destination-out / 无局部 clearRect / 无局部擦除 API', () => {
  const s = open(CORE);
  s.selColor('blue'); s.drawStroke([[10, 10], [200, 10]]);
  s.selColor('green'); s.drawStroke([[10, 10], [10, 200]]);
  const opsBefore = s.ctx._ops.length;
  s.clickId('btn-undo');
  const ops = s.ctx._ops.slice(opsBefore);
  const clearIdx = ops.findIndex(o => o.op === 'clearRect');
  const fillIdx = ops.findIndex(o => o.op === 'fillRect');
  const strokesInOps = ops.filter(o => o.op === 'stroke');
  const clearRectFull = clearIdx >= 0 && ops[clearIdx].w === s.canvas.width && ops[clearIdx].h === s.canvas.height;
  const src = fs.readFileSync(CORE, 'utf8');
  const noErasure = !/destination-out|globalCompositeOperation\s*=\s*['"]destination/.test(src);
  const onlyOneClearCall = (src.match(/clearRect\s*\(/g) || []).length;
  const ok = clearRectFull && fillIdx > clearIdx && strokesInOps.length === 1 &&
    strokesInOps[0].path.length === 2 && strokesInOps[0].strokeStyle === '#3b82f6' && noErasure && onlyOneClearCall === 1;
  return [ok, `撤销后 ops: clearRect全屏=${clearRectFull} fillRect位置=${fillIdx} 重画笔数=${strokesInOps.length} 颜色=${strokesInOps[0] && strokesInOps[0].strokeStyle}; 源码 clearRect 调用次数=${onlyOneClearCall}; 无destination-out=${noErasure}`];
});

await r.run('A1-TC17', 'AC-A1-04', '撤销 3 次（全部）后：笔数 0、笔画数文本为 0、撤销按钮 disabled、画布被清屏重绘（无残留 stroke）', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20]]);
  s.drawStroke([[30, 30], [40, 40]]);
  s.drawStroke([[50, 50], [60, 60]]);
  const opsBefore = s.ctx._ops.length;
  s.clickId('btn-undo'); s.clickId('btn-undo'); s.clickId('btn-undo');
  const ops = s.ctx._ops.slice(opsBefore);
  // 全部撤销后"最后一次 redraw"的 ops（从最后一个 clearRect 起）不应再含任何 stroke 调用
  const lastClear = ops.map((o, i) => (o.op === 'clearRect' ? i : -1)).filter(i => i >= 0).pop();
  const lastRedraw = lastClear === undefined ? ops : ops.slice(lastClear);
  const ok = s.app.getStrokes().length === 0 &&
    s.page.doc.getElementById('stroke-count').textContent === '笔画数：0' &&
    s.page.doc.getElementById('btn-undo').disabled === true &&
    lastRedraw.filter(o => o.op === 'stroke').length === 0 &&
    lastClear !== undefined && s.page.errors.length === 0;
  return [ok, `笔数=${s.app.getStrokes().length} 文本="${s.page.doc.getElementById('stroke-count').textContent}" undo.disabled=${s.page.doc.getElementById('btn-undo').disabled} 最后一次重绘 stroke 数=${lastRedraw.filter(o => o.op === 'stroke').length} errors=${s.page.errors.length}`];
});

// =====================================================================
// L2：清空（AC-A1-06）、撤销到空（AC-A1-07）
// =====================================================================
await r.run('A1-TC18', 'AC-A1-06', '清空白板：画 2 笔后点清空 → 笔数 0、笔画数 0、画布整屏清屏填充白底；之后可继续画（笔数回到 1）', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20]]);
  s.drawStroke([[30, 30], [40, 40]]);
  const opsBefore = s.ctx._ops.length;
  s.clickId('btn-clear');
  const ops = s.ctx._ops.slice(opsBefore);
  const clearOk = ops.some(o => o.op === 'clearRect' && o.w === s.canvas.width && o.h === s.canvas.height);
  const whiteFill = ops.some(o => o.op === 'fillRect' && /#fff/i.test(String(o.fillStyle)));
  const n0 = s.app.getStrokes().length;
  const t0 = s.page.doc.getElementById('stroke-count').textContent;
  s.drawStroke([[100, 100], [120, 120]]);
  const n1 = s.app.getStrokes().length;
  const ok = n0 === 0 && t0 === '笔画数：0' && clearOk && whiteFill && n1 === 1 && s.page.doc.getElementById('stroke-count').textContent === '笔画数：1';
  return [ok, `清空后笔数=${n0} 文本="${t0}" 全屏clear=${clearOk} 白底fill=${whiteFill}; 再画一笔后笔数=${n1}`];
});

await r.run('A1-TC19', 'AC-A1-07', '空画布上连续点撤销 3 次：不抛异常、无控制台 error、笔数仍 0、按钮 disabled、不产生新笔画', () => {
  const s = open(CORE);
  const errCount = () => s.page.errors.length + s.page.consoleStub._errors.length;
  const e0 = errCount();
  s.clickId('btn-undo'); s.clickId('btn-undo'); s.clickId('btn-undo');
  s.app.undo(); s.app.undo();
  const ok = errCount() === e0 && s.app.getStrokes().length === 0 && s.page.doc.getElementById('btn-undo').disabled === true && s.canvas.width > 0;
  return [ok, `异常计数 ${e0}→${errCount()} 笔数=${s.app.getStrokes().length} disabled=${s.page.doc.getElementById('btn-undo').disabled}`];
});

await r.run('A1-TC20', 'AC-A1-06', '清空后立即画、画一半时清空：状态一致（isDrawing 复位，笔画列表为空）', () => {
  const s = open(CORE);
  s.drawStroke([[10, 10], [20, 20]]);
  // 画到一半时清空
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 300, clientY: 300, button: 0 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 320, clientY: 320 }));
  s.clickId('btn-clear');
  const n0 = s.app.getStrokes().length;
  const c0 = s.ctx._ops.filter(o => o.op === 'stroke').length;
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 340, clientY: 340 })); // 清空后移动不应再画
  const c1 = s.ctx._ops.filter(o => o.op === 'stroke').length;
  s.drawStroke([[400, 400], [420, 420]]);
  const ok = n0 === 0 && c0 === c1 && s.app.getStrokes().length === 1 && s.page.errors.length === 0;
  return [ok, `清空后笔数=${n0}；清空后游离 mousemove 不重绘（stroke ${c0}→${c1}）；再画一笔笔数=${s.app.getStrokes().length}`];
});

// =====================================================================
// L2：重做版（AC-A1-08 / AC-A1-09）
// =====================================================================
await r.run('A1-TC21', 'AC-A1-08', '重做版：画 3 笔 → 撤销 2 次（剩 1）→ 重做 1 次 → 笔数=2，还原的笔内容与原第 2 笔一致', () => {
  const s = open(REDO);
  s.drawStroke([[10, 10], [20, 20]]);
  s.drawStroke([[30, 30], [40, 40], [50, 50]]);
  s.drawStroke([[60, 60], [70, 70]]);
  const saved = JSON.parse(JSON.stringify(s.app.getStrokes()[1]));
  s.clickId('btn-undo'); s.clickId('btn-undo');
  const n1 = s.app.getStrokes().length;
  s.clickId('btn-redo');
  const st = s.app.getStrokes();
  const ok = n1 === 1 && st.length === 2 && JSON.stringify(st[1]) === JSON.stringify(saved) &&
    s.page.doc.getElementById('stroke-count').textContent === '笔画数：2';
  return [ok, `撤销 2 次后=${n1} 重做 1 次后=${st.length} 重做内容一致=${JSON.stringify(st[1]) === JSON.stringify(saved)}`];
});

await r.run('A1-TC22', 'AC-A1-08', '重做版：撤销后新画一笔 → 重做栈清空、重做按钮 disabled；重做无效不报错', () => {
  const s = open(REDO);
  s.drawStroke([[10, 10], [20, 20]]);
  s.drawStroke([[30, 30], [40, 40]]);
  s.clickId('btn-undo');
  const stackBefore = s.app.getRedoStack().length;
  s.drawStroke([[100, 100], [110, 110]]);
  const stackAfter = s.app.getRedoStack().length;
  const disabled = s.page.doc.getElementById('btn-redo').disabled;
  const nBefore = s.app.getStrokes().length;
  s.clickId('btn-redo');
  const nAfter = s.app.getStrokes().length;
  const ok = stackBefore === 1 && stackAfter === 0 && disabled === true && nBefore === 2 && nAfter === 2 && s.page.errors.length === 0;
  return [ok, `新画前重做栈=${stackBefore} 新画后=${stackAfter} redo.disabled=${disabled} 重做前后笔数 ${nBefore}→${nAfter}`];
});

await r.run('A1-TC23', 'AC-A1-01', '重做版不退化为回归项：3 笔撤销/清空/三色/相交重绘在重做版同样成立', () => {
  const s = open(REDO);
  s.selColor('blue'); s.drawStroke([[100, 20], [100, 100], [100, 180]]);
  s.selColor('green'); s.drawStroke([[20, 100], [100, 100], [180, 100]]);
  s.clickId('btn-undo');
  const afterUndo = s.app.getStrokes();
  const lastStroke = s.ctx._ops.filter(o => o.op === 'stroke').slice(-1)[0];
  const ok1 = afterUndo.length === 1 && afterUndo[0].color === 'blue' && afterUndo[0].points.length === 3 &&
    lastStroke.strokeStyle === '#3b82f6' && JSON.stringify(lastStroke.path.map(p => [p.x, p.y])) === JSON.stringify([[100, 20], [100, 100], [100, 180]]);
  s.selColor('orange'); s.drawStroke([[0, 0], [5, 5]]);
  const orangeOk = s.app.getStrokes()[1].color === 'orange';
  s.clickId('btn-clear');
  const clearOk = s.app.getStrokes().length === 0 && s.app.getRedoStack().length === 0;
  return [ok1 && orangeOk && clearOk && s.page.errors.length === 0, `撤销后蓝线完整=${ok1} 橙色笔=${orangeOk} 清空=${clearOk}`];
});

await r.run('A1-TC24', 'AC-A1-09', '重做版：点击"导出 PNG" → canvas.toDataURL("image/png") 被调用一次，创建 <a download="白板.png" href="data:image/png..."> 并触发 click 下载', () => {
  const s = open(REDO);
  s.drawStroke([[10, 10], [50, 50]]);
  const before = s.canvas._toDataURLCalls || 0;
  s.clickId('btn-export');
  const calls = (s.canvas._toDataURLCalls || 0) - before;
  const args = (s.canvas._toDataURLArgs || []).slice(-1)[0] || [];
  const aClick = s.page.doc._aClicks.filter(c => c.download === '白板.png').pop() || (s.page.doc._aClicks || []).pop();
  const ok = calls === 1 && args[0] === 'image/png' && !!aClick && /^data:image\/png/.test(aClick.href) && aClick.download === '白板.png';
  return [ok, `toDataURL 调用=${calls} 参数=${JSON.stringify(args)}；<a> 下载记录=${JSON.stringify(aClick || null)}`];
});

await r.run('A1-TC25', 'AC-A1-09', '边界：空画布导出 PNG 不报错（仍触发 toDataURL + 下载，无异常）', () => {
  const s = open(REDO);
  const errs = s.page.errors.length;
  s.clickId('btn-export');
  const ok = (s.canvas._toDataURLCalls || 0) === 1 && s.page.errors.length === errs && s.page.doc._aClicks.some(c => c.download === '白板.png');
  return [ok, `toDataURL 调用=${s.canvas._toDataURLCalls || 0} 异常增量=${s.page.errors.length - errs}`];
});

await r.run('A1-TC26', 'AC-A1-01', '核心版不含重做/导出按钮；重做版含 #btn-redo 与 #btn-export（PRD 第 2/6 节）', () => {
  const a = open(CORE), b = open(REDO);
  const core = !a.page.doc.getElementById('btn-redo') && !a.page.doc.getElementById('btn-export');
  const redo = !!b.page.doc.getElementById('btn-redo') && !!b.page.doc.getElementById('btn-export') &&
    /重做/.test(b.page.doc.getElementById('btn-redo').textContent) && /导出\s*PNG/.test(b.page.doc.getElementById('btn-export').textContent);
  return [core && redo && a.app.hasRedo === false && b.app.hasRedo === true, `核心版无 redo/export=${core}；重做版有=${redo}`];
});

// 落盘
const summary = r.finish();
process.exitCode = summary.failed > 0 ? 1 : 0;
