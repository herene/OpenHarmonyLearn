// B3 桌面手机支架 —— 页面部分独立测试（测试子 Agent 编写）
// 运行：在 05_测试/B3_手机支架/ 下执行  node run-tests.mjs（先跑本文件，再跑 run-tests.py；或直接调用 test_all.py 之类）
// 层级：L1 静态、L2 DOM 仿真（Node vm + 最小 DOM 桩；WebGL 上下文仿真为 null，验证"无 WebGL 降级"）、
//       L3 几何数据（buildStandGeometry 纯函数，与 WebGL 无关）。
// 注意：WebGL 真实渲染、拖拽视觉未在真实浏览器验证（环境限制）。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadPage, readStatic, makeEvent, createRunner, projectPath, approxEqual } from '../_tools/dom_sim.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEV = projectPath('04_开发交付', 'B3_手机支架');
const HTML = path.join(DEV, '手机支架.html');
const r = createRunner('B3', HERE);
r.log('B3 页面测试开始：DOM 仿真（Node vm + 最小 DOM 桩，WebGL 上下文为 null）；NOT a real browser test.');
r.log('交付物：' + HTML);

function open() {
  const page = loadPage(HTML);   // 不传 webglStub → canvas.getContext('webgl') 返回 null → 走降级分支
  const d = page.doc;
  const stand = page.win.__stand;
  const $ = (sel) => d.querySelector(sel);
  const canvas = d.getElementById('gl');
  const cam = () => stand.getCamera();
  const params = () => stand.getParams();
  const hudText = (id) => (d.getElementById(id) ? d.getElementById(id).textContent.replace(/\s+/g, '') : null);
  return { page, d, stand, $, canvas, cam, params, hudText };
}

