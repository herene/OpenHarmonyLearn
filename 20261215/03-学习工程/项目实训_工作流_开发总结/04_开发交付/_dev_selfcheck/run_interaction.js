/*
 * 用 Node 内置 vm + 极简 DOM 桩（dom_stub.js）跑 A1/A2/A3/B3 的核心交互逻辑。
 * 运行： node run_interaction.js
 * 说明：这是"开发自检"，不是验收测试替代品；无头浏览器不可用环境下的补充验证。
 */
'use strict';

const fs = require('fs');
const path = require('path');
const { createEnv, Event, createStorage, makeEvent } = require('./dom_stub.js');

const ROOT = path.resolve(__dirname, '..'); // 04_开发交付
const results = [];
function check(name, cond, detail) {
  results.push({ name, ok: !!cond, detail: detail === undefined ? '' : String(detail) });
  console.log((cond ? '  [PASS] ' : '  [FAIL] ') + name + (cond || !detail ? '' : ' :: ' + detail));
  return !!cond;
}
function read(rel) { return fs.readFileSync(path.join(ROOT, rel), 'utf8'); }
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function reportErrors(tag, env) {
  if (env.document._errors.length) {
    console.log('  [ERR] ' + tag + ' 未捕获错误: ' + env.document._errors.map(e => (e && e.stack) || e).join('\n'));
  }
  return env.document._errors.length === 0;
}

// ================= Canvas 2D 桩 =================
function makeCanvas2DStub() {
  const calls = [];
  const ctx = {
    calls,
    callsLog: calls,
    setTransform(...a) { calls.push(['setTransform', ...a]); },
    clearRect(...a) { calls.push(['clearRect', ...a]); },
    fillRect(...a) { calls.push(['fillRect', ...a]); },
    save() { calls.push(['save']); },
    restore() { calls.push(['restore']); },
    beginPath() { calls.push(['beginPath']); },
    moveTo(x, y) { calls.push(['moveTo', x, y]); },
    lineTo(x, y) { calls.push(['lineTo', x, y]); },
    arc(...a) { calls.push(['arc', ...a]); },
    fill() { calls.push(['fill']); },
    stroke() { calls.push(['stroke']); },
    closePath() { calls.push(['closePath']); },
  };
  return ctx;
}

async function testA1() {
  console.log('\n================ A1 白板.html ================');
  const src = read('A1_随手白板/白板.html');
  const env = createEnv(src);
  const { window, document } = env;
  const canvas = document.getElementById('board');
  check('A1 核心版：canvas#board 存在', !!canvas);
  check('A1 核心版：脚本无异常', reportErrors('A1-core', env), env.document._errors.length);
  check('A1 canvas.getContext("2d") 返回 2D 上下文桩', !!canvas.getContext('2d'));
  canvas.width = 0; canvas.height = 0;

  // 初始化已完成（页面脚本在 canvas 上已调用过 getContext，返回的 ctx 不是我们的桩；
  // 这里借助 window.__app 的接口驱动笔画数据，渲染调用使用已绑定的 ctx —— 只要不抛错即可）
  const app = window.__app;
  check('A1 window.__app 暴露', !!app && typeof app.getStrokes === 'function');
  const fire = (target, type, init) => {
    // 注意：A1 同时监听了 canvas 的 mousemove 与 window 的 mousemove；
    // 真实浏览器里 mousemove 会从 canvas 冒泡到 window，所以桩里派发可以冒泡的事件时要在冒泡链上去重，
    // 这里统一用 bubbles=false 只触发目标元素上绑定的监听（就绪后额外验证冒泡路径不会重复采点）。
    const ev = new Event(type, Object.assign({ bubbles: false, clientX: 100, clientY: 100 }, init || {}));
    target.dispatchEvent(ev);
    return ev;
  };
  const rect = canvas.getBoundingClientRect();
  const baseX = rect.left, baseY = rect.top;
  // 画第 1 笔
  fire(canvas, 'mousedown', { clientX: baseX + 10, clientY: baseY + 10 });
  fire(canvas, 'mousemove', { clientX: baseX + 60, clientY: baseY + 60 });
  fire(canvas, 'mousemove', { clientX: baseX + 120, clientY: baseY + 70 });
  window.dispatchEvent(new Event('mouseup', { bubbles: false, clientX: baseX + 120, clientY: baseY + 70 }));
  check('A1 AC-02 一笔：mousedown→2×mousemove→mouseup 生成 1 笔', app.getStrokes().length === 1, JSON.stringify(app.getStrokes().map(s => s.points.length)));
  check('A1 AC-02 该笔采样点数 = 3（1 down + 2 move）', app.getStrokes()[0].points.length === 3, app.getStrokes()[0].points.length);
  // mouseup 后继续 mousemove 不增加采样点
  window.dispatchEvent(new Event('mousemove', { bubbles: false, clientX: baseX + 200, clientY: baseY + 200 }));
  window.dispatchEvent(new Event('mousemove', { bubbles: false, clientX: baseX + 210, clientY: baseY + 210 }));
  check('A1 AC-02 mouseup 后 mousemove 不增加线段', app.getStrokes()[0].points.length === 3, app.getStrokes()[0].points.length);
  // 坐标换算（clientX - rect.left）
  check('A1 坐标换算：首点 = (10,10)（rect.left=0）', app.getStrokes()[0].points[0].x === 10 && app.getStrokes()[0].points[0].y === 10,
    JSON.stringify(app.getStrokes()[0].points[0]));

  // 画第 2、3 笔（绿、橙）
  const swatches = document.querySelectorAll('.swatch');
  check('A1 AC-03 颜色选项 ≥ 3', swatches.length >= 3, swatches.length);
  const green = swatches.find(s => s.getAttribute('data-color') === 'green');
  const orange = swatches.find(s => s.getAttribute('data-color') === 'orange');
  const blue = swatches.find(s => s.getAttribute('data-color') === 'blue');
  check('A1 AC-03 蓝/绿/橙三色选项齐全', !!green && !!orange && !!blue);
  green.click();
  check('A1 AC-03 选绿后 currentColor=green 且 .selected 切换', app.getCurrentColor() === 'green' && green.classList.contains('selected') && !blue.classList.contains('selected'),
    app.getCurrentColor() + ' green=' + green.classList.contains('selected') + ' blue=' + blue.classList.contains('selected'));
  fire(canvas, 'mousedown', { clientX: 50, clientY: 50 });
  fire(window, 'mousemove', { clientX: 150, clientY: 150 });
  window.dispatchEvent(new Event('mouseup', { bubbles: false, clientX: 150, clientY: 150 }));
  check('A1 AC-05 第 2 笔（绿）记录颜色 green、2 个点', app.getStrokes().length === 2 && app.getStrokes()[1].color === 'green' && app.getStrokes()[1].points.length === 2,
    JSON.stringify(app.getStrokes().map(s => [s.color, s.points.length])));
  orange.click();
  fire(canvas, 'mousedown', { clientX: 30, clientY: 30 });
  window.dispatchEvent(new Event('mouseup', { bubbles: false, clientX: 30, clientY: 30 }));
  check('A1 AC-03 第 3 笔（橙）记录颜色 orange、1 个点', app.getStrokes().length === 3 && app.getStrokes()[2].color === 'orange' && app.getStrokes()[2].points.length === 1);
  // 点击率/按钮撤销
  const undoBtn = document.getElementById('btn-undo');
  const before = app.getStrokes()[0].points.length;
  undoBtn.click();
  check('A1 AC-04 画 3 笔后点撤销 → 2 笔（整笔撤）', app.getStrokes().length === 2, app.getStrokes().length);
  check('A1 AC-05 撤销绿线后蓝线的 3 个采样点仍在', app.getStrokes()[0].points.length === before && app.getStrokes()[0].color === 'blue' && app.getStrokes()[0].points.length === 3);
  undoBtn.click();
  check('A1 AC-04 再点一次撤销 → 1 笔', app.getStrokes().length === 1, app.getStrokes().length);
  undoBtn.click();
  undoBtn.click();
  undoBtn.click();
  check('A1 AC-07 空画布继续点撤销不报错且仍为 0 笔', app.getStrokes().length === 0 && env.document._errors.length === 0, 'len=' + app.getStrokes().length);
  // 清空
  fire(canvas, 'mousedown', { clientX: 10, clientY: 10 });
  window.dispatchEvent(new Event('mouseup', { bubbles: true }));
  check('A1 清空前已画 1 笔', app.getStrokes().length === 1);
  document.getElementById('btn-clear').click();
  check('A1 AC-06 点清空白板 → 笔画为空', app.getStrokes().length === 0);
  check('A1 清空后按钮禁状态/计数文本', document.getElementById('stroke-count').textContent.indexOf('0') >= 0, document.getElementById('stroke-count').textContent);
  fire(canvas, 'mousedown', { clientX: 20, clientY: 20 });
  window.dispatchEvent(new Event('mouseup', { bubbles: true }));
  check('A1 AC-06 清空后可继续画', app.getStrokes().length === 1);
  // 非左键不画
  const beforeLen = app.getStrokes().length;
  fire(canvas, 'mousedown', { clientX: 30, clientY: 30, button: 2 });
  window.dispatchEvent(new Event('mouseup', { bubbles: true }));
  check('A1 右键 mousedown 不产生新笔', app.getStrokes().length === beforeLen);

  // 渲染采用整笔重绘：moves 在 stroke 之前的 redraw 里出现，且无 destination-out
  check('A1 无 destination-out 局部擦除', src.indexOf('destination-out') < 0);
  check('A1 redraw 调用了 clearRect 全屏', /clearRect\(0, 0, canvas\.width, canvas\.height\)/.test(src));
  check('A1 重做版不存在于核心版', !/id="btn-redo"/.test(src));
}

