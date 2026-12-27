// 05_测试/_tools/dom_sim.mjs
// 测试子 Agent 独立编写的最小 DOM 仿真（仅供 05_测试 使用；不复用 04_开发交付/_dev_selfcheck 的任何桩）。
// 目的：在无真实浏览器（沙箱禁止 headless/CDP）的前提下，把 HTML 内联 <script> 抽出，
// 在 Node vm 上下文中运行，并用最小 DOM/Canvas/localStorage 桩派发事件、读取 DOM 文本与状态。
// 注意：这是"最小仿真"，不保证与真实浏览器完全一致（例如无布局、无 CSS、无真实 Canvas 绘制）。
// 任何依赖它的结论在测试报告中必须标注为 L2 DOM 仿真，不能写成"浏览器测试通过"。

import vm from 'node:vm';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export class ClassList {
  constructor(el) { this.el = el; this._set = new Set(); }
  _load(arr) { this._set = new Set(arr); }
  add(...c) { c.forEach(x => this._set.add(x)); }
  remove(...c) { c.forEach(x => this._set.delete(x)); }
  contains(c) { return this._set.has(c); }
  toggle(c, force) {
    if (force === undefined) { if (this._set.has(c)) { this._set.delete(c); return false; } this._set.add(c); return true; }
    if (force) this._set.add(c); else this._set.delete(c);
    return !!force;
  }
  toString() { return [...this._set].join(' '); }
}

function camel(s) { return s.replace(/-([a-z])/g, (_, c) => c.toUpperCase()); }

// 浮点近似相等：用于深度比较（仿真里 3D 几何的 sin/cos 计算与手工期望值差 1e-12 级）
export function approxEqual(a, b, eps = 1e-9) {
  if (typeof a === 'number' && typeof b === 'number') return Number.isFinite(a) ? Math.abs(a - b) <= eps : Object.is(a, b);
  if (Array.isArray(a) && Array.isArray(b)) {
    if (a.length !== b.length) return false;
    return a.every((v, i) => approxEqual(v, b[i], eps));
  }
  if (a && b && typeof a === 'object' && typeof b === 'object') {
    const ka = Object.keys(a), kb = Object.keys(b);
    if (ka.length !== kb.length || !ka.every(k => k in b)) return false;
    return ka.every(k => approxEqual(a[k], b[k], eps));
  }
  return a === b;
}
function kebab(s) { return s.replace(/[A-Z]/g, c => '-' + c.toLowerCase()); }