// =====================================================================
// L1
// =====================================================================
let STATIC = null;
await r.run('B3-TC01', 'AC-B3-01', '手机支架.html 为单个 HTML 文件；源码无 http(s) 外链（XML/SVG 命名空间除外）、无外部 <script src>、无外部 <link href>、无 <img>、无 CDN/three.js', () => {
  const st = readStatic(HTML);
  STATIC = st;
  const problems = [];
  const htmlNoXmlns = st.html.replace(/xmlns(?::\w+)?\s*=\s*["'][^"']*["']/g, '');
  if (/https?:\/\//i.test(htmlNoXmlns)) problems.push('含 http(s)://');
  if (st.scripts.some(s => s.src)) problems.push('外部 script src');
  if (st.links.some(l => /href\s*=\s*["']?(https?:)?\/\//i.test(l))) problems.push('外部 link href');
  if (st.imgs.length) problems.push('<img>');
  if (/cdn\.|unpkg|jsdelivr|googleapis|three(\.min)?\.js/i.test(htmlNoXmlns)) problems.push('CDN/three.js 引用');
  if (/@import\s+url|url\(\s*["']?https?:/i.test(htmlNoXmlns)) problems.push('CSS 外链');
  return [problems.length === 0, problems.length ? problems.join('; ') : `大小 ${st.html.length} 字符；内联 script ${st.scripts.length} 个；0 外链/CDN/three.js`];
});

await r.run('B3-TC02', 'AC-B3-01', '手写 WebGL 存在（内联 GLSL 着色器源码、getContext("webgl") 调用），不依赖 three.js；初始化在 WebGL 不可用时降级不崩', () => {
  const s = open();
  const raw = STATIC ? STATIC.html : readStatic(HTML).html;
  const hasGL = /getContext\(\s*['"]webgl['"]/.test(raw);
  const hasShader = /attribute\s+vec3|gl_Position|gl_FragColor/.test(raw);
  const noThree = !/THREE\.|three\.min\.js/.test(raw);
  const tipShown = s.d.getElementById('webgl-tip').classList.contains('show');
  const noWebgl = s.stand.hasWebGL() === false;
  const ok = hasGL && hasShader && noThree && tipShown && noWebgl && s.page.errors.length === 0;
  return [ok, `getContext('webgl')=${hasGL} GLSL=${hasShader} 无 three.js=${noThree}；无 WebGL 时提示条 #webgl-tip.show=${tipShown}、hasWebGL()=${s.stand.hasWebGL()}、初始化异常=${s.page.errors.length}`];
});

await r.run('B3-TC03', 'AC-B3-02', '页面参数对象 PARAMS：W=82、D=96、TILT=17、FRONT_H=14、SLOT=20；__stand.PARAMS 与 __stand.getParams() 一致', () => {
  const s = open();
  const P = s.stand.PARAMS, cur = s.params();
  const ok = P.W === 82 && P.D === 96 && P.TILT === 17 && P.FRONT_H === 14 && P.SLOT === 20 &&
    cur.W === 82 && cur.D === 96 && cur.TILT === 17 && cur.FRONT_H === 14 && cur.SLOT === 20 &&
    P.BASE_T === 6 && P.FRONT_T === 8 && P.BACK_H === 100;
  return [ok, `PARAMS=${JSON.stringify({ W: P.W, D: P.D, TILT: P.TILT, FRONT_H: P.FRONT_H, SLOT: P.SLOT })}；getParams()=${JSON.stringify(cur)}；辅助参数 BASE_T=${P.BASE_T} FRONT_T=${P.FRONT_T} BACK_H=${P.BACK_H}`];
});

// =====================================================================
// AC-B3-03 线槽居中
// =====================================================================
await r.run('B3-TC04', 'AC-B3-03', '派生量：guard=(82−20)/2=31；槽中心 x=0、槽 x∈[−10,10]；左挡边 x∈[−41,−10]、右挡边 x∈[10,41]', () => {
  const s = open();
  const dv = s.stand.getDerived();
  const ok = Math.abs(dv.guard - 31) < 1e-9 && dv.slotCenter === 0 &&
    dv.slotX0 === -10 && dv.slotX1 === 10 &&
    JSON.stringify(dv.leftGuard) === '[-41,-10]' && JSON.stringify(dv.rightGuard) === '[10,41]';
  return [ok, `getDerived()=${JSON.stringify(dv)}`];
});

await r.run('B3-TC05', 'AC-B3-03', '几何分块：front_left x∈[−41,−10]、front_right x∈[10,41]（前挡边被居中槽分成左右两段、槽为开口），8 个角点首尾与 base 一致', () => {
  const s = open();
  const boxes = s.stand.buildStandBoxes();
  const fl = boxes.find(b => b.name === 'front_left');
  const fr = boxes.find(b => b.name === 'front_right');
  const base = boxes.find(b => b.name === 'base');
  const back = boxes.find(b => b.name === 'back');
  const ok = !!fl && !!fr && !!base && !!back &&
    Math.abs(fl.x0 - (-41)) < 1e-9 && Math.abs(fl.x1 - (-10)) < 1e-9 &&
    Math.abs(fr.x0 - 10) < 1e-9 && Math.abs(fr.x1 - 41) < 1e-9 &&
    Math.abs(fl.y1 - 14) < 1e-9 && Math.abs(fr.y1 - 14) < 1e-9 &&
    Math.abs(base.x0 + 41) < 1e-9 && Math.abs(base.x1 - 41) < 1e-9 &&
    Math.abs(base.z1 - 96) < 1e-9 && Math.abs(base.y1 - 6) < 1e-9;
  const sum = fl && fr ? (fl.x1 - fl.x0) + (fr.x1 - fr.x0) + 20 : 0;   // 左+右+槽宽 = W
  return [ok, `boxes=${JSON.stringify(boxes.map(b => ({ name: b.name, x: [b.x0, b.x1], y: [b.y0, b.y1], z: [b.z0, b.z1] })))}；左段宽 ${fl && (fl.x1 - fl.x0)} + 右段宽 ${fr && (fr.x1 - fr.x0)} + 槽 20 = ${sum}（应=82）`];
});

await r.run('B3-TC06', 'AC-B3-03', 'geometry 纯函数 buildStandGeometry()：三角形 48 个（4 块×12），groups 与 blocks 对应；x 范围 [−41,41]（居中对称）', () => {
  const s = open();
  const geo = s.stand.buildStandGeometry();
  const tris = geo.positions.length / 9;
  const xs = geo.positions.filter((_, i) => i % 3 === 0);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const gset = [...new Set(geo.triangleGroups)].sort();
  const ok = tris === 48 && Math.abs(minX + 41) < 1e-3 && Math.abs(maxX - 41) < 1e-3 && gset.length === 4 && geo.triangles.length === 48;
  return [ok, `positions 顶点=${geo.positions.length / 3}、三角形=${tris}、x∈[${minX.toFixed(3)}, ${maxX.toFixed(3)}]、groups=${JSON.stringify([...new Set(geo.triangleGroups)])}、boxes=${JSON.stringify(geo.boxes.map(b => b.name))}`];
});

// =====================================================================
// AC-B3-02 额外：靠背斜角 17° 必须在真实 3D 几何里体现（不是 AABB 拉直）
// =====================================================================
await r.run('B3-TC06b', 'AC-B3-02', '几何斜角：靠背为倾斜长方体，TILT=17° 时靠背顶端比底端更靠后（z 更小）；靠背 z 跨度 = BACK_H·sin17° + BACK_T·cos17° ≈ 36.888；yMax = BASE_T + BACK_H·cos17° + BACK_T·sin17° ≈ 103.969', () => {
  const s = open();
  const geo = s.stand.buildStandGeometry();
  const bp = geo.backPart;
  // 从三角形顶点里取靠背的 8 个角点（去重）
  const key = v => v.map(x => x.toFixed(6)).join(',');
  const probe = s.stand.buildStandGeometry({ W: 82, D: 96, TILT: 17, FRONT_H: 14, SLOT: 20 });
  const tris = probe.triangles;
  const backIdx = probe.triangleGroups.indexOf(3);   // 部件索引 3 = back（含 TILT 信息），12 个三角形
  const backTris = tris.slice(backIdx, backIdx + 12);
  const pts = new Map();
  backTris.forEach(t => t.forEach(v => pts.set(key(v), v)));
  const verts = [...pts.values()];
  const ys = verts.map(v => v[1]), zs = verts.map(v => v[2]);
  const yMax = Math.max(...ys), yMin = Math.min(...ys);
  const top = verts.filter(v => Math.abs(v[1] - yMax) < 1e-6), bot = verts.filter(v => Math.abs(v[1] - yMin) < 1e-6);
  const zTop = top[0][2], zBot = bot[0][2];
  const tilt = 17 * Math.PI / 180;
  const zSpan = Math.max(...zs) - Math.min(...zs);       // 靠背 z 跨度 = BACK_H·sinθ + BACK_T·cosθ
  const zSpanExpected = 100 * Math.sin(tilt) + 8 * Math.cos(tilt);
  const ok = !!bp && bp.tiltDeg === 17 && verts.length === 8 &&
    zBot > zTop &&                                            // 底端比顶端靠前 ⇒ 顶端更靠后（后倾）
    Math.abs(zSpan - zSpanExpected) < 1e-3 &&                 // z 跨度恒等式（h·sinθ + t·cosθ）
    Math.abs(yMax - (6 + 100 * Math.cos(tilt) + 8 * Math.sin(tilt))) < 1e-3;   // y 跨度恒等式
  return [ok, `back 顶点=${verts.length}；底端 z=${zBot.toFixed(3)}、顶端 z=${zTop.toFixed(3)}（顶端更靠后=${zBot > zTop}）；z 跨度=${zSpan.toFixed(3)}（应=${zSpanExpected.toFixed(3)}=100·sin17°+8·cos17°）；yMax=${yMax.toFixed(3)}（应=${(6 + 100 * Math.cos(tilt) + 8 * Math.sin(tilt)).toFixed(3)}）`];
});

await r.run('B3-TC06c', 'AC-B3-02', '几何斜角随参数变化：TILT=22° 时靠背 z 跨度 = 100·sin22°+8·cos22°（≈44.878）、yMax ≈ 101.715；TILT=0° 时 z 跨度 = 8（竖直）、yMax = 106', () => {
  const s = open();
  const spanOf = (tilt) => {
    const g = s.stand.buildStandGeometry({ W: 82, D: 96, TILT: tilt, FRONT_H: 14, SLOT: 20 });
    const bi = g.triangleGroups.indexOf(3);
    const backTris = g.triangles.slice(bi, bi + 12);
    const pts = new Map();
    backTris.forEach(t => t.forEach(v => pts.set(v.map(x => x.toFixed(6)).join(','), v)));
    const verts = [...pts.values()];
    const ys = verts.map(v => v[1]), zs = verts.map(v => v[2]);
    const yMax = Math.max(...ys), yMin = Math.min(...ys);
    const top = verts.filter(v => Math.abs(v[1] - yMax) < 1e-6), bot = verts.filter(v => Math.abs(v[1] - yMin) < 1e-6);
    const tr = tilt * Math.PI / 180;
    return { zSpan: Math.max(...zs) - Math.min(...zs), zSpanExpected: 100 * Math.sin(tr) + 8 * Math.cos(tr),
             yMax, yMaxExpected: 6 + 100 * Math.cos(tr) + 8 * Math.sin(tr),
             lean: bot[0][2] - top[0][2] };
  };
  const r22 = spanOf(22), r0 = spanOf(0);
  const ok = Math.abs(r22.zSpan - r22.zSpanExpected) < 1e-3 && r22.lean > 0 &&
    Math.abs(r22.yMax - r22.yMaxExpected) < 1e-3 &&
    Math.abs(r0.zSpan - 8) < 1e-9 && Math.abs(r0.yMax - 106) < 1e-9;   // 竖直时 z 跨度=厚度 8、y 顶=106
  return [ok, `TILT=22 → z 跨度=${r22.zSpan.toFixed(3)}（应=${r22.zSpanExpected.toFixed(3)}）、yMax=${r22.yMax.toFixed(3)}（应=${r22.yMaxExpected.toFixed(3)}）；TILT=0 → z 跨度=${r0.zSpan.toFixed(3)}（应=8）、yMax=${r0.yMax.toFixed(3)}（应=106）`];
});

// =====================================================================
// AC-B3-04 鼠标拖动旋转
// =====================================================================
await r.run('B3-TC07', 'AC-B3-04', 'canvas mousedown → 2×mousemove（每次 dx=−50,dy=+20）→ mouseup：yaw 每次 +0.4、pitch 每次 +0.12（0.008/px、0.006/px；实现 yaw -= dx*0.008）；mouseup 后 mousemove 不再改变相机', () => {
  const s = open();
  const c0 = s.cam();
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 300, clientY: 300, button: 0 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 250, clientY: 320 }));
  const c1 = s.cam();
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 200, clientY: 340 }));
  const c2 = s.cam();
  s.page.win.dispatchEvent(makeEvent('mouseup', { clientX: 200, clientY: 340 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 0, clientY: 0 }));
  const c3 = s.cam();
  // 实现：camera.yaw -= dx * 0.008 → dx=-50 时 yaw 增加 +0.4
  const ok = Math.abs((c1.yaw - c0.yaw) - (50 * 0.008)) < 1e-9 && Math.abs((c2.yaw - c0.yaw) - (100 * 0.008)) < 1e-9 &&
    Math.abs((c1.pitch - c0.pitch) - (20 * 0.006)) < 1e-9 && Math.abs((c2.pitch - c0.pitch) - (40 * 0.006)) < 1e-9 &&
    c3.yaw === c2.yaw && c3.pitch === c2.pitch &&
    s.canvas.classList.contains('dragging') === false;
  return [ok, `初始 yaw=${c0.yaw} pitch=${c0.pitch}；拖 50px 后 yaw=${c1.yaw.toFixed(4)} pitch=${c1.pitch.toFixed(4)}；再拖后 yaw=${c2.yaw.toFixed(4)} pitch=${c2.pitch.toFixed(4)}；mouseup 后 mousemove：yaw=${c3.yaw.toFixed(4)}（不变=${c3.yaw === c2.yaw}）；dragging 类已清除=${!s.canvas.classList.contains('dragging')}`];
});

await r.run('B3-TC08', 'AC-B3-04', '未按下时 mousemove 不改变相机；pitch clamp 在 [−0.15, 1.45]（大 dy 也不翻到地面下）；拖动中 canvas 有 .dragging 类', () => {
  const s = open();
  const c0 = s.cam();
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 100, clientY: 100 }));
  const c1 = s.cam();
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 100, clientY: 100, button: 0 }));
  const draggingCls = s.canvas.classList.contains('dragging');
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 100, clientY: 9000 }));   // 巨大 dy
  const cDown = s.cam();
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 100, clientY: -9000 }));  // 巨大负 dy
  const cUp = s.cam();
  s.page.win.dispatchEvent(makeEvent('mouseup', { clientX: 100, clientY: 0 }));
  const ok = c1.yaw === c0.yaw && c1.pitch === c0.pitch && draggingCls &&
    cDown.pitch <= 1.45 + 1e-9 && cUp.pitch >= -0.15 - 1e-9 && cDown.pitch > c0.pitch && cUp.pitch < c0.pitch;
  return [ok, `未按下 mousemove 后 yaw/pitch 不变=${c1.yaw === c0.yaw && c1.pitch === c0.pitch}；拖动中 dragging 类=${draggingCls}；大 dy 后 pitch=${cDown.pitch}（≤1.45）；大负 dy 后 pitch=${cUp.pitch}（≥−0.15）`];
});