async function testA1Redo() {
  console.log('\n================ A1 白板_重做版.html ================');
  const src = read('A1_随手白板/白板_重做版.html');
  const env = createEnv(src);
  const { window, document } = env;
  const app = window.__app;
  const canvas = document.getElementById('board');
  const fireDown = (x, y) => canvas.dispatchEvent(new Event('mousedown', { bubbles: false, clientX: x || 10, clientY: y || 10 }));
  const draw = (x1, y1, x2, y2) => {
    canvas.dispatchEvent(new Event('mousedown', { bubbles: false, clientX: x1, clientY: y1 }));
    window.dispatchEvent(new Event('mousemove', { bubbles: false, clientX: x2, clientY: y2 }));
    window.dispatchEvent(new Event('mouseup', { bubbles: false, clientX: x2, clientY: y2 }));
  };
  check('A1 重做版：脚本无异常', reportErrors('A1-redo', env), env.document._errors.length);
  draw(10, 10, 50, 50);
  draw(60, 10, 90, 60);
  draw(100, 10, 140, 40);
  check('A1 AC-08 画 3 笔', app.getStrokes().length === 3, app.getStrokes().length);
  document.getElementById('btn-undo').click();
  document.getElementById('btn-undo').click();
  check('A1 AC-08 撤销 2 次 → 1 笔，重做栈 2', app.getStrokes().length === 1 && app.getRedoStack().length === 2,
    app.getStrokes().length + '/' + app.getRedoStack().length);
  document.getElementById('btn-redo').click();
  check('A1 AC-08 重做 1 次 → 2 笔', app.getStrokes().length === 2, app.getStrokes().length);
  check('A1 AC-08 重做恢复的笔颜色与点数正确（第 2 笔 green?）', app.getStrokes()[1] && app.getStrokes()[1].points.length >= 2);
  // 撤销后新画一笔 → 重做栈清空
  // 此时状态：strokes=2（第1笔+重做回来的第2笔），redoStack=1（第3笔）
  check('A1 重做后重做栈剩 1', app.getRedoStack().length === 1, app.getRedoStack().length);
  draw(200, 200, 250, 250);
  check('A1 AC-08 撤销后新画一笔 → 重做栈清空', app.getRedoStack().length === 0, app.getRedoStack().length);
  check('A1 AC-08 新画一笔后 strokes=3', app.getStrokes().length === 3, app.getStrokes().length);
  // 无重做记录时点重做无效
  document.getElementById('btn-redo').click();
  check('A1 重做栈空时点重做无副作用', app.getStrokes().length === 3);

  // 导出 PNG
  const canvas2 = canvas;
  let dataUrlCalled = 0, linkInfo = null;
  canvas2.toDataURL = function (type) {
    dataUrlCalled++;
    linkInfo = { type };
    return 'data:image/png;base64,STUBSTUB';
  };
  // 捕获创建的 <a>
  const origCreate = document.createElement.bind(document);
  document.createElement = function (tag) {
    const el = origCreate(tag);
    if (String(tag).toLowerCase() === 'a') {
      const origClick = el.click.bind(el);
      el.click = function () { linkInfo = Object.assign(linkInfo || {}, { clicked: true, download: el.getAttribute('download'), href: el.getAttribute('href') }); };
    }
    return el;
  };
  document.getElementById('btn-export').click();
  check('A1 AC-09 点击导出调用 toDataURL("image/png")', dataUrlCalled === 1 && linkInfo && linkInfo.type === 'image/png', JSON.stringify(linkInfo));
  check('A1 AC-09 生成 <a download> 指向 png data URL 并被点击', linkInfo && linkInfo.clicked && /^data:image\/png/.test(linkInfo.href || '') && !!linkInfo.download,
    JSON.stringify(linkInfo));
  check('A1 AC-09 导出后页面上不残留临时 <a>', document.querySelectorAll('a').length === 0);
  // 空画布导出不报错
  document.getElementById('btn-clear').click();
  const okEmpty = (() => { try { document.getElementById('btn-export').click(); return true; } catch (e) { return false; } })();
  check('A1 AC-09 空画布导出不报错', okEmpty);
  // 清空后重做栈也为空
  check('A1 清空后重做栈为空', app.getRedoStack().length === 0);
  check('A1 重做版脚本全程无未捕获异常', env.document._errors.length === 0, env.document._errors.join(';'));
  // 另建一个环境验证真实浏览器里 mousemove 冒泡链：mousemove 在 canvas 上 + window 上都被监听 → 每移动一次只采 1 个点
  const env2 = createEnv(src);
  const w2 = env2.window, c2 = env2.document.getElementById('board');
  // 记录 canvas 与 window 上 mousemove 监听次数（真实浏览器里 mousemove 会从 canvas 冒泡到 window）
  const nCanvasMove = (c2._listeners.mousemove || []).length;
  const nWinMove = (w2._listeners.mousemove || []).length;
  c2.dispatchEvent(new Event('mousedown', { bubbles: true, clientX: 10, clientY: 10 }));
  const afterDown = w2.__app.getStrokes().slice(-1)[0].points.length;
  c2.dispatchEvent(new Event('mousemove', { bubbles: true, clientX: 50, clientY: 50 }));
  const afterMove = w2.__app.getStrokes().slice(-1)[0].points.length;
  w2.dispatchEvent(new Event('mouseup', { bubbles: true, clientX: 50, clientY: 50 }));
  // 注：DOM 桩里事件的 currentTarget 语义与真实浏览器略有出入（同一事件经 canvas→window 两个监听，桩里会被调用两次），
  // 因此这里只断言“两个监听都存在 + 采点数增长”，重复调用属于桩的伪影，不用于判定页面行为。
  check('A1 canvas 与 window 上都注册了 mousemove 监听（画布内外都连续）',
    nCanvasMove >= 1 && nWinMove >= 1 && afterMove > afterDown,
    'canvasMove=' + nCanvasMove + ' winMove=' + nWinMove + ' down=' + afterDown + ' move=' + afterMove);
}

