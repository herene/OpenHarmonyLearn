// A2 可搜索的便签墙 —— 独立测试脚本（测试子 Agent 编写）
// 运行：在 05_测试/A2_便签墙/ 下执行  node run-tests.mjs
// 层级：L1 静态、L2 DOM 仿真（Node vm + 测试侧最小 DOM 桩，非真实浏览器）。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadPage, readStatic, makeEvent, makeLocalStorage, makeThrowingLocalStorage, createRunner, projectPath } from '../_tools/dom_sim.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HTML = projectPath('04_开发交付', 'A2_便签墙', '便签墙.html');
const r = createRunner('A2', HERE);
r.log('A2 测试开始：DOM 仿真（Node vm + 最小 DOM 桩）；NOT a real browser test.');
r.log('交付物：' + HTML);

const KEY = 'noteWall.v1';

function open(opts = {}) {
  const page = loadPage(HTML, opts);
  const d = page.doc;
  const app = page.win.__app;
  const $ = (sel) => d.querySelector(sel);
  const $$ = (sel) => d.querySelectorAll(sel);
  const notes = () => app.getNotes();
  const cards = () => d.getElementById('note-list').querySelectorAll('.note-card');
  const cardIds = () => cards().map(c => c.getAttribute('data-id'));
  const cardTitle = (c) => c.querySelector('.note-title').textContent;
  const cardBody = (c) => c.querySelector('.note-body').textContent;
  const findCard = (id) => cards().find(c => c.getAttribute('data-id') === id) || null;
  // 通过 UI（#btn-new + #note-form submit）新增便签
  const uiAdd = (title, body) => {
    d.getElementById('btn-new').click();
    const form = d.getElementById('note-form');
    form.elements['title'].value = title;
    form.elements['body'].value = body;
    form.dispatchEvent(makeEvent('submit', { target: form }));
  };
  // 通过 UI 编辑第 i 张卡片（按 data-id 点 .btn-edit → 改字段 → submit）
  const uiEdit = (id, title, body) => {
    const c = findCard(id);
    if (!c) throw new Error('card not found: ' + id);
    c.querySelector('.btn-edit').click();
    const form = d.getElementById('note-form');
    if (title !== null) form.elements['title'].value = title;
    if (body !== null) form.elements['body'].value = body;
    form.dispatchEvent(makeEvent('submit', { target: form }));
  };
  const uiDelete = (id) => {
    const c = findCard(id);
    if (!c) throw new Error('card not found: ' + id);
    c.querySelector('.btn-delete').click();
  };
  const search = (kw) => {
    const inp = d.getElementById('search-input');
    inp.value = kw;
    inp.dispatchEvent(makeEvent('input', { target: inp }));
  };
  const recent = () => d.getElementById('recent-list').querySelectorAll('.recent-item').map(el => ({
    id: el.getAttribute('data-id'),
    title: el.querySelector('.recent-title') ? el.querySelector('.recent-title').textContent : '',
    snippet: el.querySelector('.recent-snippet') ? el.querySelector('.recent-snippet').textContent : '',
  }));
  const rawStorage = () => page.win.localStorage.getItem(KEY);
  return { page, d, app, $, $$, notes, cards, cardIds, cardTitle, cardBody, findCard, uiAdd, uiEdit, uiDelete, search, recent, rawStorage };
}