// =====================================================================
// AC-B3-05 滚轮缩放
// =====================================================================
await r.run('B3-TC09', 'AC-B3-05', 'wheel 改变相机距离：deltaY=+100 → dist=300·e^0.12≈338.2；deltaY=−100 → 回到 300；方向正确（正值拉远、负值拉近）', () => {
  const s = open();
  const d0 = s.cam().dist;
  const ev1 = makeEvent('wheel', { deltaY: 100, clientX: 300, clientY: 300 });
  ev1.preventDefault = () => { ev1.defaultPrevented = true; };
  s.canvas.dispatchEvent(ev1);
  const d1 = s.cam().dist;
  s.canvas.dispatchEvent(makeEvent('wheel', { deltaY: -100 }));
  const d2 = s.cam().dist;
  const ok = Math.abs(d0 - 300) < 1e-9 && Math.abs(d1 - 300 * Math.exp(0.12)) < 1e-6 && Math.abs(d2 - 300) < 1e-6 && ev1.defaultPrevented === true;
  return [ok, `dist: ${d0} → wheel+100 → ${d1.toFixed(3)}（期望 ${(300 * Math.exp(0.12)).toFixed(3)}）→ wheel−100 → ${d2.toFixed(3)}；wheel 事件 preventDefault=${ev1.defaultPrevented}`];
});