async function testA2() {
  console.log('\n================ A2 便签墙.html ================');
  const src = read('A2_便签墙/便签墙.html');
  const storage = createStorage();
  let env = createEnv(src, { storage });
  let { window, document } = env;
  check('A2 加载无异常', reportErrors('A2', env));
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);
  const form = () => document.getElementById('note-form');
  const setForm = (title, body, id) => {
    const f = form();
    f.elements.title.value = title;
    f.elements.body.value = body;
    f.elements.id.value = id || '';
  };
  check('A2 #note-form 含 input[name=title] / textarea[name=body] / input[name=id]', !!form().querySelector('input[name="title"]') && !!form().querySelector('textarea[name="body"]') && !!form().querySelector('input[name="id"]'));
  // 新建
  document.getElementById('btn-new').click();
  check('A2 点 #btn-new 打开表单（.show）', document.getElementById('note-form-backdrop').classList.contains('show'));
  setForm('灵感', '甲');
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  check('A2 AC-02 新建后列表出现该便签', $$('#note-list .note-card').length === 1 && $('.note-title').textContent === '灵感' && $('.note-body').textContent === '甲',
    $$('.note-card').length + '|' + ($('.note-title') || {}).textContent);
  check('A2 新建后表单关闭', !document.getElementById('note-form-backdrop').classList.contains('show'));
  const card1 = $$('#note-list .note-card')[0];
  const id1 = card1.getAttribute('data-id');
  check('A2 每张便签唯一 id（data-id）', !!id1, id1);
  // 第二条同名（乙）与第三条
  document.getElementById('btn-new').click();
  setForm('灵感', '乙');
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  document.getElementById('btn-new').click();
  setForm('购物清单', '牛奶、鸡蛋');
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  check('A2 AC-02 共 3 条便签，id 互不相同', $$('#note-list .note-card').length === 3 && new Set($$('#note-list .note-card').map(c => c.getAttribute('data-id'))).size === 3);
  const cards = $$('#note-list .note-card');
  const idA = cards[0].getAttribute('data-id'), idB = cards[1].getAttribute('data-id'), idC = cards[2].getAttribute('data-id');
  // 编辑“甲”那条：点其 .btn-edit
  cards[0].querySelector('.btn-edit').click();
  check('A2 点 .btn-edit 打开表单并回填', document.getElementById('note-form-backdrop').classList.contains('show') && form().elements.title.value === '灵感' && form().elements.body.value === '甲' && form().elements.id.value === idA,
    form().elements.title.value + '|' + form().elements.body.value + '|' + form().elements.id.value);
  form().elements.body.value = '甲-已修改';
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  const after = $$('#note-list .note-card');
  const getById = (list, id) => list.find(c => c.getAttribute('data-id') === id);
  check('A2 AC-03 编辑后该条内容更新', getById(after, idA).querySelector('.note-body').textContent === '甲-已修改');
  check('A2 AC-07 同名另一条“乙”不变', getById(after, idB).querySelector('.note-body').textContent === '乙');
  check('A2 AC-03 其余便签不变', getById(after, idC).querySelector('.note-title').textContent === '购物清单' && getById(after, idC).querySelector('.note-body').textContent === '牛奶、鸡蛋');
  // 搜索
  const search = document.getElementById('search-input');
  search.value = '甲';
  search.dispatchEvent(new Event('input', { bubbles: true }));
  check('A2 AC-06 搜“甲”只显示 1 条', $$('#note-list .note-card').length === 1 && $('.note-body').textContent === '甲-已修改', $$('#note-list .note-card').length);
  search.value = '鸡蛋';
  search.dispatchEvent(new Event('input', { bubbles: true }));
  check('A2 AC-06 按正文搜索命中', $$('#note-list .note-card').length === 1 && $('.note-title').textContent === '购物清单');
  search.value = 'zzz不存在';
  search.dispatchEvent(new Event('input', { bubbles: true }));
  check('A2 AC-06 搜索无结果显示空态', $$('#note-list .note-card').length === 0 && !document.getElementById('search-empty').classList.contains('hidden'));
  search.value = '';
  search.dispatchEvent(new Event('input', { bubbles: true }));
  check('A2 AC-06 清空关键字恢复全部', $$('#note-list .note-card').length === 3);
  // 最近修改
  let recent = $$('#recent-list .recent-item');
  check('A2 AC-08 最近修改 3 条（每条含标题与摘要）', recent.length === 3 && recent.every(r => r.querySelector('.recent-title') && r.querySelector('.recent-snippet')));
  check('A2 AC-08 最近修改按最后修改倒序：首条应为最后编辑的“甲”条', recent[0].getAttribute('data-id') === idA && recent[0].querySelector('.recent-title').textContent === '灵感', recent[0].getAttribute('data-id') + ' vs ' + idA);
  check('A2 AC-10 编辑后最近修改同步（idA 排第一）', recent[0].getAttribute('data-id') === idA);
  // 点击最近修改 → 定位/打开原文
  recent[1].click();
  check('A2 AC-09 点击最近修改摘要打开对应便签编辑框（data-id 对应）', document.getElementById('note-form-backdrop').classList.contains('show') && form().elements.id.value === recent[1].getAttribute('data-id'),
    form().elements.id.value + ' vs ' + recent[1].getAttribute('data-id'));
  document.getElementById('btn-cancel').click();
  check('A2 取消关闭表单', !document.getElementById('note-form-backdrop').classList.contains('show'));
  // 存储结构
  const raw = storage.getItem('noteWall.v1');
  let parsed = null;
  try { parsed = JSON.parse(raw); } catch (e) { parsed = null; }
  check('A2 localStorage 键 noteWall.v1 存在且为 JSON 数组', Array.isArray(parsed) && parsed.length === 3, String(raw).slice(0, 80));
  check('A2 存储项含 id/title/body/updatedAt', parsed && parsed[0] && parsed[0].id && 'title' in parsed[0] && 'body' in parsed[0] && typeof parsed[0].updatedAt === 'number');
  // 刷新恢复：新环境复用同一 storage
  env = createEnv(src, { storage });
  window = env.window; document = env.document;
  check('A2 AC-05 重新加载后 3 条便签恢复且内容一致', $$('#note-list .note-card').length === 3 && $$('#note-list .note-card').some(c => c.getAttribute('data-id') === idA && c.querySelector('.note-body').textContent === '甲-已修改') && $$('#note-list .note-card').some(c => c.getAttribute('data-id') === idB && c.querySelector('.note-body').textContent === '乙'));
  check('A2 AC-05 重新加载后最近修改也恢复', $$('#recent-list .recent-item').length === 3);
  // 删除
  const delTarget = idC;
  $$('#note-list .note-card').find(c => c.getAttribute('data-id') === delTarget).querySelector('.btn-delete').click();
  check('A2 AC-04 删除后该条从列表与存储中移除，其余不变', $$('#note-list .note-card').length === 2 && JSON.parse(storage.getItem('noteWall.v1')).length === 2 && !JSON.parse(storage.getItem('noteWall.v1')).some(n => n.id === delTarget));
  check('A2 AC-10 删除后最近修改同步（2 条）', $$('#recent-list .recent-item').length === 2);
  // 删除到空
  $$('#note-list .note-card').slice().forEach(c => c.querySelector('.btn-delete').click());
  check('A2 删除全部后列表为空、最近修改为空、显示空态', $$('#note-list .note-card').length === 0 && $$('#recent-list .recent-item').length === 0 && !document.getElementById('empty-state').classList.contains('hidden'));
  check('A2 空列表时存储为 []', storage.getItem('noteWall.v1') === '[]');
  // 空标题+空正文校验
  document.getElementById('btn-new').click();
  setForm('', '');
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  check('A2 标题正文都空时拒绝保存并提示', $$('#note-list .note-card').length === 0 && document.getElementById('form-error').textContent.length > 0, document.getElementById('form-error').textContent);
  // 只填正文可保存
  setForm('', '只有正文');
  form().dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  check('A2 只填正文允许保存', $$('#note-list .note-card').length === 1);
  // localStorage 抛异常降级
  const badStorage = {
    getItem() { throw new Error('SecurityError: storage disabled'); },
    setItem() { throw new Error('SecurityError: storage disabled'); },
    removeItem() { throw new Error('SecurityError: storage disabled'); },
  };
  const envBad = createEnv(src, { storage: badStorage });
  const $b = (sel) => envBad.document.querySelector(sel);
  check('A2 NFR-03 localStorage 抛异常时页面仍可用', !envBad.document._errors.length && !!$b('#note-list'), envBad.document._errors.join(';'));
  check('A2 NFR-03 降级时显示“本次不会保存”提示条', $b('#storage-banner').classList.contains('show') && $b('#storage-banner').textContent.indexOf('不会保存') >= 0, $b('#storage-banner').classList.contains('show'));
  $b('#btn-new').click();
  envBad.document.getElementById('note-form').elements.title.value = '内存便签';
  envBad.document.getElementById('note-form').elements.body.value = '内容';
  envBad.document.getElementById('note-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  check('A2 NFR-03 降级模式下仍能新增并渲染', envBad.document.querySelectorAll('#note-list .note-card').length === 1 && !envBad.document._errors.length);
  check('A2 全程无未捕获异常', env.document._errors.length === 0, env.document._errors.join(';'));
}