// =====================================================================
// L1
// =====================================================================
await r.run('A2-TC01', 'AC-A2-01', '单 HTML 文件；源码无 http(s) 外链、无外部 <script src>、无外部 <link href>、无 <img>、无 CSS @import 外链', () => {
  const st = readStatic(HTML);
  const problems = [];
  if (/https?:\/\//i.test(st.html)) problems.push('含 http(s)://');
  if (st.scripts.some(s => s.src)) problems.push('外部 script src');
  if (st.links.some(l => /href\s*=\s*["']?(https?:)?\/\//i.test(l))) problems.push('外部 link href');
  if (st.imgs.length) problems.push('<img>');
  if (/@import\s+url|url\(\s*["']?https?:/i.test(st.html)) problems.push('CSS 外链');
  return [problems.length === 0, problems.length ? problems.join('; ') : `大小 ${st.html.length} 字符，内联 script ${st.scripts.length} 个，0 外链`];
});

await r.run('A2-TC02', 'AC-A2-01', '初始化无异常；DOM 约定与 PRD 第 6 节一致：#btn-new/#search-input/#recent-list/#note-list/#note-form(.btn-edit/.btn-delete)、空态、计数、降级提示条', () => {
  const s = open();
  const need = ['btn-new', 'search-input', 'recent-list', 'note-list', 'note-form', 'storage-banner', 'note-count', 'empty-state', 'search-empty', 'recent-empty'];
  const missing = need.filter(id => !s.d.getElementById(id));
  const formHas = !!s.d.querySelector('#note-form input[name="title"]') && !!s.d.querySelector('#note-form textarea[name="body"]') && !!s.d.querySelector('#note-form input[name="id"]');
  const ok = missing.length === 0 && formHas && s.page.errors.length === 0;
  return [ok, `缺失 id=${JSON.stringify(missing)} 表单字段齐全=${formHas} 初始化异常=${s.page.errors.length}`];
});

await r.run('A2-TC03', 'AC-A2-01', '空数据初始态：便签 0 条、显示"还没有便签"空态、最近修改为空、计数 0、localStorage 键 noteWall.v1 已探测且未写入脏数据', () => {
  const s = open();
  const emptyShown = !s.d.getElementById('empty-state').classList.contains('hidden');
  const searchEmptyHidden = s.d.getElementById('search-empty').classList.contains('hidden');
  const recent = s.recent();
  const ok = s.notes().length === 0 && emptyShown && searchEmptyHidden && recent.length === 0 &&
    s.d.getElementById('note-count').textContent === '0' && s.rawStorage() === null && s.page.errors.length === 0;
  return [ok, `空态显示=${emptyShown} 搜索空态隐藏=${searchEmptyHidden} 最近修改=${recent.length} 计数=${s.d.getElementById('note-count').textContent} localStorage[noteWall.v1]=${s.rawStorage()}`];
});

// =====================================================================
// 新增 / 编辑 / 删除（AC-A2-02/03/04）
// =====================================================================
await r.run('A2-TC04', 'AC-A2-02', '点"+ 新建便签"填标题"灵感"、正文"甲"、保存 → 列表出现该卡片（标题/正文正确，带 data-id）、计数=1、表单关闭', () => {
  const s = open();
  s.d.getElementById('btn-new').click();
  const backdropShown = s.d.getElementById('note-form-backdrop').classList.contains('show');
  const formTitle = s.d.getElementById('form-title').textContent;
  const form = s.d.getElementById('note-form');
  form.elements['title'].value = '灵感';
  form.elements['body'].value = '甲';
  form.dispatchEvent(makeEvent('submit', { target: form }));
  const cs = s.cards();
  const ok = backdropShown && formTitle === '新建便签' && cs.length === 1 &&
    s.cardTitle(cs[0]) === '灵感' && s.cardBody(cs[0]) === '甲' &&
    cs[0].getAttribute('data-id') && s.notes().length === 1 &&
    !s.d.getElementById('note-form-backdrop').classList.contains('show') &&
    s.d.getElementById('note-count').textContent === '1' && s.page.errors.length === 0;
  return [ok, `弹层显示=${backdropShown} 表单标题="${formTitle}"；保存后卡片=${cs.length} 标题="${cs[0] && s.cardTitle(cs[0])}" 正文="${cs[0] && s.cardBody(cs[0])}" data-id=${cs[0] && cs[0].getAttribute('data-id')}；计数=${s.d.getElementById('note-count').textContent}`];
});

await r.run('A2-TC05', 'AC-A2-02', '连续新建 3 条（灵感/甲、灵感/乙、购物清单/牛奶鸡蛋）→ 列表 3 张卡片、每条 id 唯一、计数=3', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙'); s.uiAdd('购物清单', '牛奶鸡蛋');
  const ids = s.cardIds();
  const ok = ids.length === 3 && new Set(ids).size === 3 && s.d.getElementById('note-count').textContent === '3' &&
    s.cardTitle(s.cards()[2]) === '购物清单' && s.cardBody(s.cards()[2]) === '牛奶鸡蛋';
  return [ok, `卡片数=${ids.length} 唯一 id 数=${new Set(ids).size} 计数=${s.d.getElementById('note-count').textContent} ids=${JSON.stringify(ids)}`];
});

await r.run('A2-TC06', 'AC-A2-02', '边界：保存后按 Enter 等效？——本实现由 submit 触发（点击 #btn-save 也触发 submit 保存）；取消按钮不加数据', () => {
  const s = open();
  s.d.getElementById('btn-new').click();
  s.d.getElementById('btn-cancel').click();
  const n0 = s.notes().length;
  s.d.getElementById('btn-new').click();
  const form = s.d.getElementById('note-form');
  form.elements['title'].value = '点保存按钮';
  form.elements['body'].value = '内容';
  s.d.getElementById('btn-save').click();   // 桩：type=submit 按钮点击会派发 form submit
  const n1 = s.notes().length;
  const ok = n0 === 0 && n1 === 1 && s.cardTitle(s.cards()[0]) === '点保存按钮';
  return [ok, `取消后=${n0}；点 #btn-save 后=${n1}（桩行为：submit 按钮点击 → form submit 事件，与浏览器一致），标题="${s.cards()[0] && s.cardTitle(s.cards()[0])}"`];
});

await r.run('A2-TC07', 'AC-A2-03', '编辑便签：点第 1 条"编辑"→ 表单回填原内容（标题"灵感"、正文"甲"，表单标题"编辑便签"）→ 改正文为"甲-已修改"保存 → 该条更新，其他 2 条不变', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙'); s.uiAdd('购物清单', '牛奶鸡蛋');
  const id0 = s.cardIds()[0];
  s.findCard(id0).querySelector('.btn-edit').click();
  const form = s.d.getElementById('note-form');
  const prefill = { title: form.elements['title'].value, body: form.elements['body'].value, id: form.elements['id'].value, formTitle: s.d.getElementById('form-title').textContent };
  form.elements['body'].value = '甲-已修改';
  form.dispatchEvent(makeEvent('submit', { target: form }));
  const cs = s.cards();
  const others = cs.slice(1).map(c => s.cardTitle(c) + '|' + s.cardBody(c));
  const ok = prefill.title === '灵感' && prefill.body === '甲' && prefill.id === id0 && prefill.formTitle === '编辑便签' &&
    s.cardBody(s.findCard(id0)) === '甲-已修改' && cs.length === 3 &&
    JSON.stringify(others) === JSON.stringify(['灵感|乙', '购物清单|牛奶鸡蛋']);
  return [ok, `回填=${JSON.stringify(prefill)}；保存后第 1 条正文="${s.findCard(id0) && s.cardBody(s.findCard(id0))}" 其余=${JSON.stringify(others)}`];
});

await r.run('A2-TC08', 'AC-A2-03', '编辑标题：改标题"灵感"→"灵感（改）"后卡片标题更新，正文不变', () => {
  const s = open();
  s.uiAdd('灵感', '甲');
  const id = s.cardIds()[0];
  s.uiEdit(id, '灵感（改）', null);
  const ok = s.cardTitle(s.findCard(id)) === '灵感（改）' && s.cardBody(s.findCard(id)) === '甲';
  return [ok, `标题="${s.cardTitle(s.findCard(id))}" 正文="${s.cardBody(s.findCard(id))}"`];
});

await r.run('A2-TC09', 'AC-A2-04', '删除便签：点"购物清单"的删除 → 该条从列表与 noteWall.v1 移除，其余 2 条不变，计数=2', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙'); s.uiAdd('购物清单', '牛奶鸡蛋');
  const delId = s.cardIds()[2];
  s.uiDelete(delId);
  const cs = s.cards();
  const stored = JSON.parse(s.rawStorage() || '[]');
  const ok = cs.length === 2 && !cs.some(c => c.getAttribute('data-id') === delId) &&
    !stored.some(n => n.id === delId) && stored.length === 2 &&
    cs.map(c => s.cardTitle(c) + '|' + s.cardBody(c)).join(';') === '灵感|甲;灵感|乙' &&
    s.d.getElementById('note-count').textContent === '2';
  return [ok, `删除后列表=${cs.length} 存储条数=${stored.length} 存储不含被删 id=${!stored.some(n => n.id === delId)} 计数=${s.d.getElementById('note-count').textContent}`];
});

await r.run('A2-TC10', 'AC-A2-04', '边界：删除最后一条 → 列表为空、显示空态、最近修改为空并显示"暂无记录"、计数 0、不崩溃', () => {
  const s = open();
  s.uiAdd('唯一', '一条');
  s.uiDelete(s.cardIds()[0]);
  const emptyShown = !s.d.getElementById('empty-state').classList.contains('hidden');
  const recent = s.recent();
  const ok = s.cards().length === 0 && s.notes().length === 0 && emptyShown && recent.length === 0 &&
    s.d.getElementById('recent-empty').style.display !== 'none' && s.d.getElementById('note-count').textContent === '0' &&
    s.page.errors.length === 0;
  return [ok, `卡片=${s.cards().length} 空态显示=${emptyShown} 最近修改=${recent.length} 计数=${s.d.getElementById('note-count').textContent} 异常=${s.page.errors.length}`];
});

// =====================================================================
// 持久化（AC-A2-05）+ 同名（AC-A2-07）
// =====================================================================
await r.run('A2-TC11', 'AC-A2-05', '新建 2 条后 noteWall.v1 为 JSON 数组（含 id/title/body/createdAt/updatedAt/color）；重新加载页面（同一 localStorage）后便签集合与内容一致', () => {
  const ls = makeLocalStorage();
  const s1 = open({ localStorage: ls });
  s1.uiAdd('灵感', '甲'); s1.uiAdd('购物清单', '牛奶');
  const raw = s1.rawStorage();
  const parsed = JSON.parse(raw);
  const shapeOk = Array.isArray(parsed) && parsed.length === 2 && parsed.every(n => typeof n.id === 'string' && n.id && typeof n.title === 'string' && typeof n.body === 'string' && typeof n.createdAt === 'number' && typeof n.updatedAt === 'number');
  // 重新加载（同一 localStorage 实例 → 模拟刷新）
  const s2 = open({ localStorage: ls });
  const list2 = s2.cards().map(c => s2.cardTitle(c) + '|' + s2.cardBody(c));
  const ok = shapeOk && list2.join(';') === '灵感|甲;购物清单|牛奶' && s2.notes().length === 2 && s2.page.errors.length === 0;
  return [ok, `存储结构合格=${shapeOk} 键=${KEY} 刷新后卡片=${JSON.stringify(list2)}`];
});

await r.run('A2-TC12', 'AC-A2-05', '把 3 条便签 JSON 预先写入 noteWall.v1 后加载页面 → 3 条全部渲染（标题/正文/顺序与存储一致）', () => {
  const seed = [
    { id: 'n-a', title: '灵感', body: '甲', createdAt: 1000, updatedAt: 1000, color: '#fff7c2' },
    { id: 'n-b', title: '灵感', body: '乙', createdAt: 2000, updatedAt: 2000, color: '#ffe4d1' },
    { id: 'n-c', title: '购物清单', body: '牛奶鸡蛋', createdAt: 3000, updatedAt: 3000, color: '#dff3ff' },
  ];
  const ls = makeLocalStorage({ [KEY]: JSON.stringify(seed) });
  const s = open({ localStorage: ls });
  const list = s.cards().map(c => c.getAttribute('data-id') + '|' + s.cardTitle(c) + '|' + s.cardBody(c));
  const ok = list.join(';') === 'n-a|灵感|甲;n-b|灵感|乙;n-c|购物清单|牛奶鸡蛋' && s.d.getElementById('note-count').textContent === '3';
  return [ok, `渲染=${JSON.stringify(list)} 计数=${s.d.getElementById('note-count').textContent}`];
});

await r.run('A2-TC13', 'AC-A2-07', '两条同名"灵感"（正文"甲"/"乙"）：编辑"甲"条正文为"甲-已修改"并保存 → 刷新后"甲"变、"乙"不变（按 id 定位）', () => {
  const ls = makeLocalStorage();
  const s1 = open({ localStorage: ls });
  s1.uiAdd('灵感', '甲'); s1.uiAdd('灵感', '乙');
  const idA = s1.cardIds()[0], idB = s1.cardIds()[1];
  const titlesSame = s1.cardTitle(s1.findCard(idA)) === s1.cardTitle(s1.findCard(idB)) && s1.cardTitle(s1.findCard(idB)) === '灵感';
  s1.uiEdit(idA, null, '甲-已修改');
  const stored1 = JSON.parse(s1.rawStorage());
  // 刷新
  const s2 = open({ localStorage: ls });
  const list2 = s2.cards().map(c => s2.cardBody(c));
  const ok = titlesSame && idA !== idB && list2.join(';') === '甲-已修改;乙' &&
    stored1.find(n => n.id === idA).body === '甲-已修改' && stored1.find(n => n.id === idB).body === '乙';
  return [ok, `idA=${idA} idB=${idB}；刷新后正文=${JSON.stringify(list2)}；存储中 甲="${stored1.find(n => n.id === idA).body}" 乙="${stored1.find(n => n.id === idB).body}"`];
});

await r.run('A2-TC14', 'AC-A2-07', '同名便签删除只删选中那条（按 id）：删除"乙"条后"甲"条仍在', () => {
  const ls = makeLocalStorage();
  const s = open({ localStorage: ls });
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙');
  const idB = s.cardIds()[1];
  s.uiDelete(idB);
  const stored = JSON.parse(s.rawStorage());
  const ok = s.cards().length === 1 && s.cardBody(s.cards()[0]) === '甲' && stored.length === 1 && stored[0].body === '甲';
  const remainBody = s.cards().length ? s.cardBody(s.cards()[0]) : '';
  return [ok, `删除"乙"后剩余=${s.cards().length}（正文 "${remainBody}"）存储=${JSON.stringify(stored.map(n => n.body))}`];
});

// =====================================================================
// 搜索（AC-A2-06）
// =====================================================================
await r.run('A2-TC15', 'AC-A2-06', '按标题搜索：输入"购物" → 只显示"购物清单"；清空搜索 → 3 条全部恢复', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙'); s.uiAdd('购物清单', '牛奶鸡蛋');
  s.search('购物');
  const hit = s.cards().map(c => s.cardTitle(c));
  s.search('');
  const all = s.cards().length;
  const ok = hit.length === 1 && hit[0] === '购物清单' && all === 3 &&
    !s.d.getElementById('empty-state').classList.contains('hidden') === false;
  return [ok, `搜"购物"命中=${JSON.stringify(hit)}；清空后恢复=${all} 条`];
});

await r.run('A2-TC16', 'AC-A2-06', '按正文搜索：输入"牛奶" → 命中"购物清单"（标题不含关键字）；输入"甲" → 命中正文"甲"的便签', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('购物清单', '牛奶鸡蛋');
  s.search('牛奶');
  const hit1 = s.cards().map(c => s.cardTitle(c));
  s.search('甲');
  const hit2 = s.cards().map(c => c.getAttribute('data-id'));
  s.search('');
  const ok = JSON.stringify(hit1) === JSON.stringify(['购物清单']) && hit2.length === 1 && s.cardBody(s.findCard(hit2[0])) === '甲';
  return [ok, `搜"牛奶"→${JSON.stringify(hit1)}；搜"甲"命中正文含"甲"的 1 条=${hit2.length === 1}`];
});

await r.run('A2-TC17', 'AC-A2-06', '搜索无结果：显示空态 #search-empty；不误显示"还没有便签"空态；清空恢复全部', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('购物清单', '牛奶鸡蛋');
  s.search('不存在的关键字');
  const searchEmptyShown = !s.d.getElementById('search-empty').classList.contains('hidden');
  const emptyShown = !s.d.getElementById('empty-state').classList.contains('hidden');
  const cnt0 = s.cards().length;
  s.search('');
  const cnt1 = s.cards().length;
  const ok = searchEmptyShown && !emptyShown && cnt0 === 0 && cnt1 === 2;
  return [ok, `无结果→search-empty 显示=${searchEmptyShown} 主空态显示=${emptyShown} 卡片=${cnt0}；清空后卡片=${cnt1}`];
});

await r.run('A2-TC18', 'AC-A2-06', '搜索边界：大小写不敏感（"ABC" 命中 "abc"）、前后空格被 trim、空串显示全部、搜索只影响列表不改存储', () => {
  const s = open();
  s.uiAdd('ABC', 'Hello World');
  s.search('abc');
  const a = s.cards().length;
  s.search('  abc  ');
  const b = s.cards().length;
  s.search('WORLD');
  const c = s.cards().length;
  s.search('');
  const dlen = s.cards().length;
  const stored = JSON.parse(s.rawStorage() || '[]');
  const ok = a === 1 && b === 1 && c === 1 && dlen === 1 && stored.length === 1 && s.page.errors.length === 0;
  return [ok, `搜 abc=${a}、'  abc  '=${b}、WORLD=${c}、清空=${dlen}；存储条数=${stored.length}`];
});

// =====================================================================
// 最近修改（AC-A2-08/09/10）
// =====================================================================
await r.run('A2-TC19', 'AC-A2-08', '最近修改 2 条时（少于 3 条）：有 2 条就列 2 条，倒序（最新在前），含标题+正文摘要', () => {
  const s = open();
  s.uiAdd('第一条', '正文一'); s.uiAdd('第二条', '正文二');
  const rec = s.recent();
  const ok = rec.length === 2 && rec[0].title === '第二条' && rec[1].title === '第一条' &&
    rec[0].snippet === '正文二' && rec[1].snippet === '正文一';
  return [ok, `最近修改=${JSON.stringify(rec)}`];
});

await r.run('A2-TC20', 'AC-A2-08', '最近修改超过 3 条时只列 3 条（建 5 条 → 3 条，且倒序只含最后 3 条）；编辑最旧一条后它升到首位', () => {
  const s = open();
  for (let i = 1; i <= 5; i++) s.uiAdd('便签' + i, '正文' + i);
  const rec1 = s.recent();
  const first3 = rec1.map(x => x.title);
  const id1 = s.cardIds()[0];
  s.uiEdit(id1, null, '被编辑');   // 编辑最旧一条
  const rec2 = s.recent().map(x => x.title);
  const ok = rec1.length === 3 && JSON.stringify(first3) === JSON.stringify(['便签5', '便签4', '便签3']) &&
    rec2.length === 3 && rec2[0] === '便签1';
  return [ok, `5 条时最近修改=${JSON.stringify(first3)}（应为 3 条倒序）；编辑"便签1"后=${JSON.stringify(rec2)}`];
});

await r.run('A2-TC21', 'AC-A2-09', '点击"最近修改"中某条 → 对应便签卡片被高亮（.highlight）、scrollIntoView 被调用、编辑表单打开并回填该条（id/标题/正文）', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('灵感', '乙'); s.uiAdd('购物清单', '牛奶鸡蛋');
  const rec = s.recent();
  const target = rec[1];   // 第 2 条（最近修改按倒序）
  const items = s.d.getElementById('recent-list').querySelectorAll('.recent-item');
  items[1].click();
  const card = s.findCard(target.id);
  const form = s.d.getElementById('note-form');
  const ok = !!card && card.classList.contains('highlight') && card.scrollIntoViewCalls >= 1 &&
    s.d.getElementById('note-form-backdrop').classList.contains('show') &&
    form.elements['id'].value === target.id && form.elements['title'].value === target.title &&
    s.d.getElementById('form-title').textContent === '编辑便签';
  return [ok, `点第 2 条(id=${target.id})；卡片高亮=${!!card && card.classList.contains('highlight')} scrollIntoView 调用=${card && card.scrollIntoViewCalls} 表单 id=${form.elements['id'].value} 标题="${form.elements['title'].value}" 表单标题="${s.d.getElementById('form-title').textContent}"`];
});