await r.run('B3-TC10', 'AC-B3-05', '滚轮 clamp：连续 deltaY=−2000（拉近）→ dist 停在 110（DIST_MIN）；连续 deltaY=+5000（拉远）→ dist 停在 900（DIST_MAX），不穿透/不无限远', () => {
  const s = open();
  const min = s.stand.DIST_MIN, max = s.stand.DIST_MAX;
  for (let i = 0; i < 10; i++) s.canvas.dispatchEvent(makeEvent('wheel', { deltaY: -2000 }));
  const dMin = s.cam().dist;
  for (let i = 0; i < 20; i++) s.canvas.dispatchEvent(makeEvent('wheel', { deltaY: 5000 }));
  const dMax = s.cam().dist;
  const ok = min === 110 && max === 900 && dMin === min && dMax === max;
  return [ok, `DIST_MIN=${min} DIST_MAX=${max}；10×(−2000) 后 dist=${dMin}；20×(+5000) 后 dist=${dMax}`];
});

// =====================================================================
// AC-B3-06 HUD
// =====================================================================
await r.run('B3-TC11', 'AC-B3-06', 'HUD 初始显示 82 / 96 / 17 / 14 / 20（#hud-width/depth/tilt/front/slot），并显示单侧挡边 31.0、槽范围 x∈[−10,10]、汇总"(82 − 20) / 2 = 31 mm"', () => {
  const s = open();
  const v = { w: s.hudText('hud-width'), d: s.hudText('hud-depth'), t: s.hudText('hud-tilt'), f: s.hudText('hud-front'), sl: s.hudText('hud-slot'), g: s.hudText('hud-guard'), sr: s.hudText('hud-slot-range'), sum: s.hudText('hud-summary') };
  const ok = v.w === '82mm' && v.d === '96mm' && v.t === '17°' && v.f === '14mm' && v.sl === '20mm' && v.g === '31.0mm' &&
    v.sr === 'x∈[-10,10]' && /\(82−20\)\/2=31/.test(v.sum.replace(/\s+/g, '')) && /左挡边x∈\[-41,-10\]/.test(v.sum.replace(/\s+/g, ''));
  return [ok, `HUD=${JSON.stringify(v)}`];
});

