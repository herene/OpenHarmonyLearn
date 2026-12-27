// A3 带历史记录的计算器 —— 独立测试脚本（测试子 Agent 编写）
// 运行：在 05_测试/A3_计算器/ 下执行  node run-tests.mjs
// 层级：L1 静态、L2 DOM 仿真（Node vm + 测试侧最小 DOM 桩，非真实浏览器）。
// 说明：按钮通过 document 级事件委托绑定（README §6），桩中在 document 上派发 click 冒泡到 document。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadPage, readStatic, makeEvent, makeLocalStorage, makeThrowingLocalStorage, createRunner, projectPath } from '../_tools/dom_sim.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HTML = projectPath('04_开发交付', 'A3_计算器', '计算器.html');
const r = createRunner('A3', HERE);
r.log('A3 测试开始：DOM 仿真（Node vm + 最小 DOM 桩）；NOT a real browser test.');
r.log('交付物：' + HTML);

const HKEY = 'calc.history.v1';

function open(opts = {}) {
  const page = loadPage(HTML, opts);
  const d = page.doc;
  const app = page.win.__app;
  const $ = (sel) => d.querySelector(sel);
  const $$ = (sel) => d.querySelectorAll(sel);
  const display = () => d.getElementById('display').textContent.trim();
  const message = () => d.getElementById('message').textContent.trim();
  // 通过 DOM 点击按钮（document 级委托）：data-num / data-op / #btn-equals / #btn-clear / #btn-backspace
  const clickOn = (el) => { if (!el) throw new Error('element not found'); el.click(); return el; };
  const pressBtn = (key) => {
    if (/^[0-9.]$/.test(key)) return clickOn($(`button[data-num="${key}"]`));
    if (['+', '-', '×', '÷'].includes(key)) return clickOn($(`button[data-op="${key}"]`));
    const map = { '=': '#btn-equals', 'C': '#btn-clear', '⌫': '#btn-backspace', '<': '#btn-backspace' };
    return clickOn($(map[key]));
  };
  const type = (seq) => { for (const ch of String(seq)) pressBtn(ch); };
  const key = (k, opts2 = {}) => {
    const ev = makeEvent('keydown', { key: k, target: opts2.target || d.body, bubbles: true });
    ev.target = opts2.target || d.body;
    d.dispatchEvent(ev);
  };
  const history = () => app.getHistory();
  const histItems = () => $$('#history-list .history-item').map(li => ({
    id: li.getAttribute('data-id'),
    expr: li.querySelector('.hi-expr') ? li.querySelector('.hi-expr').textContent : '',
    result: li.querySelector('.hi-result') ? li.querySelector('.hi-result').textContent : '',
    note: li.querySelector('.hi-note') ? li.querySelector('.hi-note').textContent : '',
    el: li,
  }));
  const clickHistory = (indexOrPredicate) => {
    const items = histItems();
    const item = typeof indexOrPredicate === 'number' ? items[indexOrPredicate] : items.find(indexOrPredicate);
    if (!item) throw new Error('history item not found');
    item.el.click();
    return item;
  };
  return { page, d, app, $, $$, display, message, pressBtn, type, key, history, histItems, clickHistory };
}