await r.run('A2-TC22', 'AC-A2-09', '边界：搜索过滤使目标便签隐藏时，点击最近修改仍定位该条（清空搜索并显示/高亮、打开编辑框）', () => {
  const s = open();
  s.uiAdd('灵感', '甲'); s.uiAdd('购物清单', '牛奶鸡蛋');
  s.search('购物');           // 只剩 1 张卡片
  const recItems = s.d.getElementById('recent-list').querySelectorAll('.recent-item');
  const targetId = recItems[recItems.length - 1].getAttribute('data-id');  // 较早的"灵感"
  recItems[recItems.length - 1].click();
  const form = s.d.getElementById('note-form');
  const card = s.findCard(targetId);
  const ok = s.cards().length === 2 && !!card && card.classList.contains('highlight') &&
    s.d.getElementById('search-input').value === '' &&
    s.d.getElementById('note-form-backdrop').classList.contains('show') && form.elements['id'].value === targetId;
  return [ok, `点击被搜索隐藏的"${form.elements['title'].value}"条后：卡片数=${s.cards().length} 搜索框="${s.d.getElementById('search-input').value}" 高亮=${!!card && card.classList.contains('highlight')} 表单打开=${s.d.getElementById('note-form-backdrop').classList.contains('show')}`];
});

await r.run('A2-TC23', 'AC-A2-10', '最近修改同步：新建→出现在首位；编辑旧条→升到首位；删除→从最近修改消失；全部删光→最近修改为空', () => {
  const s = open();
  s.uiAdd('A', 'a'); s.uiAdd('B', 'b'); s.uiAdd('C', 'c');
  const afterAdd = s.recent().map(x => x.title);
  s.uiEdit(s.cardIds()[0], null, 'a2');   // 编辑 A
  const afterEdit = s.recent().map(x => x.title);
  const idC = s.cardIds().find(id => s.findCard(id) && s.cardTitle(s.findCard(id)) === 'C');
  s.uiDelete(idC);
  const afterDelete = s.recent().map(x => x.title);
  s.uiDelete(s.cardIds()[0]);
  s.uiDelete(s.cardIds()[0]);
  const afterAllDel = s.recent().length;
  const ok = JSON.stringify(afterAdd) === JSON.stringify(['C', 'B', 'A']) &&
    afterEdit[0] === 'A' && afterEdit.length === 3 &&
    afterDelete.length === 2 && !afterDelete.includes('C') && afterAllDel === 0;
  return [ok, `新建后=${JSON.stringify(afterAdd)}；编辑 A 后=${JSON.stringify(afterEdit)}；删 C 后=${JSON.stringify(afterDelete)}；删光后=${afterAllDel}`];
});