await r.run('B3-TC12', 'AC-B3-06', '参数控件初值与参数一致：#param-width/depth/tilt/front/slot = 82/96/17/14/20，滑块 value 同步；PRD 建议 id 全部存在（#btn-preset-22、#btn-reset-view、#btn-export-stl）', () => {
  const s = open();
  const vals = {};
  let ok = true;
  for (const [id, want] of [['param-width', '82'], ['param-depth', '96'], ['param-tilt', '17'], ['param-front', '14'], ['param-slot', '20']]) {
    const el = s.d.getElementById(id); vals[id] = el ? el.value : null;
    if (!el || String(el.value) !== want) ok = false;
    const rng = s.d.getElementById(id + '-range'); vals[id + '-range'] = rng ? rng.value : null;
    if (!rng || String(rng.value) !== want) ok = false;
  }
  const btns = { reset: !!s.d.getElementById('btn-reset-view'), preset22: !!s.d.getElementById('btn-preset-22'), exportStl: !!s.d.getElementById('btn-export-stl'), presetDefault: !!s.d.getElementById('btn-preset-default') };
  ok = ok && Object.values(btns).every(Boolean) && s.page.errors.length === 0;
  return [ok, `控件值=${JSON.stringify(vals)}；按钮=${JSON.stringify(btns)}`];
});

// =====================================================================
// AC-B3-07 改参数重建
// =====================================================================
await r.run('B3-TC13', 'AC-B3-07', '改参数：对 #param-tilt 设 30 派发 input → 参数 TILT=30、HUD 显示 30°、几何重建（靠背 y 最大值随倾角变化）、控件同步', () => {
  const s = open();
  const geo0 = s.stand.buildStandGeometry();
  const yMax0 = Math.max(...geo0.positions.filter((_, i) => i % 3 === 1));
  const el = s.d.getElementById('param-tilt');
  el.value = '30';
  el.dispatchEvent(makeEvent('input', { target: el }));
  const p = s.params();
  const yMax1 = Math.max(...s.stand.buildStandGeometry().positions.filter((_, i) => i % 3 === 1));
  const rng = s.d.getElementById('param-tilt-range');
  const ok = p.TILT === 30 && s.hudText('hud-tilt') === '30°' && Math.abs(yMax1 - yMax0) > 1 && String(rng.value) === '30' && s.page.errors.length === 0;
  return [ok, `TILT=${p.TILT} HUD tilt="${s.hudText('hud-tilt')}"；几何 y 最大值 ${yMax0.toFixed(2)} → ${yMax1.toFixed(2)}（重建生效）；滑块 value=${rng.value}`];
});