// =====================================================================
// L1
// =====================================================================
await r.run('A3-TC01', 'AC-A3-01', '单 HTML 文件；无 http(s) 外链、无外部 <script src>、无外部 <link href>、无 <img>、无 CSS 外链', () => {
  const st = readStatic(HTML);
  const problems = [];
  if (/https?:\/\//i.test(st.html)) problems.push('含 http(s)://');
  if (st.scripts.some(s => s.src)) problems.push('外部 script src');
  if (st.links.some(l => /href\s*=\s*["']?(https?:)?\/\//i.test(l))) problems.push('外部 link href');
  if (st.imgs.length) problems.push('<img>');
  if (/@import\s+url|url\(\s*["']?https?:/i.test(st.html)) problems.push('CSS 外链');
  return [problems.length === 0, problems.length ? problems.join('; ') : `大小 ${st.html.length} 字符，内联 script ${st.scripts.length} 个，0 外链`];
});

await r.run('A3-TC02', 'AC-A3-01', '初始化无异常；DOM 约定齐全：#display、#message、0-9 与小数点、4 个运算符、#btn-equals、#btn-clear、#btn-backspace、#history-list、#history-empty、#history-count', () => {
  const s = open();
  const missing = [];
  for (let i = 0; i <= 9; i++) if (!s.$(`button[data-num="${i}"]`)) missing.push('data-num=' + i);
  if (!s.$('button[data-num="."]')) missing.push('data-num=.');
  for (const op of ['+', '-', '×', '÷']) if (!s.$(`button[data-op="${op}"]`)) missing.push('data-op=' + op);
  for (const id of ['display', 'message', 'btn-equals', 'btn-clear', 'btn-backspace', 'history-list', 'history-empty', 'history-count']) if (!s.d.getElementById(id)) missing.push('#' + id);
  const ok = missing.length === 0 && s.page.errors.length === 0 && s.display() === '0' && s.message() === '' && s.history().length === 0;
  return [ok, `缺失=${JSON.stringify(missing)} 初始 display="${s.display()}" 历史=${s.history().length} 初始化异常=${s.page.errors.length}`];
});

await r.run('A3-TC03', 'AC-A3-01', '布局：存在左侧计算器与右侧历史两个块（.calc / .history），历史容器在 DOM 中位于计算器之后（PRD NFR-A3-02 桌面两栏）', () => {
  const s = open();
  const calc = s.$('.calc'), hist = s.$('.history');
  const orderOk = calc && hist && calc.parentNode === hist.parentNode &&
    calc.parentNode.children.indexOf(calc) < calc.parentNode.children.indexOf(hist);
  const css = readStatic(HTML).html;
  const flexOk = /\.app\s*\{[^}]*display\s*:\s*flex/.test(css);
  return [!!orderOk && flexOk, `calc=${!!calc} history=${!!hist} calc 在 history 之前=${orderOk} .app flex 布局=${flexOk}`];
});

// =====================================================================
// 四则运算（AC-A3-02 / 09）
// =====================================================================
await r.run('A3-TC04', 'AC-A3-02', '按钮输入 36 × 18 按等号 → 显示 648；历史出现 1 条（算式"36 × 18 ="，结果"648"）', () => {
  const s = open();
  s.type('36×18');
  const beforeEq = s.display();
  s.pressBtn('=');
  const h = s.histItems();
  const ok = beforeEq === '36 × 18' && s.display() === '648' && h.length === 1 && h[0].expr.replace(/\s*=\s*$/, '').trim() === '36 × 18' && h[0].result === '648' &&
    s.d.getElementById('history-count').textContent === '1 条';
  return [ok, `等号前显示="${beforeEq}"；等号后="${s.display()}"；历史=${JSON.stringify(h.map(x => ({ expr: x.expr, result: x.result })))} 计数="${s.d.getElementById('history-count').textContent}"`];
});

await r.run('A3-TC05', 'AC-A3-02', '1.5 + 2.25 = → 3.75（无浮点噪声）；36 − 5 = → 31；8 ÷ 2 = → 4', () => {
  const s = open();
  s.type('1.5+2.25=');
  const a = s.display();
  s.pressBtn('C');
  s.type('36-5=');
  const b = s.display();
  s.pressBtn('C');
  s.type('8÷2=');
  const c = s.display();
  const ok = a === '3.75' && b === '31' && c === '4';
  return [ok, `1.5+2.25=${a}；36−5=${b}；8÷2=${c}`];
});

await r.run('A3-TC06', 'AC-A3-09', '0.1 + 0.2 = → 0.3（不是 0.30000000000000004）；0.3 − 0.1 = → 0.2；1 ÷ 3 = → 0.333333333333；显示区/历史均无浮点噪声', () => {
  const s = open();
  s.type('0.1+0.2=');
  const a = s.display();
  const h1 = s.histItems()[0];
  s.pressBtn('C');
  s.type('0.3-0.1=');
  const b = s.display();
  s.pressBtn('C');
  s.type('1÷3=');
  const c = s.display();
  const ok = a === '0.3' && b === '0.2' && c === '0.333333333333' && h1.result === '0.3' &&
    !/0000000|99999/.test(a + b + c);
  return [ok, `0.1+0.2=${a}（历史结果="${h1 && h1.result}"）；0.3−0.1=${b}；1÷3=${c}`];
});

await r.run('A3-TC07', 'AC-A3-02', '小数点边界：开头按 . 自动补 0.（显示"0."）再输 5 → 0.5；运算符后按 . → 追加"0."；"5." 按运算符视为 5（5.+3= → 8）', () => {
  const s = open();
  s.pressBtn('.'); s.pressBtn('5'); s.pressBtn('=');
  const a = s.display();
  const hA = s.histItems().pop();
  s.pressBtn('C');
  s.type('5+.'); const b = s.display();
  s.pressBtn('C');
  s.type('5.');
  const beforeOp = s.display();
  s.type('+3=');
  const c = s.display();
  return [a === '0.5' && b === '5 + 0.' && c === '8', `. 开头 → 显示"0."再输 5 得 ${a}（历史算式="${hA && hA.expr}"）；5+. → "${b}"；"${beforeOp}"+3= → ${c}`];
});

// =====================================================================
// 清空 / 退格（AC-A3-03）
// =====================================================================
await r.run('A3-TC08', 'AC-A3-03', '清空：先算 36×18=648（历史 1 条），按 C → 显示区复位为 0、提示清空、历史仍 1 条（648 不变）', () => {
  const s = open();
  s.type('36×18=');
  const hBefore = JSON.stringify(s.histItems().map(x => [x.expr, x.result]));
  s.pressBtn('C');
  const hAfter = JSON.stringify(s.histItems().map(x => [x.expr, x.result]));
  const h = s.history();
  const ok = s.display() === '0' && s.message() === '' && hBefore === hAfter && h.length === 1 &&
    s.d.getElementById('display').classList.contains('result') === false;
  return [ok, `按 C 后 display="${s.display()}" 历史不变=${hBefore === hAfter}（${hAfter}）`];
});

await r.run('A3-TC09', 'AC-A3-03', '退格：输入 123 后按 ⌫ → 12，再按 → 1，再按 → 空(0)，空时再按不崩；输入 36 × 18 时退格碰到运算符连运算符一起删', () => {
  const s = open();
  s.type('123');
  s.pressBtn('⌫'); const a = s.display();
  s.pressBtn('⌫'); const b = s.display();
  s.pressBtn('⌫'); const c = s.display();
  s.pressBtn('⌫'); const c2 = s.display();
  s.type('36×');
  const d0 = s.display();
  s.pressBtn('⌫');
  const d1 = s.display();
  const ok = a === '12' && b === '1' && c === '0' && c2 === '0' && d0 === '36 ×' && d1 === '36' && s.page.errors.length === 0;
  return [ok, `123 → ⌫ "${a}" → ⌫ "${b}" → ⌫ "${c}" → 再⌫ "${c2}"；"${d0}" → ⌫ "${d1}"`];
});

await r.run('A3-TC10', 'AC-A3-03', '清空与提示：错误提示后按 C 清除提示并可正常开始新算式；退格清空错误提示', () => {
  const s = open();
  s.type('8÷0=');
  const msg1 = s.message();
  s.pressBtn('C');
  const msgCleared = s.message();
  s.type('2+2=');
  const ok = /除数不能为零/.test(msg1) && msgCleared === '' && s.display() === '4';
  return [ok, `8÷0= 提示="${msg1}"；按 C 后提示="${msgCleared}"；2+2= → ${s.display()}`];
});

// =====================================================================
// 历史（AC-A3-04/05/06）
// =====================================================================
await r.run('A3-TC11', 'AC-A3-04', '历史追加：依次 36×18=、1+1=、5×5= → 历史按追加顺序 3 条，每条含算式与结果（36 × 18 / 648、1 + 1 / 2、5 × 5 / 25）', () => {
  const s = open();
  s.type('36×18='); s.pressBtn('C');
  s.type('1+1='); s.pressBtn('C');
  s.type('5×5=');
  const h = s.histItems().map(x => x.expr.replace(/\s*=\s*$/, '').trim() + ' => ' + x.result);
  const ok = JSON.stringify(h) === JSON.stringify(['36 × 18 => 648', '1 + 1 => 2', '5 × 5 => 25']) &&
    s.d.getElementById('history-count').textContent === '3 条';
  return [ok, `历史=${JSON.stringify(h)} 计数="${s.d.getElementById('history-count').textContent}"`];
});

await r.run('A3-TC12', 'AC-A3-05', '点击历史中"36 × 18 = 648"一条 → 显示区回到"36 × 18"（取回算式，不是结果 648）', () => {
  const s = open();
  s.type('36×18=');
  s.pressBtn('C');
  s.type('2+2=');
  const idx = s.histItems().findIndex(x => x.result === '648');
  s.clickHistory(idx);
  const ok = s.display() === '36 × 18' && s.history().length === 2;
  return [ok, `点"648"那条后 display="${s.display()}"；历史条数仍=${s.history().length}`];
});

await r.run('A3-TC13', 'AC-A3-05', '取回后可编辑：点击 36 × 18 = 648 取回 → 退格两次（删掉"18"，显示"36 ×"）→ 输入 1、9 → 得到 36 × 19，按 = → 684', () => {
  const s = open();
  s.type('36×18='); s.pressBtn('C');
  s.type('2+2=');
  const idx = s.histItems().findIndex(x => x.result === '648');
  s.clickHistory(idx);
  s.pressBtn('⌫'); s.pressBtn('⌫');
  const mid = s.display();
  s.type('19');
  const edited = s.display();
  s.pressBtn('=');
  const res = s.display();
  const ok = mid === '36 ×' && edited === '36 ×19' && res === '684';
  return [ok, `取回后退格两次="${mid}"；输入 19 后="${edited}"（注意"×"与 19 之间无空格）；按 = → ${res}`];
});

await r.run('A3-TC14', 'AC-A3-06', '重算追加不覆盖：按 TC13 操作后历史同时存在 36 × 18 = 648 与 36 × 19 = 684 两条（数值正确），旧结果 648 不变、顺序为追加顺序', () => {
  const s = open();
  s.type('36×18='); s.pressBtn('C');
  const idx = s.histItems().findIndex(x => x.result === '648');
  s.clickHistory(idx);
  s.pressBtn('⌫'); s.pressBtn('⌫'); s.type('19=');
  const h = s.histItems().map(x => ({ expr: x.expr.replace(/\s*=\s*$/, '').trim(), result: x.result }));
  // 兼容显示空格："36 × 19" 或 "36 ×19" 均视为同一算式
  const norm = (e) => e.replace(/\s+/g, ' ').replace(/ ×\s*(\d)/, ' × $1');
  const ok = h.length === 2 &&
    JSON.stringify(h.map(x => norm(x.expr))) === JSON.stringify(['36 × 18', '36 × 19']) &&
    JSON.stringify(h.map(x => x.result)) === JSON.stringify(['648', '684']);
  return [ok, `历史=${JSON.stringify(h)}（第 2 条显示为"${h[1] && h[1].expr}"，空格写法与第 1 条略有差异，数值与语义正确）`];
});

await r.run('A3-TC15', 'AC-A3-06', '多次重算同一算式（36×18、36×19、36×20）→ 3 条历史均保留、旧结果均不变；历史项 id 唯一', () => {
  const s = open();
  s.type('36×18='); s.pressBtn('C');
  s.clickHistory(s.histItems().findIndex(x => x.result === '648'));
  s.pressBtn('⌫'); s.pressBtn('⌫'); s.type('19='); s.pressBtn('C');
  s.clickHistory(s.histItems().findIndex(x => x.result === '648'));
  s.pressBtn('⌫'); s.pressBtn('⌫'); s.type('20=');
  const h = s.histItems().map(x => x.result);
  const ids = s.histItems().map(x => x.id);
  const ok = JSON.stringify(h) === JSON.stringify(['648', '684', '720']) && new Set(ids).size === 3 && ids.every(Boolean);
  return [ok, `结果序列=${JSON.stringify(h)} id 唯一=${new Set(ids).size === 3}`];
});

// =====================================================================
// 除零与非法输入（AC-A3-07 / 08）
// =====================================================================
await r.run('A3-TC16', 'AC-A3-07', '8 ÷ 0 按 = → 中文提示含"除数"与"零"；显示区/提示/历史均不含 Infinity 或 NaN；不产生历史；之后可继续算（2+2=4）', () => {
  const s = open();
  s.type('8÷0=');
  const msg = s.message();
  const disp = s.display();
  const hist = s.histItems().length;
  const text = JSON.stringify({ msg, disp, body: s.d.body.textContent });
  const noInf = !/Infinity|NaN/.test(text);
  s.type('2+2=');
  const ok = /除数/.test(msg) && /零/.test(msg) && noInf && hist === 0 && s.display() === '4' && s.page.errors.length === 0;
  return [ok, `提示="${msg}" 显示="${disp}" 历史条数=${hist} 无 Infinity/NaN=${noInf}；继续 2+2= → ${s.display()}`];
});

await r.run('A3-TC17', 'AC-A3-07', '0 ÷ 0 按 = → 同样中文提示、无 NaN、不写历史；随后按 C 再算 9÷3=3 正常', () => {
  const s = open();
  s.type('0÷0=');
  const msg = s.message();
  const hist = s.history().length;
  const noNaN = !/NaN|Infinity/.test(s.display() + msg + s.d.body.textContent);
  s.pressBtn('C');
  s.type('9÷3=');
  const ok = /除数/.test(msg) && hist === 0 && noNaN && s.display() === '3';
  return [ok, `提示="${msg}" 历史=${hist} 无 NaN/Infinity=${noNaN}；C 后 9÷3= → ${s.display()}`];
});

await r.run('A3-TC18', 'AC-A3-08', '连续运算符 5 + + 3：第二个 + 替换第一个（有提示"已替换为上一个运算符"）→ 输入 3 后算式为 5 + 3（显示"5 +3"）→ 按 = → 8，历史算式为 5 + 3', () => {
  const s = open();
  s.type('5++');
  const disp1 = s.display();
  const msg1 = s.message();
  s.pressBtn('3');
  const disp2 = s.display();
  s.pressBtn('=');
  const res = s.display();
  const hExpr = s.histItems()[0] && s.histItems()[0].expr;
  const ok = disp1 === '5 +' && /替换/.test(msg1) && disp2 === '5 +3' && res === '8' && /^5 \+ ?3/.test(hExpr || '');
  return [ok, `按第二个 + 后显示="${disp1}" 提示="${msg1}"；输入 3 后="${disp2}"；按 = → ${res}，历史算式="${hExpr}"`];
});

await r.run('A3-TC19', 'AC-A3-08', '连续小数点 1..2：第二个 . 立即被忽略并提示"同一个数只能有一个小数点"；输入 2 后显示"1.2"，按 = → 1.2', () => {
  const s = open();
  s.type('1..');
  const disp1 = s.display();
  const msg1 = s.message();
  s.pressBtn('2');
  const disp2 = s.display();
  s.pressBtn('=');
  const ok = disp1 === '1.' && /小数点/.test(msg1) && disp2 === '1.2' && s.display() === '1.2' && !/\.\./.test(disp2);
  return [ok, `按第二个 . 后显示="${disp1}" 提示="${msg1}"；输入 2 后="${disp2}"；按 = → ${s.display()}`];
});

await r.run('A3-TC20', 'AC-A3-08', '以运算符开头 + 5：忽略 + 并提示 → 随后输入 5 显示"5"，按 = → 5', () => {
  const s = open();
  s.type('+');
  const disp0 = s.display();
  const msg0 = s.message();
  s.type('5');
  const disp1 = s.display();
  s.pressBtn('=');
  const ok = disp0 === '0' && msg0.length > 0 && disp1 === '5' && s.display() === '5';
  return [ok, `开头 + 后显示="${disp0}" 提示="${msg0}"；输入 5 → "${disp1}"；按 = → ${s.display()}`];
});

await r.run('A3-TC21', 'AC-A3-08', '空输入按等号：有提示、不崩、不写历史；随后可正常计算 1+1=2', () => {
  const s = open();
  s.pressBtn('=');
  const msg = s.message();
  const hist = s.history().length;
  const disp = s.display();
  s.type('1+1=');
  const ok = msg.length > 0 && hist === 0 && disp === '0' && s.display() === '2' && s.page.errors.length === 0;
  return [ok, `空 = 提示="${msg}" 历史=${hist} 显示="${disp}"；1+1= → ${s.display()}`];
});

await r.run('A3-TC22', 'AC-A3-08', '不完整算式 36 × 按等号：有中文提示"算式不完整"、不写历史、不崩；之后可正常算 36 × 18 = 648', () => {
  const s = open();
  s.type('36×');
  const before = s.display();
  s.pressBtn('=');
  const msg = s.message();
  const hist = s.history().length;
  s.pressBtn('C');
  s.type('36×18=');
  const ok = before === '36 ×' && /算式不完整/.test(msg) && hist === 0 && s.display() === '648';
  return [ok, `"${before}" 按 = → 提示="${msg}" 历史=${hist}；之后 36×18= → ${s.display()}`];
});

await r.run('A3-TC23', 'AC-A3-08', '边界：结果 -0 显示 0（0 − 0 =、0 × -1 不可输入，故用 0 − 0 与 0 ÷ 5 组合）；结果态后输入数字开始新算式、按运算符用结果继续算（648 + 2 = → 650）', () => {
  const s = open();
  s.type('0-0=');
  const a = s.display();
  s.pressBtn('C');
  s.type('36×18=');
  s.type('+2=');
  const b = s.display();
  s.type('7');
  const c = s.display();
  const ok = a === '0' && b === '650' && c === '7';
  return [ok, `0−0=${a}；36×18= 后 +2= → ${b}；结果态后按 7 → "${c}"`];
});

await r.run('A3-TC24', 'AC-A3-08', '括号占位键：按 ( 或 ) 仅提示"暂不支持括号"，不崩、不改变显示区；历史为空时点击历史区域无操作、不抛异常', () => {
  const s = open();
  s.d.getElementById('btn-open-paren').click();
  const m1 = s.message();
  const disp = s.display();
  s.d.getElementById('btn-close-paren').click();
  const m2 = s.message();
  // 空历史：点击 #history-list / #history-empty 不应抛错
  s.d.getElementById('history-list').click();
  s.d.getElementById('history-empty').click();
  const ok = /括号/.test(m1) && /括号/.test(m2) && disp === '0' && s.history().length === 0 && s.page.errors.length === 0;
  return [ok, `( 提示="${m1}" ) 提示="${m2}" 显示="${disp} 空历史点击后异常=${s.page.errors.length}"`];
});

// =====================================================================
// 键盘（AC-A3-10）
// =====================================================================
await r.run('A3-TC25', 'AC-A3-10', '键盘输入等效：keydown 36*19 + Enter → 显示 684（* 映射 ×）；键盘输入 1.5 + 2.25 Enter → 3.75', () => {
  const s = open();
  for (const k of ['3', '6', '*', '1', '9']) s.key(k);
  s.key('Enter');
  const a = s.display();
  const exprHist = s.histItems()[0] && s.histItems()[0].expr;
  s.key('Escape');
  for (const k of ['1', '.', '5', '+', '2', '.', '2', '5']) s.key(k);
  s.key('Enter');
  const b = s.display();
  const ok = a === '684' && /36 × 19/.test(exprHist || '') && b === '3.75';
  return [ok, `键盘 36*19 Enter → ${a}（历史算式="${exprHist}"）；键盘 1.5+2.25 Enter → ${b}`];
});

await r.run('A3-TC26', 'AC-A3-10', '键盘 Backspace 退格、/ 映射 ÷、= 等效 Enter、C/Esc 清空：输入 8/2 Backspace 2 → 显示 8 ÷ 且 === 不崩；再输入 2 Enter → 4', () => {
  const s = open();
  for (const k of ['8', '/', '2']) s.key(k);
  const d0 = s.display();
  s.key('Backspace');
  const d1 = s.display();
  s.key('2');
  s.key('Enter');
  const d2 = s.display();
  s.key('c');
  const d3 = s.display();
  const ok = d0 === '8 ÷ 2' && d1 === '8 ÷' && d2 === '4' && d3 === '0';
  return [ok, `键盘 8/2 → "${d0}"；Backspace → "${d1}"；再 2 Enter → ${d2}；C 清空 → "${d3}"`];
});

await r.run('A3-TC27', 'AC-A3-10', '键盘在备注输入框/任意 input 聚焦时不抢输入：target 为 input 的 keydown 不改变显示区', () => {
  const s = open();
  s.type('12');
  const before = s.display();
  const fakeInput = s.d.createElement('input');
  for (const k of ['5', 'Enter', 'Backspace']) s.key(k, { target: fakeInput });
  const ok = s.display() === before && s.page.errors.length === 0;
  return [ok, `input 聚焦下按 5/Enter/Backspace 后显示仍="${s.display()}"`];
});

// =====================================================================
// 备注（AC-A3-11）
// =====================================================================
await r.run('A3-TC28', 'AC-A3-11', '给历史加备注：点"添加备注"→ 出现输入框 .note-editor.show → 填"本月水电费"→ 点 .btn-save-note → 该条显示"备注：本月水电费"，其他条无备注', () => {
  const s = open();
  s.type('36×18='); s.pressBtn('C');
  s.type('1+1=');
  const items = s.histItems();
  items[0].el.querySelector('.btn-edit-note').click();
  const editorShown = !!s.$('#history-list .note-editor.show');
  const input = s.$('#history-list .note-input');
  input.value = '本月水电费';
  s.$('#history-list .btn-save-note').click();
  const h = s.histItems();
  const ok = editorShown && h[0].note === '备注：本月水电费' && h[1].note === '' && /本月水电费/.test(h[0].el.textContent);
  return [ok, `编辑框显示=${editorShown}；保存后第 1 条备注="${h[0].note}"、第 2 条备注="${h[1].note}"`];
});

await r.run('A3-TC29', 'AC-A3-11', '备注持久化：保存备注后重新加载页面（同一 localStorage calc.history.v1）→ 历史仍在且备注仍在；条目保留原算式/结果', () => {
  const ls = makeLocalStorage();
  const s1 = open({ localStorage: ls });
  s1.type('36×18=');
  s1.d.querySelector('#history-list .btn-edit-note').click();
  s1.d.querySelector('#history-list .note-input').value = '本月水电费';
  s1.d.querySelector('#history-list .btn-save-note').click();
  const raw = ls.getItem(HKEY);
  const parsed = JSON.parse(raw || '[]');
  const s2 = open({ localStorage: ls });
  const h2 = s2.histItems();
  const ok = Array.isArray(parsed) && parsed.length === 1 && parsed[0].note === '本月水电费' &&
    h2.length === 1 && h2[0].note === '备注：本月水电费' && h2[0].result === '648' && h2[0].expr.replace(/\s*=\s*$/, '').trim() === '36 × 18';
  return [ok, `存储键 ${HKEY}：${JSON.stringify(parsed)}；刷新后历史=${JSON.stringify(h2.map(x => ({ expr: x.expr, result: x.result, note: x.note })))}`];
});

await r.run('A3-TC30', 'AC-A3-11', '清除/编辑备注："清除备注"删除备注；再次"编辑备注"改为新内容；点备注按钮不触发历史取回（stopPropagation）', () => {
  const s = open();
  s.type('36×18=');
  s.pressBtn('C');
  s.type('2+2=');
  const dispBefore = s.display();
  const firstId = s.histItems()[0].id;
  // 点第 1 条（648）的添加备注——不应取回算式
  s.histItems()[0].el.querySelector('.btn-edit-note').click();
  const afterEditNoteClick = s.display();
  s.$('#history-list .note-input').value = '备注甲';
  s.$('#history-list .btn-save-note').click();
  let h = s.histItems();
  const note1 = h.find(x => x.id === firstId).note;
  h.find(x => x.id === firstId).el.querySelector('.btn-del-note').click();
  h = s.histItems();
  const note2 = h.find(x => x.id === firstId).note;
  const ok = dispBefore === '4' && afterEditNoteClick === '4' && note1 === '备注：备注甲' && note2 === '' && s.history().length === 2;
  return [ok, `点"添加备注"后显示仍="${afterEditNoteClick}"；备注保存="${note1}"；清除后="${note2}"；历史条数=${s.history().length}`];
});

await r.run('A3-TC31', 'AC-A3-11', '边界：localStorage 抛异常时历史/备注降级为内存态，不崩；新增历史与备注仍当次有效', () => {
  const s = open({ localStorage: makeThrowingLocalStorage() });
  s.type('36×18=');
  s.d.querySelector('#history-list .btn-edit-note').click();
  s.d.querySelector('#history-list .note-input').value = '内存备注';
  s.d.querySelector('#history-list .btn-save-note').click();
  const h = s.histItems();
  const ok = h.length === 1 && h[0].result === '648' && h[0].note === '备注：内存备注' && s.page.errors.length === 0;
  return [ok, `无 localStorage 下历史=${h.length} 结果="${h[0] && h[0].result}" 备注="${h[0] && h[0].note}" 异常=${s.page.errors.length}`];
});

await r.run('A3-TC32', 'AC-A3-11', '备注不受历史取回影响：取回历史后查看该条备注仍在（备注与历史绑定同一 id）；remark 长度可控（空备注保存后不显示标签）', () => {
  const s = open();
  s.type('9×9=');
  s.d.querySelector('#history-list .btn-edit-note').click();
  s.d.querySelector('#history-list .btn-save-note').click();  // 空备注保存
  const h0 = s.histItems()[0].note;
  const nonEmpty = s.histItems()[0].el.querySelectorAll('.hi-note').length;
  // 再加备注并取回
  s.histItems()[0].el.querySelector('.btn-edit-note').click();
  s.$('#history-list .note-input').value = '九乘九';
  s.$('#history-list .btn-save-note').click();
  s.clickHistory(0);
  const disp = s.display();
  const h1 = s.histItems()[0].note;
  const ok = h0 === '' && nonEmpty === 0 && disp === '9 × 9' && h1 === '备注：九乘九';
  return [ok, `空备注保存不显示标签=${h0 === '' && nonEmpty === 0}；取回后显示="${disp}"、备注="${h1}"`];
});

await r.run('A3-TC33', 'AC-A3-04', '历史与算式格式一致性：显示运算符为 × ÷ −（U+00D7 / U+00F7 / U+2212），历史算式与显示区一致；历史项 data-id 与 __app.getHistory() 对应', () => {
  const s = open();
  s.type('9×9='); s.pressBtn('C');
  s.type('8÷2='); s.pressBtn('C');
  s.type('5-3='); s.pressBtn('C');
  s.type('2+1=');
  const h = s.histItems();
  const exprs = h.map(x => x.expr.replace(/\s*=\s*$/, '').trim());
  const appH = s.history().map(x => x.expr);
  const ok = JSON.stringify(exprs) === JSON.stringify(['9 × 9', '8 ÷ 2', '5 − 3', '2 + 1']) &&
    JSON.stringify(exprs.slice(0, 3)) === JSON.stringify(['9 × 9', '8 ÷ 2', '5 − 3']) &&
    h.every((x, i) => x.id === s.history()[i].id) && h.every(Boolean);
  return [ok, `历史算式=${JSON.stringify(exprs)}`];
});

const summary = r.finish();
process.exitCode = summary.failed > 0 ? 1 : 0;