await r.run('A2-TC24', 'AC-A2-10', '最近修改摘要截断：长正文（>40 字）摘要截断并加省略号，标题为特殊字符时正确转义显示（不破坏 DOM）', () => {
  const s = open();
  const longBody = '这是一段很长的正文'.repeat(10);
  s.uiAdd('标题<b>&"引号', longBody);
  const rec = s.recent();
  const snippet = rec[0].snippet;
  const card = s.cards()[0];
  const ok = snippet.length <= 41 && snippet.endsWith('…') && snippet.startsWith('这是一段很长的正文') &&
    s.cardTitle(card) === '标题<b>&"引号' && s.cardBody(card) === longBody && card.querySelectorAll('b').length === 0;
  return [ok, `摘要长度=${snippet.length} 末尾="${snippet.slice(-1)}"；标题回读="${s.cardTitle(card)}"；卡片内注入的 <b> 元素数=${card.querySelectorAll('b').length}`];
});

// =====================================================================
// 边界与降级
// =====================================================================
await r.run('A2-TC25', 'AC-A2-02', '边界：空标题 / 空正文 / 两者皆空——按 README 约定（仅一项空允许保存；两者皆空拒绝并提示 #form-error，不崩溃）', () => {
  const s = open();
  // 两者皆空
  s.d.getElementById('btn-new').click();
  const form = s.d.getElementById('note-form');
  form.elements['title'].value = '';
  form.elements['body'].value = '';
  form.dispatchEvent(makeEvent('submit', { target: form }));
  const errText = s.d.getElementById('form-error').textContent;
  const n0 = s.notes().length;
  const stillOpen = s.d.getElementById('note-form-backdrop').classList.contains('show');
  // 只有标题
  s.d.getElementById('btn-new').click();
  form.elements['title'].value = '只有标题';
  form.elements['body'].value = '';
  form.dispatchEvent(makeEvent('submit', { target: form }));
  const n1 = s.notes().length;
  // 只有正文
  s.d.getElementById('btn-new').click();
  form.elements['title'].value = '';
  form.elements['body'].value = '只有正文';
  form.dispatchEvent(makeEvent('submit', { target: form }));
  const n2 = s.notes().length;
  const ok = n0 === 0 && stillOpen && /请至少填写/.test(errText) && n1 === 1 && n2 === 2 &&
    s.cardTitle(s.cards()[0]) === '只有标题' && s.cardBody(s.cards()[1]) === '只有正文' && s.page.errors.length === 0;
  return [ok, `两者皆空：保存数=${n0} 提示="${errText}" 表单保持打开=${stillOpen}；仅标题后=${n1}；仅正文后=${n2}`];
});