await r.run('B3-TC14', 'AC-B3-07', '改 W 与 SLOT：W=100、SLOT=30 → 单侧挡边 (100−30)/2=35、槽 x∈[−15,15]、左右挡边 [−50,−15]/[15,50]，buildStandBoxes 同步、HUD 同步', () => {
  const s = open();
  for (const [id, v] of [['param-width', '100'], ['param-slot', '30']]) {
    const el = s.d.getElementById(id); el.value = v; el.dispatchEvent(makeEvent('input', { target: el }));
  }
  const dv = s.stand.getDerived();
  const boxes = s.stand.buildStandBoxes();
  const fl = boxes.find(b => b.name === 'front_left'), fr = boxes.find(b => b.name === 'front_right');
  const ok = Math.abs(dv.guard - 35) < 1e-9 && dv.slotX0 === -15 && dv.slotX1 === 15 &&
    JSON.stringify(dv.leftGuard) === '[-50,-15]' && JSON.stringify(dv.rightGuard) === '[15,50]' &&
    Math.abs(fl.x0 + 50) < 1e-9 && Math.abs(fl.x1 + 15) < 1e-9 && Math.abs(fr.x0 - 15) < 1e-9 && Math.abs(fr.x1 - 50) < 1e-9 &&
    s.hudText('hud-width') === '100mm' && s.hudText('hud-slot') === '30mm' && s.hudText('hud-guard') === '35.0mm' &&
    s.hudText('hud-slot-range') === 'x∈[-15,15]';
  return [ok, `derived=${JSON.stringify(dv)}；前挡边 x=[${fl.x0},${fl.x1}] / [${fr.x0},${fr.x1}]；HUD w=${s.hudText('hud-width')} slot=${s.hudText('hud-slot')} guard=${s.hudText('hud-guard')} 槽范围=${s.hudText('hud-slot-range')}`];
});

await r.run('B3-TC15', 'AC-B3-07', '参数 clamp：输入超限值（W=999 / TILT=99 / SLOT=−5）被夹到 LIMITS 范围（[50,120]/[0,45]/[0,60]），控件回写、几何仍可构建', () => {
  const s = open();
  for (const [id, v] of [['param-width', '999'], ['param-tilt', '99'], ['param-slot', '-5']]) {
    const el = s.d.getElementById(id); el.value = v; el.dispatchEvent(makeEvent('input', { target: el }));
  }
  const p = s.params();
  const lim = s.stand.LIMITS;
  const geo = s.stand.buildStandGeometry();
  const ok = p.W === lim.W[1] && p.TILT === lim.TILT[1] && p.SLOT === lim.SLOT[0] &&
    String(s.d.getElementById('param-width').value) === String(lim.W[1]) &&
    geo.positions.length > 0 && geo.triangles.length > 0 && s.page.errors.length === 0;
  return [ok, `输入 W=999/TILT=99/SLOT=−5 → 实际 W=${p.W} TILT=${p.TILT} SLOT=${p.SLOT}（LIMITS=${JSON.stringify(lim)}）；控件回写 W=${s.d.getElementById('param-width').value}；几何三角形=${geo.triangles.length}`];
});

// =====================================================================
// AC-B3-08 重置视角
// =====================================================================
await r.run('B3-TC16', 'AC-B3-08', '重置视角：先拖动 + 滚轮改变相机，再点 #btn-reset-view → yaw=0.65、pitch=0.42、dist=300、target=[0,38,46]（CAMERA_HOME）', () => {
  const s = open();
  const home = s.stand.CAMERA_HOME;
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 100, clientY: 100, button: 0 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 400, clientY: 250 }));
  s.page.win.dispatchEvent(makeEvent('mouseup', {}));
  s.canvas.dispatchEvent(makeEvent('wheel', { deltaY: 300 }));
  const changed = s.cam();
  s.d.getElementById('btn-reset-view').click();
  const c = s.cam();
  const ok = Math.abs(changed.yaw - home.yaw) > 0.5 && Math.abs(changed.dist - home.dist) > 1 &&
    c.yaw === home.yaw && c.pitch === home.pitch && c.dist === home.dist &&
    JSON.stringify(c.target) === JSON.stringify(home.target);
  return [ok, `改变后 yaw=${changed.yaw.toFixed(3)} pitch=${changed.pitch.toFixed(3)} dist=${changed.dist.toFixed(1)}；重置后=${JSON.stringify(c)}（CAMERA_HOME=${JSON.stringify(home)}）`];
});