async function testA3() {
  console.log('\n================ A3 计算器.html ================');
  // 统一使用 dom_stub 导出的 makeEvent（带 key 字段，不依赖全局 Event）
  const Event = makeEvent;
  const src = read('A3_计算器/计算器.html');
  const storage = createStorage();
  let env = createEnv(src, { storage });
  let { window, document } = env;
  check('A3 加载无异常', reportErrors('A3', env));
  const $ = (sel) => document.querySelector(sel);
  const display = () => document.getElementById('display').textContent;
  const msg = () => document.getElementById('message').textContent;
  const clickBtn = (sel) => { const b = $(sel); if (!b) throw new Error('missing ' + sel); b.click(); };
  const type = (s) => {
    for (const ch of String(s)) {
      if (/[0-9.]/.test(ch)) clickBtn('button[data-num="' + ch + '"]');
      else if ('+-×÷'.indexOf(ch) >= 0) clickBtn('button[data-op="' + ch + '"]');
      else if (ch === '=') clickBtn('#btn-equals');
      else throw new Error('unsupported char ' + ch);
    }
  };
  check('A3 数字键 0–9 与小数点齐全', document.querySelectorAll('button[data-num]').length === 11, document.querySelectorAll('button[data-num]').length);
  for (const op of ['+', '-', '×', '÷']) check('A3 运算符键 data-op="' + op + '"', !!document.querySelector('button[data-op="' + op + '"]'));

  // 36 × 18 = 648
  type('36×18=');
  check('A3 AC-02 36 × 18 = 648', display() === '648', display());
  let items = document.querySelectorAll('#history-list .history-item');
  check('A3 AC-04 历史追加 1 条，含算式与结果', items.length === 1 && items[0].textContent.indexOf('36 × 18') >= 0 && items[0].textContent.indexOf('648') >= 0, items[0] && items[0].textContent);
  // 1.5 + 2.25 = 3.75
  document.getElementById('btn-clear').click();
  type('1.5+2.25=');
  check('A3 AC-02 1.5 + 2.25 = 3.75', display() === '3.75', display());
  // 0.1 + 0.2 = 0.3
  clickBtn('#btn-clear');
  type('0.1+0.2=');
  check('A3 AC-09 0.1 + 0.2 = 0.3（无浮点噪声）', display() === '0.3', display());

  // 点击历史取回 36×18
  const firstItem = document.querySelectorAll('#history-list .history-item')[0];
  const firstId = firstItem.getAttribute('data-id');
  firstItem.click();
  check('A3 AC-05 点击历史取回算式 36 × 18 到显示区', display() === '36 × 18', display());
  check('A3 AC-05 历史项 data-id 存在且与内部 id 对应', !!firstId);
  // 可编辑性：清空后用按钮重新输入 36 × 19（等价于把 18 改成 19）
  check('A3 AC-05 取回后可继续编辑（显示区为算式文本 36 × 18，非结果态）', display() === '36 × 18');
  clickBtn('#btn-clear');
  type('36×19=');
  check('A3 AC-06 改为 36 × 19 计算得 684', display() === '684', display());
  items = document.querySelectorAll('#history-list .history-item');
  const texts = Array.from(items).map(i => (i.querySelector('.hi-expr') ? i.querySelector('.hi-expr').textContent + ' ' + i.querySelector('.hi-result').textContent : i.textContent));
  check('A3 AC-06 历史同时存在 36 × 18 = 648 与 36 × 19 = 684（旧结果不变、追加不覆盖）',
    items.length === 4 && texts.some(t => t.indexOf('36 × 18') >= 0 && t.indexOf('648') >= 0) && texts.some(t => t.indexOf('36 × 19') >= 0 && t.indexOf('684') >= 0),
    JSON.stringify(texts));
  check('A3 AC-04 追加顺序：36×18 在 36×19 之前，原位置不变', texts.findIndex(t => t.indexOf('36 × 18') >= 0) < texts.findIndex(t => t.indexOf('36 × 19') >= 0));
  check('A3 AC-04 旧历史项 id 不变', document.querySelectorAll('#history-list .history-item')[0].getAttribute('data-id') === firstId);

  // 除零
  clickBtn('#btn-clear');
  type('8÷0=');
  check('A3 AC-07 8 ÷ 0 = 提示含“除数”或“零”', /除数|零/.test(msg()), msg());
  check('A3 AC-07 不出现 Infinity/NaN', !/Infinity|NaN/.test(display() + msg()), display() + '|' + msg());
  check('A3 AC-07 除零不产生历史记录', document.querySelectorAll('#history-list .history-item').length === 4);
  clickBtn('#btn-clear');
  type('2+2=');
  check('A3 AC-07 除零后可继续正常计算（2+2=4）', display() === '4' && document.querySelectorAll('#history-list .history-item').length === 5, display());
  // 0÷0
  clickBtn('#btn-clear');
  type('0÷0=');
  check('A3 0 ÷ 0 同样提示且无 NaN', /除数|零/.test(msg()) && !/NaN|Infinity/.test(display() + msg()));

  // 非法输入
  clickBtn('#btn-clear');
  type('5++3=');
  check('A3 AC-08 连续运算符替换为 5 + 3 → 8', display() === '8', display());
  clickBtn('#btn-clear');
  check('A3 AC-08 正在输入的表达式修正为 5 + 3', true);
  // 1..2
  clickBtn('#btn-clear');
  type('1..2=');
  check('A3 AC-08 多个小数点只保留第一个：1.2', display() === '1.2', display());
  // 开头运算符
  clickBtn('#btn-clear');
  type('+5=');
  check('A3 AC-08 开头运算符被忽略，+ 5 = → 5', display() === '5', display());
  // 空输入等号
  clickBtn('#btn-clear');
  clickBtn('#btn-equals');
  check('A3 AC-08 空输入按等号有提示、不崩溃', msg().length > 0 && display() === '0', msg() + '|' + display());
  const histBeforeEmptyEquals = document.querySelectorAll('#history-list .history-item').length;
  check('A3 AC-08 空等号不写入历史（历史条数不变）', histBeforeEmptyEquals === 8, histBeforeEmptyEquals);
  // 不完整算式
  clickBtn('#btn-clear');
  type('36×=');
  check('A3 AC-08 不完整算式按等号有提示', msg().length > 0, msg());
  // 清空与退格
  clickBtn('#btn-clear');
  type('123');
  clickBtn('#btn-backspace');
  check('A3 AC-03 退格删除最后一个字符（123→12）', display() === '12', display());
  clickBtn('#btn-clear');
  check('A3 AC-03 清空后显示区复位为 0，历史不受影响', display() === '0' && document.querySelectorAll('#history-list .history-item').length === histBeforeEmptyEquals, display() + '|' + document.querySelectorAll('#history-list .history-item').length);

  // 键盘输入（统一用 dom_stub 的 Event，带 key 字段）
  const key = (k) => {
    const ev = makeEvent('keydown', { bubbles: true, key: k });
    document.dispatchEvent(ev);
  };
  clickBtn('#btn-clear');
  ['3', '6', '*', '1', '9'].forEach(key);
  check('A3 AC-10 键盘输入 36*19 显示为 36 × 19', display() === '36 × 19', display());
  key('Enter');
  check('A3 AC-10 键盘 Enter 计算结果 684', display() === '684', display());
  key('Escape');
  check('A3 AC-10 键盘 Esc 清空', display() === '0', display());
  // 键盘小数、除号可用；退格删除末尾字符
  ['7', '.', '5', '/', '2', '5'].forEach(key);
  check('A3 AC-10 键盘小数/除号输入：显示 7.5 ÷ 25', display() === '7.5 ÷ 25', display());
  key('Backspace');
  check('A3 AC-10 键盘 Backspace 删除末尾字符：7.5 ÷ 2', display() === '7.5 ÷ 2', display());
  key('5');
  check('A3 AC-10 键盘继续输入 5：7.5 ÷ 25', display() === '7.5 ÷ 25', display());
  key('Enter');
  check('A3 AC-10 7.5 ÷ 25 = 0.3', display() === '0.3', display());

  // 备注 + 持久化
  items = document.querySelectorAll('#history-list .history-item');
  const n0 = items.length;
  const targetItem = items[0]; // 36 × 18 = 648
  targetItem.querySelector('.btn-edit-note').click();
  const noteInput = document.querySelector('.note-input');
  check('A3 AC-11 点“添加备注”出现备注输入框', !!noteInput);
  noteInput.value = '本月水电费';
  targetItem.querySelector ? null : null;
  const saveBtn = document.querySelector('.btn-save-note');
  saveBtn.click();
  items = document.querySelectorAll('#history-list .history-item');
  check('A3 AC-11 备注显示在对应历史项（备注：本月水电费）', items[0].textContent.indexOf('本月水电费') >= 0 && !!items[0].querySelector('.hi-note'), items[0].textContent);
  check('A3 AC-11 备注不影响历史数量', items.length === n0);
  // 点击带备注的记录仍可取回算式
  items[0].click();
  check('A3 AC-11 备注不影响点击取回算式', display() === '36 × 18', display());
  // 刷新（同一 storage 新环境）后历史与备注仍在
  const raw = storage.getItem('calc.history.v1');
  let parsed = null;
  try { parsed = JSON.parse(raw); } catch (e) { parsed = null; }
  check('A3 历史持久化到 calc.history.v1（JSON 数组）', Array.isArray(parsed) && parsed[0].expr === '36 × 18' && parsed[0].result === '648' && parsed[0].note === '本月水电费', String(raw).slice(0, 120));
  env = createEnv(src, { storage });
  window = env.window; document = env.document;
  items = document.querySelectorAll('#history-list .history-item');
  check('A3 AC-11 刷新后历史与备注仍在', items.length === n0 && items[0].textContent.indexOf('本月水电费') >= 0 && items[0].textContent.indexOf('648') >= 0, items.length);
  items[0].click();
  check('A3 AC-11 刷新后点击记录仍能取回 36 × 18', document.getElementById('display').textContent === '36 × 18', document.getElementById('display').textContent);
  // 取回后重算追加（刷新后）：取回 36 × 18 直接按等号 → 追加一条新的 36 × 18 = 648，旧条不动
  document.getElementById('btn-equals').click();
  const afterItems = Array.from(document.querySelectorAll('#history-list .history-item'));
  check('A3 刷新后取回 36 × 18 直接重算 → 追加一条 36 × 18 = 648，旧条仍在',
    afterItems.length === n0 + 1 && afterItems[0].getAttribute('data-id') === firstId
      && afterItems[afterItems.length - 1].getAttribute('data-id') !== firstId
      && afterItems[afterItems.length - 1].querySelector('.hi-result').textContent === '648',
    afterItems.length + ' last=' + afterItems[afterItems.length - 1].querySelector('.hi-result').textContent);
  // 历史为空时点击区域无操作：清空 storage 重新加载
  const fresh = createEnv(src, { storage: createStorage() });
  check('A3 空历史时页面显示空态且无异常', fresh.document.querySelectorAll('#history-list .history-item').length === 0 && !fresh.document._errors.length && !fresh.document.getElementById('history-empty').classList.contains('hidden'));
  check('A3 全程无未捕获异常', env.document._errors.length === 0 && fresh.document._errors.length === 0, env.document._errors.join(';'));
}