export class Element {
  constructor(tag, doc) {
    this.tagName = String(tag).toUpperCase();
    this.nodeName = this.tagName;
    this.ownerDocument = doc;
    this.children = [];
    this.parentNode = null;
    this.attributes = Object.create(null);
    this.style = {};
    this.classList = new ClassList(this);
    this.listeners = Object.create(null);
    this._text = '';
    this._innerHTML = '';
    this._value = '';
    this.disabled = false;
    this.checked = false;
    this.focused = false;
    this.scrollIntoViewCalls = 0;
    this.clicked = 0;
  }
  get id() { return this.attributes.id || ''; }
  set id(v) { this.attributes.id = String(v); }
  get className() { return this.classList.toString(); }
  set className(v) { this.classList._load(String(v).split(/\s+/).filter(Boolean)); }
  get value() {
    if (this._value !== '' || this.tagName !== 'INPUT' || this._valueSet) return this._value;
    return this.attributes.value !== undefined ? this.attributes.value : '';
  }
  set value(v) { this._value = String(v); this._valueSet = true; }
  _sinkText(t) {
    // 追加一个文本节点（按顺序记录，供 textContent 混合内容拼接）
    if (!this._seq) this._seq = [];
    this._seq.push({ t: 'text', v: String(t) });
    this._text += String(t);
  }
  get textContent() {
    if (this.tagName === 'SCRIPT' || this.tagName === 'STYLE') return '';
    // 把文本段与子元素按「添加顺序」合并：[{t:'text',v}, {t:'el',e}] 记录在 _seq
    if (this._seq && this._seq.length) return this._seq.map(x => (x.t === 'text' ? x.v : x.e.textContent)).join('');
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map(c => c.textContent).join('');
  }
  set textContent(v) {
    this.children = [];
    this._text = String(v == null ? '' : v);
    this._seq = [];
    this._innerHTML = '';
  }
  get innerHTML() { return this._innerHTML; }
  set innerHTML(html) {
    this._innerHTML = String(html == null ? '' : html);
    this.children = [];
    this._text = '';
    this._seq = [];
    parseHTMLInto(this._innerHTML, this, this.ownerDocument);
  }
  setAttribute(name, val) {
    const v = String(val);
    this.attributes[name] = v;
    if (name === 'class') this.classList._load(v.split(/\s+/).filter(Boolean));
    if (name === 'style') {
      v.split(';').forEach(part => {
        const i = part.indexOf(':'); if (i < 0) return;
        const k = part.slice(0, i).trim(), val2 = part.slice(i + 1).trim();
        if (k) this.style[camel(k)] = val2;
      });
    }
  }
  getAttribute(name) { return this.attributes[name] !== undefined ? this.attributes[name] : null; }
  removeAttribute(name) { delete this.attributes[name]; if (name === 'class') this.classList._load([]); }
  hasAttribute(name) { return this.attributes[name] !== undefined; }
  appendChild(child) {
    if (child.parentNode) child.parentNode.removeChild(child);
    child.parentNode = this; this.children.push(child);
    if (!this._seq) this._seq = [];
    this._seq.push({ t: 'el', e: child });
    return child;
  }
  insertBefore(child, ref) {
    if (child.parentNode) child.parentNode.removeChild(child);
    const i = this.children.indexOf(ref);
    child.parentNode = this;
    if (i < 0) this.children.push(child); else this.children.splice(i, 0, child);
    if (!this._seq) this._seq = [];
    const ri = this._seq.findIndex(x => x.t === 'el' && x.e === ref);
    if (ri >= 0) this._seq.splice(ri, 0, { t: 'el', e: child }); else this._seq.push({ t: 'el', e: child });
    return child;
  }
  removeChild(child) {
    if (this._seq) { const si = this._seq.findIndex(x => x.t === 'el' && x.e === child); if (si >= 0) this._seq.splice(si, 1); }
    const i = this.children.indexOf(child);
    if (i >= 0) { this.children.splice(i, 1); child.parentNode = null; }
    return child;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  addEventListener(type, fn) { (this.listeners[type] || (this.listeners[type] = [])).push(fn); }
  removeEventListener(type, fn) {
    if (!this.listeners[type]) return;
    this.listeners[type] = this.listeners[type].filter(f => f !== fn);
  }
  _eventPath() { const p = []; let n = this; while (n) { p.push(n); n = n.parentNode; } return p; }
  dispatchEvent(ev) {
    ev.target = ev.target || this;
    ev.defaultPrevented = ev.defaultPrevented || false;
    ev.propagationStopped = false;
    ev.stopPropagation = () => { ev.propagationStopped = true; };
    ev.preventDefault = () => { ev.defaultPrevented = true; };
    const path = this._eventPath();
    if (ev.bubbles !== false) {
      for (const node of path) {
        const fns = node.listeners[ev.type];
        if (fns) for (const fn of fns.slice()) fn.call(node, ev);
        if (ev.propagationStopped) break;
      }
      // 事件冒泡到 document（文档级事件委托，如 A3 的按钮点击）
      const docNode = this.ownerDocument;
      if (!ev.propagationStopped && docNode && docNode.events && docNode.events[ev.type]) {
        for (const fn of docNode.events[ev.type].slice()) fn.call(docNode, ev);
      }
    } else {
      const fns = this.listeners[ev.type];
      if (fns) for (const fn of fns.slice()) fn.call(this, ev);
    }
    return !ev.defaultPrevented;
  }
  click() {
    this.clicked++;
    const ev = makeEvent('click', { target: this });
    this.dispatchEvent(ev);
    if (this.tagName === 'BUTTON' && this.getAttribute('type') === 'submit') {
      // 最小实现：按钮触发所在 form 的 submit（真实浏览器会 submit 表单；这里用于 #btn-save）
      let p = this.parentNode; while (p && p.tagName !== 'FORM') p = p.parentNode;
      if (p) p.dispatchEvent(makeEvent('submit', { target: p }));
    }
    // <a> 的下载记录：同时识别 setAttribute('download') 与 property 赋值（a.download）
    if (this.tagName === 'A') {
      const href = this.attributes.href || this.href || '';
      const download = this.attributes.download !== undefined ? this.attributes.download : (this.download || '');
      this.ownerDocument._downloads.push({ href, download });
      this.ownerDocument._aClicks.push({ href, download, id: this.id || '', downloadAttr: !!this.attributes.download, downloadProp: this.download || '' });
    }
  }
  focus() { this.focused = true; this.ownerDocument.activeElement = this; }
  blur() { this.focused = false; }
  reset() {
    const walk = (el) => {
      for (const c of el.children) {
        if (c.tagName === 'INPUT' || c.tagName === 'TEXTAREA') {
          c._value = c.attributes.value !== undefined ? c.attributes.value : '';
          c._valueSet = false;
        }
        walk(c);
      }
    };
    walk(this);
  }
  scrollIntoView() { this.scrollIntoViewCalls++; }
  getBoundingClientRect() {
    const w = this.attributes.width ? Number(this.attributes.width) : 800;
    const h = this.attributes.height ? Number(this.attributes.height) : 500;
    return { left: 0, top: 0, right: w, bottom: h, width: w, height: h, x: 0, y: 0 };
  }
  get clientWidth() { return this._clientWidth !== undefined ? this._clientWidth : (Number(this.attributes.width) || 800); }
  set clientWidth(v) { this._clientWidth = Number(v) || 800; }
  get clientHeight() { return this._clientHeight !== undefined ? this._clientHeight : (Number(this.attributes.height) || 500); }
  set clientHeight(v) { this._clientHeight = Number(v) || 500; }
  get elements() {
    // 仅用于 <form>：按 name/id 返回其后代控件（最小实现：数组 + 具名下标的代理）
    if (this._elementsProxy) return this._elementsProxy;
    const all = [];
    const walk = (el) => { for (const c of el.children) { all.push(c); walk(c); } };
    walk(this);
    const byName = (k) => all.find(c => c.getAttribute('name') === k || (c.id && c.id === k)) || null;
    const proxy = new Proxy({}, {
      get: (t, k) => (typeof k === 'string' ? byName(k) : undefined),
      has: (t, k) => all.some(c => c.getAttribute('name') === k || (c.id && c.id === k)),
      ownKeys: () => all.map(c => c.getAttribute('name') || c.id).filter(Boolean),
      getOwnPropertyDescriptor: () => ({ configurable: true, enumerable: true }),
    });
    this._elementsProxy = proxy;
    return proxy;
  }

  _matchesSimple(sel) {
    sel = sel.trim();
    if (!sel) return false;
    // 支持 #id、.class、tag、[attr]、[attr="v"]、:not(...) 及组合
    let rest = sel;
    const tagM = rest.match(/^[a-zA-Z][a-zA-Z0-9-]*/);
    if (tagM) { if (this.tagName !== tagM[0].toUpperCase()) return false; rest = rest.slice(tagM[0].length); }
    while (rest.length) {
      if (rest[0] === '#') {
        const m = rest.match(/^#([\w-]+)/); if (!m) return false;
        if (this.id !== m[1]) return false; rest = rest.slice(m[0].length);
      } else if (rest[0] === '.') {
        const m = rest.match(/^\.([\w-]+)/); if (!m) return false;
        if (!this.classList.contains(m[1])) return false; rest = rest.slice(m[0].length);
      } else if (rest[0] === '[') {
        const m = rest.match(/^\[([\w-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]"']*)))?\]/); if (!m) return false;
        const name = m[1], want = m[2] !== undefined ? m[2] : (m[3] !== undefined ? m[3] : m[4]);
        if (want === undefined) { if (!this.hasAttribute(name)) return false; }
        else if (this.getAttribute(name) !== want) return false;
        rest = rest.slice(m[0].length);
      } else if (rest.startsWith(':not(')) {
        let depth = 0, i = 4, inner = '';
        for (; i < rest.length; i++) {
          if (rest[i] === '(') depth++;
          else if (rest[i] === ')') { if (depth === 0) { inner = rest.slice(5, i); rest = rest.slice(i + 1); break; } depth--; }
        }
        if (!inner) return false;
        if (this._matchesSimple(inner)) return false;
      } else if (rest[0] === ':') {
        // 忽略伪类（:hover 等）
        const m = rest.match(/^:[\w-]+(?:\([^)]*\))?/); if (!m) return false; rest = rest.slice(m[0].length);
      } else return false;
    }
    return true;
  }
  _matches(sel) {
    // 支持逗号分隔、后代(空格)、子代(>) 组合
    return sel.split(',').some(part => {
      const tokens = part.trim().replace(/\s*>\s*/g, ' > ').split(/\s+/).filter(Boolean);
      let idx = tokens.length - 1;
      if (!this._matchesSimple(tokens[idx])) return false;
      idx--;
      let node = this;
      while (idx >= 0) {
        if (tokens[idx] === '>') {
          idx--; node = node.parentNode;
          if (!node || !node._matchesSimple(tokens[idx])) return false;
          idx--;
        } else {
          let p = node.parentNode, found = false;
          while (p) { if (p._matchesSimple(tokens[idx])) { found = true; node = p; break; } p = p.parentNode; }
          if (!found) return false;
          idx--;
        }
      }
      return true;
    });
  }
  _walk(out) { for (const c of this.children) { out.push(c); c._walk(out); } return out; }
  _all() { return this._walk([]); }
  querySelectorAll(sel) {
    const scoped = sel.trim().startsWith('>') ? sel.trim().slice(1).trim() : sel.trim();
    return this._all().filter(el => el._matches(scoped));
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) {
    let n = this;
    while (n) { if (n._matchesSimple && n._matchesSimple(sel)) return n; n = n.parentNode; }
    return null;
  }
  contains(other) {
    let n = other; while (n) { if (n === this) return true; n = n.parentNode; } return false;
  }
}

const VOID_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr']);

function decodeEntities(s) {
  return s.replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, '\u00a0').replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16))).replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(parseInt(d, 10)));
}