// =====================================================================
// AC-B3-09 22°/24mm 预设
// =====================================================================
await r.run('B3-TC17', 'AC-B3-09', '点"22° / 24mm 版"预设：TILT=22、SLOT=24，HUD 同步（22° / 24mm），单侧挡边 (82−24)/2=29.0、槽 x∈[−12,12]、几何重建（靠背倾角同步到 22°）', () => {
  const s = open();
  s.d.getElementById('btn-preset-22').click();
  const p = s.params();
  const dv = s.stand.getDerived();
  const boxes = s.stand.buildStandBoxes();
  const fl = boxes.find(b => b.name === 'front_left'), fr = boxes.find(b => b.name === 'front_right');
  const backPart = s.stand.getBackPart();
  // 预设后靠背真实倾斜 22°：由顶点反算倾角
  const geo = s.stand.buildStandGeometry();
  const pts = new Map();
  const bi = geo.triangleGroups.indexOf(3);
  geo.triangles.slice(bi, bi + 12).forEach(t => t.forEach(v => pts.set(v.map(x => x.toFixed(6)).join(','), v)));
  const verts = [...pts.values()];
  const yMax = Math.max(...verts.map(v => v[1])), yMin = Math.min(...verts.map(v => v[1]));
  const top = verts.filter(v => Math.abs(v[1] - yMax) < 1e-6), bot = verts.filter(v => Math.abs(v[1] - yMin) < 1e-6);
  const tRad22 = 22 * Math.PI / 180;
  const zSpan = Math.max(...verts.map(v => v[2])) - Math.min(...verts.map(v => v[2]));
  const zSpanExpected = 100 * Math.sin(tRad22) + 8 * Math.cos(tRad22);
  const lean22 = bot[0][2] - top[0][2];   // 底端 z 大于顶端 z ⇒ 顶端更靠后
  const ok = p.TILT === 22 && p.SLOT === 24 && s.hudText('hud-tilt') === '22°' && s.hudText('hud-slot') === '24mm' &&
    Math.abs(dv.guard - 29) < 1e-9 && dv.slotX0 === -12 && dv.slotX1 === 12 &&
    Math.abs(fl.x1 + 12) < 1e-9 && Math.abs(fr.x0 - 12) < 1e-9 &&
    s.hudText('hud-guard') === '29.0mm' && s.hudText('hud-slot-range') === 'x∈[-12,12]' &&
    s.d.getElementById('param-tilt').value === '22' && s.d.getElementById('param-slot').value === '24' &&
    !!backPart && backPart.tiltDeg === 22 && Math.abs(zSpan - zSpanExpected) < 1e-3 && lean22 > 0;
  return [ok, `TILT=${p.TILT} SLOT=${p.SLOT}；HUD tilt=${s.hudText('hud-tilt')} slot=${s.hudText('hud-slot')} guard=${s.hudText('hud-guard')} 槽范围=${s.hudText('hud-slot-range')}；前挡边 x=[${fl.x0},${fl.x1}]/[${fr.x0},${fr.x1}]；控件值 tilt=${s.d.getElementById('param-tilt').value} slot=${s.d.getElementById('param-slot').value}；靠背 z 跨度=${zSpan.toFixed(3)}（应=${zSpanExpected.toFixed(3)}）、后倾=${lean22 > 0}`];
});

await r.run('B3-TC18', 'AC-B3-09', '预设可回退：点"默认 17° / 20mm"→ TILT=17、SLOT=20、HUD 与几何回到默认（guard=31.0）', () => {
  const s = open();
  s.d.getElementById('btn-preset-22').click();
  s.d.getElementById('btn-preset-default').click();
  const p = s.params();
  const dv = s.stand.getDerived();
  const ok = p.TILT === 17 && p.SLOT === 20 && Math.abs(dv.guard - 31) < 1e-9 &&
    s.hudText('hud-tilt') === '17°' && s.hudText('hud-slot') === '20mm' && s.hudText('hud-guard') === '31.0mm';
  return [ok, `回退后 TILT=${p.TILT} SLOT=${p.SLOT} guard=${dv.guard}；HUD tilt=${s.hudText('hud-tilt')} slot=${s.hudText('hud-slot')}`];
});

// =====================================================================
// AC-B3-10 STL 导出（页面）
// =====================================================================
await r.run('B3-TC19', 'AC-B3-10', '页面导出 STL：点 #btn-export-stl → 创建 <a download="手机支架.stl" href="blob:..."> 并触发 click；binarySTL 返回 84+50N 字节的二进制 STL（头+三角形数+50×N）', () => {
  const s = open();
  const buf = s.stand.binarySTL();
  const dv = new DataView(buf);
  const n = dv.getUint32(80, true);
  const sizeOk = buf.byteLength === 84 + n * 50 && n === 48;
  const header = String.fromCharCode(...new Uint8Array(buf, 0, 12));
  s.d.getElementById('btn-export-stl').click();
  const aClicks = s.d._aClicks.filter(c => c.download === '手机支架.stl');
  const ok = sizeOk && aClicks.length === 1 && /^blob:/.test(aClicks[0].href) && s.page.errors.length === 0;
  return [ok, `binarySTL: 三角形数=${n}、字节=${buf.byteLength}（期望 84+50×${n}=${84 + n * 50}）、文件头前 12 字节="${header}"；页面导出 <a download="手机支架.stl"> 点击记录=${JSON.stringify(aClicks)}`];
});

await r.run('B3-TC20', 'AC-B3-10', '页面 STL 按当前参数导出：切到 22°/24mm 预设后 binarySTL 的三角形数仍为 48、文件头含 tilt=22 slot=24', () => {
  const s = open();
  s.d.getElementById('btn-preset-22').click();
  const buf = s.stand.binarySTL();
  const dv = new DataView(buf);
  const n = dv.getUint32(80, true);
  const head = String.fromCharCode(...new Uint8Array(buf, 0, 80)).replace(/\0+$/, '');
  const ok = n === 48 && buf.byteLength === 84 + 48 * 50 && /tilt=22/.test(head) && /slot=24/.test(head);
  return [ok, `22°/24mm 下 STL 三角形=${n} 字节=${buf.byteLength}；文件头="${head}"`];
});