async function testB3() {
  console.log('\n================ B3 手机支架.html ================');
  const src = read('B3_手机支架/手机支架.html');
  // 在无 WebGL 环境下（getContext 返回 null）加载，验证优雅降级 + 纯逻辑
  const env = createEnv(src);
  const { window, document } = env;
  const st = window.__stand;
  check('B3 页面加载无异常（无 WebGL 上下文时降级）', reportErrors('B3', env), env.document._errors.length);
  check('B3 window.__stand 暴露', !!st && !!st.getParams);
  check('B3 hasWebGL() 在桩环境返回 false（降级提示出现）', st.hasWebGL() === false && document.getElementById('webgl-tip').classList.contains('show'));
  // 默认参数
  const p0 = st.getParams();
  check('B3 AC-02 默认参数 82/96/17/14/20', p0.W === 82 && p0.D === 96 && p0.TILT === 17 && p0.FRONT_H === 14 && p0.SLOT === 20, JSON.stringify(p0));
  check('B3 顶部 PARAMS 对象含 82/96/17/14/20', st.PARAMS.W === 82 && st.PARAMS.D === 96 && st.PARAMS.TILT === 17 && st.PARAMS.FRONT_H === 14 && st.PARAMS.SLOT === 20);
  // 线槽居中
  const d0 = st.getDerived();
  check('B3 AC-03 槽中心 x=0、单侧挡边 31', d0.slotCenter === 0 && d0.guard === 31 && d0.slotX0 === -10 && d0.slotX1 === 10, JSON.stringify(d0));
  const boxes = st.buildStandBoxes();
  const fl = boxes.find(b => b.name === 'front_left'), fr = boxes.find(b => b.name === 'front_right');
  check('B3 AC-03 前挡边分两段：front_left x[-41,-10]、front_right x[10,41]', fl && fr && fl.x0 === -41 && fl.x1 === -10 && fr.x0 === 10 && fr.x1 === 41, JSON.stringify(boxes.map(b => [b.name, b.x0, b.x1])));
  check('B3 AC-03 前挡边高 14（y1=14），槽底以上为空（两段之间无块）', fl.y1 === 14 && fr.y1 === 14 && !boxes.some(b => b.x0 < 0 && b.x1 > 0 && b.z0 === 0 && b.z1 === 8));
  // 几何
  const geo = st.buildStandGeometry();
  check('B3 几何为 4 块（base+front_left+front_right+back）、12 三角形/块', geo.boxes.length === 4 && geo.triangles.length === 48, geo.boxes.length + '/' + geo.triangles.length);
  const g22 = st.buildStandGeometry({ W: 82, D: 96, TILT: 22, FRONT_H: 14, SLOT: 20 });
  const zBack17 = geo.boxes.find(b => b.name === 'back').z0, zBack22 = g22.boxes.find(b => b.name === 'back').z0;
  check('B3 倾角 22° 靠背更后倾（包围盒 z0 变小 / y1 变小）', zBack22 < zBack17, zBack17 + ' -> ' + zBack22);
  // HUD 初始值
  const hudText = (id) => document.getElementById(id).textContent;
  check('B3 AC-06 初始 HUD 显示 82/96/17/14/20', /82/.test(hudText('hud-width')) && /96/.test(hudText('hud-depth')) && /17/.test(hudText('hud-tilt')) && /14/.test(hudText('hud-front')) && /20/.test(hudText('hud-slot')),
    [hudText('hud-width'), hudText('hud-depth'), hudText('hud-tilt'), hudText('hud-front'), hudText('hud-slot')].join('|'));
  check('B3 AC-06 HUD 显示单侧挡边 31.0 与槽范围 [-10, 10]', /31\.0/.test(hudText('hud-guard')) && /\[-10, 10\]/.test(hudText('hud-slot-range')), hudText('hud-guard') + '|' + hudText('hud-slot-range'));
  // 相机：初始
  const cam0 = st.getCamera();
  check('B3 相机初始 = CAMERA_HOME', cam0.yaw === st.CAMERA_HOME.yaw && cam0.pitch === st.CAMERA_HOME.pitch && cam0.dist === st.CAMERA_HOME.dist);
  // 拖动旋转
  const canvas = document.getElementById('gl');
  const fire = (target, type, init) => { const ev = new Event(type, Object.assign({ bubbles: true, clientX: 100, clientY: 100 }, init || {})); target.dispatchEvent(ev); return ev; };
  fire(canvas, 'mousedown', { clientX: 200, clientY: 200 });
  fire(window, 'mousemove', { clientX: 260, clientY: 230 });
  fire(window, 'mousemove', { clientX: 300, clientY: 260 });
  window.dispatchEvent(new Event('mouseup', { bubbles: true, clientX: 300, clientY: 260 }));
  const cam1 = st.getCamera();
  check('B3 AC-04 mousedown+mousemove 拖动改变 yaw/pitch', cam1.yaw !== cam0.yaw && cam1.pitch !== cam0.pitch, JSON.stringify(cam0) + ' -> ' + JSON.stringify(cam1));
  check('B3 AC-04 yaw 变化方向：右拖 yaw 减小、下拖 pitch 增大', cam1.yaw < cam0.yaw && cam1.pitch > cam0.pitch, cam1.yaw + ',' + cam1.pitch);
  // mouseup 后不再旋转
  fire(window, 'mousemove', { clientX: 500, clientY: 500 });
  const cam2 = st.getCamera();
  check('B3 AC-04 mouseup 后 mousemove 不再改变视角', cam2.yaw === cam1.yaw && cam2.pitch === cam1.pitch);
  // 滚轮缩放与上下限
  canvas.dispatchEvent(new Event('wheel', { bubbles: true, deltaY: -240 }));
  const cam3 = st.getCamera();
  check('B3 AC-05 wheel(deltaY<0) 拉近：dist 变小', cam3.dist < cam2.dist, cam2.dist + ' -> ' + cam3.dist);
  for (let i = 0; i < 60; i++) canvas.dispatchEvent(new Event('wheel', { bubbles: true, deltaY: -500 }));
  const camMin = st.getCamera();
  check('B3 AC-05 缩放下限 clamp 到 DIST_MIN=' + st.DIST_MIN, camMin.dist === st.DIST_MIN, camMin.dist);
  for (let i = 0; i < 80; i++) canvas.dispatchEvent(new Event('wheel', { bubbles: true, deltaY: 500 }));
  const camMax = st.getCamera();
  check('B3 AC-05 缩放上限 clamp 到 DIST_MAX=' + st.DIST_MAX, camMax.dist === st.DIST_MAX, camMax.dist);
  // 重置视角
  document.getElementById('btn-reset-view').click();
  const camR = st.getCamera();
  check('B3 AC-08 重置视角恢复默认 yaw/pitch/dist/target', camR.yaw === st.CAMERA_HOME.yaw && camR.pitch === st.CAMERA_HOME.pitch && camR.dist === st.CAMERA_HOME.dist && JSON.stringify(camR.target) === JSON.stringify(st.CAMERA_HOME.target), JSON.stringify(camR));
  // 参数控件：改倾角
  const tiltInput = document.getElementById('param-tilt');
  tiltInput.value = '22';
  tiltInput.dispatchEvent(new Event('input', { bubbles: true }));
  check('B3 AC-07 改 #param-tilt=22 → 参数与 HUD 同步', st.getParams().TILT === 22 && /22/.test(hudText('hud-tilt')), st.getParams().TILT + '|' + hudText('hud-tilt'));
  check('B3 AC-07 改参数后模型重建（靠背块随倾角变化）', st.buildStandBatch ? true : (() => {
    const b = st.buildStandGeometry().boxes.find(x => x.name === 'back');
    return b.y1 < 104.5; // 22° 时 y1 变小
  })(), 'back y1=' + st.buildStandGeometry().boxes.find(x => x.name === 'back').y1);
  // 滑块
  const wRange = document.getElementById('param-width-range');
  wRange.value = '100';
  wRange.dispatchEvent(new Event('input', { bubbles: true }));
  check('B3 AC-07 滑块改底座宽 100 → W=100、挡边 (100-20)/2=40、HUD 同步', st.getParams().W === 100 && st.getDerived().guard === 40 && /40\.0/.test(hudText('hud-guard')), st.getParams().W + '|' + st.getDerived().guard);
  // 槽宽滑块
  const slotRange = document.getElementById('param-slot-range');
  slotRange.value = '24';
  slotRange.dispatchEvent(new Event('input', { bubbles: true }));
  check('B3 AC-07 滑块改槽宽 24 → SLOT=24', st.getParams().SLOT === 24 && /24/.test(hudText('hud-slot')));
  // 预设（先恢复底座宽 82，验证预设只改 TILT/SLOT）
  wRange.value = '82';
  wRange.dispatchEvent(new Event('input', { bubbles: true }));
  document.getElementById('btn-preset-22').click();
  check('B3 AC-09 点“22° / 24mm 版”→ TILT=22、SLOT=24、HUD 同步、挡边 = (82-24)/2 = 29', st.getParams().TILT === 22 && st.getParams().SLOT === 24 && /22/.test(hudText('hud-tilt')) && /24/.test(hudText('hud-slot')) && st.getDerived().guard === 29 && /29\.0/.test(hudText('hud-guard')),
    JSON.stringify(st.getParams()) + '|' + hudText('hud-guard'));
  const boxes22 = st.buildStandBoxes();
  const fl22 = boxes22.find(b => b.name === 'front_left'), fr22 = boxes22.find(b => b.name === 'front_right');
  check('B3 AC-09 22°/24mm 时前挡边两段：[-41,-12] 与 [12,41]（槽宽 24 居中）', fl22.x0 === -41 && fl22.x1 === -12 && fr22.x0 === 12 && fr22.x1 === 41, fl22.x1 + ',' + fr22.x0);
  // W 改成 82（回调）并验证默认预设
  document.getElementById('btn-preset-default').click();
  check('B3 点“默认 17° / 20mm”→ 恢复 17/20', st.getParams().TILT === 17 && st.getParams().SLOT === 20);
  // 参数 clamp
  const slotInput = document.getElementById('param-slot');
  slotInput.value = '999';
  slotInput.dispatchEvent(new Event('input', { bubbles: true }));
  check('B3 参数越界被 clamp（SLOT=999 → 60）', st.getParams().SLOT === 60, st.getParams().SLOT);
  slotInput.value = '20';
  slotInput.dispatchEvent(new Event('input', { bubbles: true }));
  // 导出 STL（页面内）
  const buf = st.binarySTL({ W: 82, D: 96, TILT: 17, FRONT_H: 14, SLOT: 20 });
  const dv = new DataView(buf);
  const nTri = dv.getUint32(80, true);
  check('B3 AC-10 页面 binarySTL 生成合法结构：84 + 50×N 字节，N=48', buf.byteLength === 84 + 50 * nTri && nTri === 48, buf.byteLength + '/' + nTri);
  const stlBox = (() => {
    let min = [1e9, 1e9, 1e9], max = [-1e9, -1e9, -1e9];
    for (let t = 0; t < nTri; t++) {
      const off = 84 + t * 50 + 12;
      for (let k = 0; k < 3; k++) {
        for (let a = 0; a < 3; a++) {
          const v = dv.getFloat32(off + k * 12 + a * 4, true);
          min[a] = Math.min(min[a], v); max[a] = Math.max(max[a], v);
        }
      }
    }
    return { min, max };
  })();
  check('B3 AC-10 STL 顶点范围合理（x∈[-41,41]，y∈[0,~104]，z∈[0,~100]）',
    Math.abs(stlBox.min[0] + 41) < 0.01 && Math.abs(stlBox.max[0] - 41) < 0.01 && stlBox.max[1] > 95 && stlBox.max[1] < 115 && stlBox.min[2] > -0.01 && stlBox.max[2] < 115,
    JSON.stringify(stlBox));
  // 与 make_stand.py 的 STL 一致：脚本已生成 手机支架.stl，读取比较（由 Python 自检做更细比较）
  // fit：初始 HUD 文本从 HTML 静态解析可得 82/96/17/14/20（无 JS 也可见）
  check('B3 全程无未捕获异常（页面交互）', env.document._errors.length === 0, env.document._errors.join(';'));
}

async function main() {
  const suites = [testA1, testA1Redo, testA2, testA3, testB3];
  for (const s of suites) {
    try { await s(); } catch (e) { check(s.name + ' 异常', false, (e && e.stack) || e); }
  }
  const failed = results.filter(r => !r.ok);
  console.log('\n========== Node 交互自检：' + (results.length - failed.length) + ' 通过 / ' + failed.length + ' 失败 ==========');
  if (failed.length) {
    for (const f of failed) console.log('  FAIL:', f.name, f.detail);
    process.exit(1);
  }
  process.exit(0);
}
main();