// 极简 HTML 解析器：仅覆盖交付物中出现的结构（标签/属性/文本/注释/script/style 原文）
export function parseHTMLInto(html, root, doc) {
  let i = 0;
  const n = html.length;
  let stack = [root];
  const top = () => stack[stack.length - 1];
  while (i < n) {
    if (html.startsWith('<!--', i)) { const e = html.indexOf('-->', i + 4); i = e < 0 ? n : e + 3; continue; }
    if (html.startsWith('<!', i)) { const e = html.indexOf('>', i); i = e < 0 ? n : e + 1; continue; }
    if (html[i] === '<') {
      if (html[i + 1] === '/') {
        const e = html.indexOf('>', i); const name = html.slice(i + 2, e).trim().toLowerCase();
        i = e < 0 ? n : e + 1;
        // 弹出到匹配的标签
        for (let k = stack.length - 1; k > 0; k--) {
          if (stack[k].tagName.toLowerCase() === name) { stack = stack.slice(0, k); break; }
        }
        continue;
      }
      const m = html.slice(i).match(/^<([a-zA-Z][a-zA-Z0-9-]*)((?:\s+[^<>]*?)?)(\/?)>/);
      if (!m) { // 非法 <，当文本
        const t = html.slice(i, i + 1);
        top()._sinkText(t); i += 1; continue;
      }
      const tag = m[1]; const attrStr = m[2] || ''; const selfClose = m[3] === '/' || VOID_TAGS.has(tag.toLowerCase());
      const el = new Element(tag, doc);
      const re = /([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
      let am;
      while ((am = re.exec(attrStr))) {
        el.setAttribute(am[1], am[2] !== undefined ? am[2] : (am[3] !== undefined ? am[3] : (am[4] !== undefined ? am[4] : '')));
      }
      top().appendChild(el);
      i += m[0].length;
      if (tag.toLowerCase() === 'script' || tag.toLowerCase() === 'style') {
        const close = html.toLowerCase().indexOf('</' + tag.toLowerCase(), i);
        const body = html.slice(i, close < 0 ? n : close);
        el._raw = body; el._text = body;
        i = close < 0 ? n : html.indexOf('>', close) + 1;
        // script/style 内容不解析为子节点
      } else if (!selfClose) {
        stack.push(el);
      }
      continue;
    }
    const next = html.indexOf('<', i);
    const raw = html.slice(i, next < 0 ? n : next);
    const t = decodeEntities(raw);
    if (t.trim()) top()._sinkText(t);
    i = next < 0 ? n : next;
  }
  return root;
}

export function makeEvent(type, props = {}) {
  const ev = { type, bubbles: true, defaultPrevented: false, ...props };
  ev.stopPropagation = () => { ev.propagationStopped = true; };
  ev.preventDefault = () => { ev.defaultPrevented = true; };
  return ev;
}

// 记录型 Canvas 2D 上下文：记录每次调用的方法与关键参数，供断言"整笔重绘/无局部擦除"
export function makeCanvasContext(canvas) {
  const ops = [];
  const state = { fillStyle: '#000', strokeStyle: '#000', lineWidth: 1, lineCap: 'butt', lineJoin: 'miter', transform: [1, 0, 0, 1, 0, 0] };
  const ctx = {
    _ops: ops,
    _canvas: canvas,
    get fillStyle() { return state.fillStyle; }, set fillStyle(v) { state.fillStyle = v; ops.push({ op: 'setFillStyle', v }); },
    get strokeStyle() { return state.strokeStyle; }, set strokeStyle(v) { state.strokeStyle = v; ops.push({ op: 'setStrokeStyle', v }); },
    get lineWidth() { return state.lineWidth; }, set lineWidth(v) { state.lineWidth = v; ops.push({ op: 'setLineWidth', v }); },
    get lineCap() { return state.lineCap; }, set lineCap(v) { state.lineCap = v; },
    get lineJoin() { return state.lineJoin; }, set lineJoin(v) { state.lineJoin = v; },
    setTransform(a, b, c, d, e, f) { state.transform = [a, b, c, d, e, f]; ops.push({ op: 'setTransform', a, b, c, d, e, f }); },
    save() { ops.push({ op: 'save' }); },
    restore() { ops.push({ op: 'restore' }); },
    clearRect(x, y, w, h) { ops.push({ op: 'clearRect', x, y, w, h }); },
    fillRect(x, y, w, h) { ops.push({ op: 'fillRect', x, y, w, h, fillStyle: state.fillStyle }); },
    strokeRect(x, y, w, h) { ops.push({ op: 'strokeRect', x, y, w, h }); },
    beginPath() { ops.push({ op: 'beginPath', _path: [] }); },
    moveTo(x, y) { const p = ops.filter(o => o.op === 'beginPath').pop(); if (p) p._path.push({ t: 'M', x, y }); ops.push({ op: 'moveTo', x, y }); },
    lineTo(x, y) { const p = ops.filter(o => o.op === 'beginPath').pop(); if (p) p._path.push({ t: 'L', x, y }); ops.push({ op: 'lineTo', x, y }); },
    arc(x, y, r, s, e) { const p = ops.filter(o => o.op === 'beginPath').pop(); if (p) p._path.push({ t: 'A', x, y, r }); ops.push({ op: 'arc', x, y, r }); },
    closePath() { ops.push({ op: 'closePath' }); },
    stroke() { ops.push({ op: 'stroke', strokeStyle: state.strokeStyle, path: (ops.filter(o => o.op === 'beginPath').pop() || { _path: [] })._path.slice() }); },
    fill() { ops.push({ op: 'fill', fillStyle: state.fillStyle, path: (ops.filter(o => o.op === 'beginPath').pop() || { _path: [] })._path.slice() }); },
    fillText(t, x, y) { ops.push({ op: 'fillText', t, x, y }); },
    measureText(t) { return { width: String(t).length * 8 }; },
    drawImage() { ops.push({ op: 'drawImage' }); },
    translate() {}, rotate() {}, scale() {},
    // 以下为非 2D 方法（canvas.getContext('webgl') 的调用若落到此处，返回 undefined）
  };
  return ctx;
}

export class Document {
  constructor() {
    this.readyState = 'complete';
    this.documentElement = null;
    this.activeElement = null;
    this.events = Object.create(null);
    this._downloads = [];
    this._aClicks = [];
    this.body = null;
    this.head = null;
  }
  createElement(tag) { return new Element(tag, this); }
  getElementById(id) { return this._all().find(el => el.id === id) || null; }
  querySelector(sel) { return this._all().find(el => el._matches(sel)) || null; }
  querySelectorAll(sel) { return this._all().filter(el => el._matches(sel)); }
  _all() { return this.documentElement ? this.documentElement._all() : []; }
  addEventListener(type, fn) { (this.events[type] || (this.events[type] = [])).push(fn); }
  removeEventListener(type, fn) { if (this.events[type]) this.events[type] = this.events[type].filter(f => f !== fn); }
  dispatchEvent(ev) {
    ev.target = ev.target || this.documentElement || null;
    ev.defaultPrevented = false;
    ev.propagationStopped = false;
    ev.stopPropagation = () => { ev.propagationStopped = true; };
    ev.preventDefault = () => { ev.defaultPrevented = true; };
    const fns = this.events[ev.type];
    if (fns) for (const fn of fns.slice()) fn.call(this, ev);
    return !ev.defaultPrevented;
  }
}

export function makeLocalStorage(initial = {}) {
  const store = new Map(Object.entries(initial));
  const api = {
    _store: store,
    getItem(k) { return store.has(k) ? store.get(k) : null; },
    setItem(k, v) { store.set(k, String(v)); },
    removeItem(k) { store.delete(k); },
    clear() { store.clear(); },
    key(i) { return [...store.keys()][i] ?? null; },
    get length() { return store.size; },
    _dump() { return Object.fromEntries(store.entries()); },
  };
  return api;
}

export function makeThrowingLocalStorage() {
  const err = (m) => { const e = new Error(m || 'SecurityError: localStorage disabled'); e.name = 'SecurityError'; return e; };
  return {
    _store: new Map(),
    getItem() { throw err(); },
    setItem() { throw err(); },
    removeItem() { throw err(); },
    clear() { throw err(); },
    key() { throw err(); },
    get length() { throw err(); },
  };
}

// 把 HTML 文件载入：解析 DOM，抽出内联 <script>，在 vm 上下文里执行，返回上下文与文档。
export function loadPage(htmlPath, opts = {}) {
  const html = fs.readFileSync(htmlPath, 'utf8');
  const doc = new Document();
  const root = new Element('html', doc);
  doc.documentElement = root;
  parseHTMLInto(html, root, doc);
  doc.body = root.querySelector('body') || root;
  doc.head = root.querySelector('head') || root;
  const scripts = root.querySelectorAll('script').filter(s => !s.getAttribute('src') && s._raw !== undefined);
  const errors = [];
  const winEvents = Object.create(null);
  const timers = [];
  const consoleStub = {
    log: (...a) => { consoleStub._log.push(a.map(String).join(' ')); },
    warn: (...a) => { consoleStub._log.push('WARN ' + a.map(String).join(' ')); },
    error: (...a) => { consoleStub._log.push('ERROR ' + a.map(String).join(' ')); consoleStub._errors.push(a.map(String).join(' ')); },
    _log: [], _errors: [],
  };
  // 画布工厂
  const canvasCtxs = new WeakMap();
  const makeCanvas = (el) => {
    el.getContext = (type) => {
      if (type === '2d') {
        if (!canvasCtxs.has(el)) canvasCtxs.set(el, makeCanvasContext(el));
        return canvasCtxs.get(el);
      }
      // WebGL 等：本仿真不支持（测试"无 WebGL"降级）；返回 null 由实现自行降级
      if (opts.webglStub) { if (!canvasCtxs.has(el)) canvasCtxs.set(el, opts.webglStub(el)); return canvasCtxs.get(el); }
      return null;
    };
    el.toDataURL = (type, quality) => {
      el._toDataURLCalls = (el._toDataURLCalls || 0) + 1;
      el._toDataURLArgs = (el._toDataURLArgs || []).concat([[type, quality]]);
      return 'data:' + (type || 'image/png') + ';base64,VEVTVA==';
    };
    el.width = 800; el.height = 500;
    el.clientWidth = 800; el.clientHeight = 500;
    return el;
  };
  // 给所有已存在的 canvas 挂方法（脚本运行时也会用 getElementById 取得）
  root._all().forEach(el => { if (el.tagName === 'CANVAS') makeCanvas(el); });

  const localStorage = opts.localStorage || makeLocalStorage(opts.storage || {});
  const win = {
    document: doc,
    localStorage,
    location: { href: 'file:///' + htmlPath.replace(/\\/g, '/'), protocol: 'file:', pathname: htmlPath },
    navigator: { userAgent: 'dsh-test-dom-sim', platform: 'Win32' },
    devicePixelRatio: opts.dpr || 1,
    innerWidth: 1280, innerHeight: 800,
    console: consoleStub,
    setTimeout: (fn, ms) => { const id = timers.length; timers.push({ fn, ms, id, cleared: false }); return id; },
    clearTimeout: (id) => { if (timers[id]) timers[id].cleared = true; },
    setInterval: () => 0, clearInterval: () => {},
    requestAnimationFrame: (cb) => { const id = timers.length; timers.push({ fn: () => cb(16), ms: 16, id, cleared: false, raf: true }); return id; },
    cancelAnimationFrame: (id) => { if (timers[id]) timers[id].cleared = true; },
    addEventListener(type, fn) { (winEvents[type] || (winEvents[type] = [])).push(fn); },
    removeEventListener(type, fn) { if (winEvents[type]) winEvents[type] = winEvents[type].filter(f => f !== fn); },
    dispatchEvent(ev) {
      ev.target = ev.target || win;
      ev.preventDefault = ev.preventDefault || (() => { ev.defaultPrevented = true; });
      ev.stopPropagation = ev.stopPropagation || (() => {});
      const fns = winEvents[ev.type];
      if (fns) for (const fn of fns.slice()) fn.call(win, ev);
      return true;
    },
    Event: function Event(type, o) { return makeEvent(type, o); },
    CustomEvent: function CustomEvent(type, o) { return makeEvent(type, o); },
    Blob: class Blob { constructor(parts, o) { this.parts = parts; this.type = o && o.type; } },
    URL: { createObjectURL: (b) => { win._blobs = (win._blobs || []); win._blobs.push(b); return 'blob:test/' + win._blobs.length; }, revokeObjectURL: () => {} },
    CSS: { escape: (s) => String(s).replace(/([^\w-])/g, '\\$1') },
    isNaN, isFinite, parseFloat, parseInt, JSON, Math, Date, Array, Object, String, Number, Boolean, RegExp, Error, TypeError, RangeError,
    Float32Array, Uint8Array, Uint16Array, Uint32Array, Int32Array, ArrayBuffer, DataView, Map, Set, Promise, Symbol,
    setTimeout0: null,
    _timers: timers,
    _errors: errors,
    _console: consoleStub,
    _document: doc,
  };
  win.window = win;
  win.self = win;
  win.globalThis = win;
  const a = root._all().find(el => el.tagName === 'A');
  // 文档级 getElementById 返回的元素需在脚本执行前已经挂好 canvas 方法（上面已 done）
  const sandbox = win;
  const ctx = vm.createContext(sandbox);
  const runScripts = () => {
    for (const s of scripts) {
      try {
        vm.runInContext(s._raw, ctx, { filename: path.basename(htmlPath) + '#inline-script', timeout: 15000 });
      } catch (e) {
        errors.push(String(e && e.stack || e));
      }
    }
  };
  runScripts();
  // readyState='complete' 时实现一般直接 init；若实现订阅了 DOMContentLoaded 且 readyState 为 'loading'，不走这条路（我们用 complete）
  return { win, ctx, doc, scripts, errors, consoleStub, timers: ctx._timers, html, htmlPath, canvasCtxs, flushTimers: (maxRounds = 50) => { for (let r = 0; r < maxRounds; r++) { const due = timers.filter(t => !t.cleared && !t._ran); if (!due.length) break; for (const t of due) { t._ran = true; try { t.fn(); } catch (e) { errors.push('timer:' + String(e && e.stack || e)); } } } }, fireWindowResize: () => { win.dispatchEvent(makeEvent('resize', { bubbles: false })); }, fireLoad: () => { win.dispatchEvent(makeEvent('load', { bubbles: false })); } };
}

// 读取 HTML 中的内联脚本与 CSS（用于 L1 静态检查）
export function readStatic(htmlPath) {
  const html = fs.readFileSync(htmlPath, 'utf8');
  const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)].map(m => ({ attrs: m[1], src: (m[1].match(/\bsrc\s*=\s*["']?([^"'\s>]+)/i) || [])[1] || null, body: m[2] }));
  const links = [...html.matchAll(/<link\b([^>]*)>/gi)].map(m => m[1]);
  const imgs = [...html.matchAll(/<img\b([^>]*)>/gi)].map(m => m[1]);
  return { html, scripts, links, imgs };
}

// 一个极简断言/结果收集器：每条用例记录 pass/fail/skip + 说明，最后统一输出并落盘。
export function createRunner(taskId, outDir) {
  const results = [];
  const logs = [];
  const log = (s) => { logs.push(String(s)); console.log(String(s)); };
  const record = (id, ac, name, ok, detail) => {
    results.push({ id, ac, name, status: ok === 'skip' ? 'skipped' : (ok ? 'passed' : 'failed'), detail: detail || '' });
    log(`[${ok === 'skip' ? 'SKIP' : (ok ? 'PASS' : 'FAIL')}] ${id} (${ac}) ${name}${detail ? ' — ' + detail : ''}`);
    return ok;
  };
  const run = async (id, ac, name, fn) => {
    try {
      const r = await fn();
      if (r === 'skip') return record(id, ac, name, 'skip', '');
      if (Array.isArray(r)) return record(id, ac, name, r[0], r[1]);
      return record(id, ac, name, !!r, '');
    } catch (e) {
      return record(id, ac, name, false, 'EXCEPTION: ' + (e && e.stack || e));
    }
  };
  const finish = () => {
    const total = results.length;
    const passed = results.filter(r => r.status === 'passed').length;
    const failed = results.filter(r => r.status === 'failed').length;
    const skipped = results.filter(r => r.status === 'skipped').length;
    const summary = { taskId, total, passed, failed, skipped, results, generatedAt: new Date().toISOString() };
    const lines = [`==== ${taskId} 测试结果（DOM 仿真 / 静态；非真实浏览器）====`, `合计 ${total}：PASS ${passed} / FAIL ${failed} / SKIP ${skipped}`];
    results.forEach(r => lines.push(`${r.status === 'passed' ? 'PASS' : r.status === 'failed' ? 'FAIL' : 'SKIP'}  ${r.id}  ${r.ac}  ${r.name}${r.detail ? '  | ' + r.detail : ''}`));
    lines.push(` SUMMARY: total=${total} pass=${passed} fail=${failed} skip=${skipped}`);
    const text = lines.join('\n') + '\n';
    if (outDir) {
      fs.mkdirSync(path.join(outDir, '证据'), { recursive: true });
      fs.writeFileSync(path.join(outDir, '证据', `${taskId}_run-output.txt`), logs.join('\n') + '\n', 'utf8');
      fs.writeFileSync(path.join(outDir, '证据', `${taskId}_results.json`), JSON.stringify(summary, null, 2), 'utf8');
      fs.writeFileSync(path.join(outDir, '证据', `${taskId}_summary.txt`), text, 'utf8');
    }
    console.log(text);
    return summary;
  };
  return { run, record, log, finish, results, logs };
}

// 本文件位于 <OpenHarmony>/20261215/项目实训_工作流/05_测试/_tools/dom_sim.mjs
// 向上 3 级：_tools → 05_测试 → 项目实训_工作流 即工作流根目录
// 实际探测结果：_tools 向上 2 级 = 项目实训_工作流（即工作流根目录）
// （_tools → 05_测试 → 项目实训_工作流）
const _here = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(_here, '..', '..');
export function projectPath(...parts) { return path.join(ROOT, ...parts); }