// =====================================================================
// 边界
// =====================================================================
await r.run('B3-TC21', 'AC-B3-01', '无 WebGL 降级：提示条显示、参数控件/HUD/几何/STL/旋转/滚轮/重置/预设全部仍可用，无异常（本仿真环境 getContext("webgl") 返回 null）', () => {
  const s = open();
  const tip = s.d.getElementById('webgl-tip').classList.contains('show');
  const before = s.cam();
  s.canvas.dispatchEvent(makeEvent('mousedown', { clientX: 200, clientY: 200, button: 0 }));
  s.page.win.dispatchEvent(makeEvent('mousemove', { clientX: 230, clientY: 200 }));
  s.page.win.dispatchEvent(makeEvent('mouseup', {}));
  const afterDrag = s.cam();
  s.canvas.dispatchEvent(makeEvent('wheel', { deltaY: 200 }));
  const afterWheel = s.cam();
  const el = s.d.getElementById('param-slot'); el.value = '30'; el.dispatchEvent(makeEvent('input', { target: el }));
  const custom = s.params().SLOT === 30;
  s.d.getElementById('btn-reset-view').click();
  const buf = s.stand.binarySTL();
  // 让 rAF 定时器都执行一遍
  s.page.flushTimers();
  const ok = tip && afterDrag.yaw !== before.yaw && afterWheel.dist !== afterDrag.dist && custom &&
    s.stand.getParams().SLOT === 30 && buf.byteLength > 84 && s.page.errors.length === 0 &&
    s.page.consoleStub._errors.length === 0;
  return [ok, `提示条=${tip}；拖动 yaw ${before.yaw}→${afterDrag.yaw.toFixed(3)}；滚轮 dist ${afterDrag.dist.toFixed(1)}→${afterWheel.dist.toFixed(1)}；改 SLOT=30=${custom}；STL=${buf.byteLength} 字节；异常=${s.page.errors.length}（rAF 定时器已 flush）`];
});

await r.run('B3-TC22', 'AC-B3-07', '边界：SLOT ≥ W（如 W=60, SLOT=60）→ 无挡边（front_left/right 退化/缺失，只剩 base+back），不崩；再恢复默认正常', () => {
  const s = open();
  const setP = (id, v) => { const el = s.d.getElementById(id); el.value = v; el.dispatchEvent(makeEvent('input', { target: el })); };
  setP('param-width', '60'); setP('param-slot', '60');
  const boxes = s.stand.buildStandBoxes();
  const names = boxes.map(b => b.name);
  const guard = s.stand.getDerived().guard;
  const noCrash = s.page.errors.length === 0 && boxes.length >= 2;
  s.d.getElementById('btn-preset-default').click();
  const after = s.stand.buildStandBoxes().map(b => b.name);
  const ok = noCrash && Math.abs(guard) < 1e-9 && !names.includes('front_left') && !names.includes('front_right') &&
    after.includes('front_left') && after.includes('front_right');
  return [ok, `W=60,SLOT=60：guard=${guard}、boxes=${JSON.stringify(names)}；恢复默认后 boxes=${JSON.stringify(after)}；异常=${s.page.errors.length}`];
});

await r.run('B3-TC23', 'AC-B3-02', '几何自洽：靠背顶面 y 最大值 ≈ 6 + 100·cos17° + 8·sin17° ≈ 103.97；z 范围 ≈ [0, 96−4+8·cos17°≈99.65]；与 README 一致', () => {
  const s = open();
  const geo = s.stand.buildStandGeometry();
  const P = geo.positions;
  const ys = P.filter((_, i) => i % 3 === 1); const zs = P.filter((_, i) => i % 3 === 2);
  const yMax = Math.max(...ys), yMin = Math.min(...ys), zMax = Math.max(...zs), zMin = Math.min(...zs);
  const expY = 6 + 100 * Math.cos(17 * Math.PI / 180) + 8 * Math.sin(17 * Math.PI / 180);
  const expZ = 96 - 4 + 8 * Math.cos(17 * Math.PI / 180);
  const ok = Math.abs(yMax - expY) < 0.01 && Math.abs(zMax - expZ) < 0.01 && Math.abs(yMin) < 1e-6 && Math.abs(zMin) < 1e-6;
  return [ok, `顶点范围 y∈[${yMin.toFixed(2)}, ${yMax.toFixed(2)}]（期望最大 ${expY.toFixed(2)}）、z∈[${zMin.toFixed(2)}, ${zMax.toFixed(2)}]（期望最大 ${expZ.toFixed(2)}）`];
});

const summary = r.finish();
process.exitCode = summary.failed > 0 ? 1 : 0;