await r.run('A2-TC26', 'AC-A2-05', '边界：localStorage 抛异常（隐私模式/禁用）→ 初始化不崩、显示降级提示条 #storage-banner.show；仍可新增/编辑/删除（内存态）、不抛未捕获异常', () => {
  const s = open({ localStorage: makeThrowingLocalStorage() });
  const bannerShown = s.d.getElementById('storage-banner').classList.contains('show');
  const initErr = s.page.errors.length;
  s.uiAdd('无存储', '也能新增');
  const n1 = s.notes().length;
  const cards1 = s.cards().length;
  const id = s.cardIds()[0];
  let editOk = false, delOk = false;
  if (id) { s.uiEdit(id, null, '也能编辑'); editOk = s.cardBody(s.findCard(id)) === '也能编辑'; s.uiDelete(id); delOk = s.cards().length === 0; }
  const ok = bannerShown && initErr === 0 && n1 === 1 && cards1 === 1 && editOk && delOk && s.page.errors.length === 0;
  return [ok, `降级提示条显示=${bannerShown} 初始化异常=${initErr} 新增后=${n1} 编辑=${editOk} 删除=${delOk} 总异常=${s.page.errors.length}`];
});

await r.run('A2-TC27', 'AC-A2-05', '边界：noteWall.v1 内容为非法 JSON / 非数组对象 / 坏条目 → 加载不崩，坏数据被忽略，页面可用', () => {
  for (const raw of ['{不是合法 JSON', '"字符串"', '{"foo":1}', JSON.stringify([null, 5, { title: '缺 id' }, { id: 'ok', title: 'T', body: 'B' }])]) {
    const ls = makeLocalStorage({ [KEY]: raw });
    const s = open({ localStorage: ls });
    if (s.page.errors.length !== 0) return [false, `raw=${raw.slice(0, 30)} 初始化异常：${s.page.errors[0]}`];
    if (raw.includes('缺 id') && s.notes().length !== 2) return [false, `缺 id 条目未补 id/渲染：notes=${JSON.stringify(s.notes().map(n => n.title))}`];
  }
  return [true, '4 组坏数据（非法 JSON、非数组、无 notes 的对象、含 null/数字/缺 id 的数组）均未抛异常，页面可用'];
});

await r.run('A2-TC28', 'AC-A2-01', '无头/空列表操作边界：空列表时点编辑/删除（不存在）、空搜索、连续打开关闭表单、删除不存在的 id → 均不抛异常', () => {
  const s = open();
  s.search(''); s.search('   ');
  s.d.getElementById('btn-new').click(); s.d.getElementById('btn-cancel').click();
  s.d.getElementById('btn-new').click(); s.d.getElementById('note-form-backdrop').click();   // 点遮罩关闭
  s.app.deleteNote('not-exist');
  s.app.editNote('not-exist', 'x', 'y');
  if (s.app.reload) s.app.reload();
  const ok = s.page.errors.length === 0 && s.page.consoleStub._errors.length === 0 && s.notes().length === 0;
  return [ok, `异常=${s.page.errors.length} 控制台 error=${s.page.consoleStub._errors.length}`];
});

await r.run('A2-TC29', 'AC-A2-07', '稳定性：数据项 id 唯一（同一毫秒内连续创建 20 条）', () => {
  const s = open();
  for (let i = 0; i < 20; i++) s.uiAdd('批量' + i, '正文' + i);
  const ids = s.notes().map(n => n.id);
  const uniq = new Set(ids).size;
  const ok = ids.length === 20 && uniq === 20 && s.d.getElementById('note-count').textContent === '20';
  return [ok, `20 条 → 唯一 id ${uniq} 个，卡片=${s.cards().length}`];
});

const summary = r.finish();
process.exitCode = summary.failed > 0 ? 1 : 0;
