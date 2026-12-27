/*
 * 极简 DOM 桩（零依赖，仅用 Node 内置 vm/fs），用于在无浏览器环境下跑各 HTML 的核心交互逻辑。
 * 支持：元素树、innerHTML 解析、textContent、classList、dataset、closest/querySelector(All)、
 *       addEventListener/dispatchEvent（冒泡）、getBoundingClientRect、localStorage、canvas 2D 桩。
 * 用法：见 run_interaction.js
 */
'use strict';

const VOID_TAGS = new Set(['meta', 'link', 'br', 'hr', 'img', 'input', 'source', 'area', 'base', 'col', 'embed', 'param', 'track', 'wbr', '!doctype', '!DOCTYPE']);

class Event {
  constructor(type, init) {
    this.type = type;
    this.bubbles = init && init.bubbles !== undefined ? init.bubbles : true;
    this.cancelable = init && init.cancelable !== undefined ? init.cancelable : true;
    this.defaultPrevented = false;
    this.target = null;
    this.currentTarget = null;
    this._stopped = false;
    Object.assign(this, init || {});
  }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this._stopped = true; }
}

class ClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set((this.el._attrs.class || '').split(/\s+/).filter(Boolean)); }
  _write(s) { this.el._attrs.class = Array.from(s).join(' '); }
  add(...c) { const s = this._set(); c.forEach(x => x && s.add(x)); this._write(s); }
  remove(...c) { const s = this._set(); c.forEach(x => s.delete(x)); this._write(s); }
  contains(c) { return this._set().has(c); }
  toggle(c, force) {
    const s = this._set();
    let on;
    if (force === undefined) { on = !s.has(c); } else { on = !!force; }
    if (on) s.add(c); else s.delete(c);
    this._write(s);
    return on;
  }
}

function camel(name) {
  return name.replace(/-([a-z])/g, (_, c) => c.toUpperCase());
}
function kebab(name) {
  return name.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());
}

class Node {
  constructor() { this.childNodes = []; this.parentNode = null; }
}

class TextNode extends Node {
  constructor(text) { super(); this.nodeType = 3; this._text = text; }
  get textContent() { return this._text; }
  set textContent(v) { this._text = String(v); }
}

class Element extends Node {
  constructor(tag, doc) {
    super();
    this.nodeType = 1;
    this.tagName = String(tag).toUpperCase();
    this.tagLower = String(tag).toLowerCase();
    this.ownerDocument = doc;
    this._attrs = {};
    this._listeners = {};
    this.style = {};
    this.classList = new ClassList(this);
    this._value = '';
    this.disabled = false;
    this._scrollIntoViewCalls = 0;
  }
  get id() { return this._attrs.id || ''; }
  set id(v) { this._attrs.id = String(v); }
  get className() { return this._attrs.class || ''; }
  set className(v) { this._attrs.class = String(v); }
  get value() {
    if (this._value !== '') return this._value;
    if (this._attrs.value !== undefined) return this._attrs.value;
    if (this.tagLower === 'textarea') return this.textContent;
    if (this.tagLower === 'select') return '';
    return '';
  }
  set value(v) { this._value = String(v); }
  get name() { return this._attrs.name || ''; }
  get href() { return this._attrs.href || ''; }
  set href(v) { this._attrs.href = String(v); }
  get download() { return this._attrs.download || ''; }
  set download(v) { this._attrs.download = String(v); }
  get checked() { return this._attrs.checked === 'checked' || this._attrs.checked === ''; }
  setAttribute(k, v) {
    this._attrs[k] = String(v);
    if (k === 'disabled') this.disabled = true;
  }
  getAttribute(k) { return this._attrs[k] === undefined ? null : this._attrs[k]; }
  hasAttribute(k) { return this._attrs[k] !== undefined; }
  removeAttribute(k) { delete this._attrs[k]; if (k === 'disabled') this.disabled = false; }
  get dataset() {
    const out = {};
    for (const k of Object.keys(this._attrs)) {
      if (k.startsWith('data-')) out[camel(k.slice(5))] = this._attrs[k];
    }
    return out;
  }
  appendChild(child) {
    if (child.parentNode) child.parentNode.removeChild(child);
    child.parentNode = this;
    this.childNodes.push(child);
    return child;
  }
  removeChild(child) {
    const i = this.childNodes.indexOf(child);
    if (i >= 0) { this.childNodes.splice(i, 1); child.parentNode = null; }
    return child;
  }
  get children() { return this.childNodes.filter(c => c.nodeType === 1); }
  get firstChild() { return this.childNodes[0] || null; }
  get textContent() {
    let s = '';
    for (const c of this.childNodes) s += c.textContent || '';
    return s;
  }
  set textContent(v) {
    this.childNodes = [];
    this.appendChild(new TextNode(String(v)));
  }
  get innerHTML() { return this._innerHTML || ''; }
  set innerHTML(html) {
    this._innerHTML = String(html);
    this.childNodes = [];
    const frag = parseFragment(String(html), this.ownerDocument);
    for (const c of frag.slice()) this.appendChild(c);
  }
  get innerText() { return this.textContent; }
  insertAdjacentHTML(pos, html) {
    const frag = parseFragment(String(html), this.ownerDocument);
    if (pos === 'beforeend') frag.forEach(c => this.appendChild(c));
    else if (pos === 'afterbegin') frag.reverse().forEach(c => this.childNodes.unshift(c) && (c.parentNode = this));
    else throw new Error('insertAdjacentHTML position not supported: ' + pos);
  }
  addEventListener(type, fn) {
    (this._listeners[type] = this._listeners[type] || []).push(fn);
  }
  removeEventListener(type, fn) {
    const a = this._listeners[type];
    if (a) { const i = a.indexOf(fn); if (i >= 0) a.splice(i, 1); }
  }
  dispatchEvent(ev) {
    ev.target = ev.target || this;
    const doc = this.ownerDocument;
    // 冒泡链：target -> 祖先 -> document -> window（去重，每节点只触发一次）
    const order = [];
    const seen = new Set();
    const add = (n) => { if (n && !seen.has(n)) { seen.add(n); order.push(n); } };
    let node = this;
    while (node) { add(node); node = node.parentNode; }
    if (doc) add(doc);
    if (doc && doc._win) add(doc._win);
    for (const n of order) {
      if (ev._stopped) break;
      ev.currentTarget = n;
      const list = (n._listeners && n._listeners[ev.type]) ? n._listeners[ev.type].slice() : [];
      for (const fn of list) {
        if (ev._stopped) break;
        try { fn.call(n, ev); } catch (e) { if (doc) doc._recordError(e); else throw e; }
      }
      if (!ev.bubbles) break;
    }
    return !ev.defaultPrevented;
  }

  click() {
    this.dispatchEvent(new Event('click', { bubbles: true }));
  }
  focus() {}
  blur() {}
  scrollIntoView() { this._scrollIntoViewCalls++; }
  getBoundingClientRect() {
    return { left: 0, top: 0, width: 800, height: 500, right: 800, bottom: 500, x: 0, y: 0 };
  }
  get clientWidth() { return 800; }
  get clientHeight() { return 500; }
  get offsetWidth() { return 800; }
  get offsetHeight() { return 500; }
  _ensure2d() {
    if (this._ctx2d) return this._ctx2d;
    const calls = [];
    const stub = {
      calls,
      lastStrokeStyle: null, lastFillStyle: null, lineWidth: 1,
      setTransform(...a) { calls.push(['setTransform', ...a]); },
      clearRect(...a) { calls.push(['clearRect', ...a]); },
      fillRect(...a) { calls.push(['fillRect', ...a]); },
      save() { calls.push(['save']); }, restore() { calls.push(['restore']); },
      beginPath() { calls.push(['beginPath']); },
      moveTo(x, y) { calls.push(['moveTo', x, y]); },
      lineTo(x, y) { calls.push(['lineTo', x, y]); },
      arc(...a) { calls.push(['arc', ...a]); },
      fill() { calls.push(['fill']); },
      stroke() { calls.push(['stroke', this.strokeStyle]); },
      closePath() { calls.push(['closePath']); },
    };
    const self = this;
    Object.defineProperty(stub, 'strokeStyle', {
      get() { return this._stroke || ''; },
      set(v) { this._stroke = v; self._lastStroke = v; calls.push(['strokeStyle', v]); },
    });
    Object.defineProperty(stub, 'fillStyle', {
      get() { return this._fill || ''; },
      set(v) { this._fill = v; calls.push(['fillStyle', v]); },
    });
    stub.stroke = function () { calls.push(['stroke', self._lastStroke]); };
    this._ctx2d = stub;
    return stub;
  }
  getContext(kind) {
    if (String(kind).toLowerCase().indexOf('webgl') >= 0) return null;   // 模拟无 WebGL 环境
    return this._ensure2d();
  }
  toDataURL(type) { this._toDataURLCalls = (this._toDataURLCalls || 0) + 1; return 'data:' + (type || 'image/png') + ';base64,STUB'; }
  matches(sel) { return matchSelector(this, sel); }
  closest(sel) {
    let n = this;
    while (n && n.nodeType === 1) {
      if (matchSelector(n, sel)) return n;
      n = n.parentNode;
    }
    return null;
  }
  querySelector(sel) {
    for (const c of this._descendants()) if (matchSelector(c, sel)) return c;
    return null;
  }
  querySelectorAll(sel) {
    return this._descendants().filter(c => matchSelector(c, sel));
  }
  _descendants() {
    const out = [];
    const walk = (n) => {
      for (const c of n.childNodes) {
        if (c.nodeType === 1) { out.push(c); walk(c); }
      }
    };
    walk(this);
    return out;
  }
  get elements() {
    const fr = this.querySelector('form') || this;
    return buildFormElements(fr);
  }
  reset() {
    // 让子控件值回到 HTML 初始值
    for (const c of this._descendants()) {
      if (c.tagLower === 'input') {
        if (c._attrs.type === 'hidden' || c._attrs.type === 'text' || c._attrs.type === 'number' || c._attrs.type === 'search') {
          c.value = c._attrs.value !== undefined ? c._attrs.value : '';
        }
      }
      if (c.tagLower === 'textarea') { c._value = ''; c.childNodes = []; }
    }
  }
  scrollTo() {}
  setSelectionRange() {}
}

class FormElements {
  constructor(form) {
    Object.defineProperty(this, '_form', { value: form, enumerable: false });
  }
  _controls() {
    return this._form._descendants().filter(c => (c.tagLower === 'input' || c.tagLower === 'textarea' || c.tagLower === 'select') && c.name);
  }
  namedItem(name) { return this._controls().find(c => c.name === name) || null; }
  item(i) { return this._controls()[i] || null; }
}

function buildFormElements(form) {
  const fe = new FormElements(form);
  return new Proxy(fe, {
    get(t, prop) {
      if (prop in t) return t[prop];
      if (typeof prop === 'string' && /^[A-Za-z_][\w-]*$/.test(prop)) {
        return t.namedItem(prop);
      }
      return undefined;
    },
    ownKeys(t) { return t._controls().map(c => c.name); },
    getOwnPropertyDescriptor(t, prop) {
      const n = typeof prop === 'string' ? t.namedItem(prop) : null;
      if (n) return { configurable: true, enumerable: true, value: n };
      return undefined;
    },
  });
}

// ---------------- HTML 解析（足够应付作品集里的静态 HTML） ----------------
function parseFragment(html, doc) {
  const root = new FragmentRoot();
  const stack = [root];
  const re = /<!--[\s\S]*?-->|<\/([A-Za-z][\w:-]*)\s*>|<\s*([A-Za-z][\w:-]*)((?:\s+[^\s"'>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+)/g;
  let m;
  let lastIndex = 0;
  while ((m = re.exec(html))) {
    const text = html.slice(lastIndex, m.index);
    lastIndex = re.lastIndex;
    if (text) appendText(stack, text, doc);
    if (m[0].startsWith('<!--')) continue;
    if (m[1]) {
      // close tag
      const tag = m[1].toLowerCase();
      for (let i = stack.length - 1; i >= 1; i--) {
        if (stack[i].tagLower === tag) { stack.length = i; break; }
      }
      continue;
    }
    if (m[2]) {
      const tag = m[2].toLowerCase();
      const el = new Element(tag, doc);
      parseAttrs(m[3] || '', el);
      const parent = stack[stack.length - 1];
      attach(parent, el, doc);
      const selfClose = !!m[4] || VOID_TAGS.has(tag);
      if (!selfClose) stack.push(el);
      continue;
    }
    if (m[5]) appendText(stack, m[5], doc);
  }
  return root.childNodes;
}

class FragmentRoot {
  constructor() { this.childNodes = []; this.parentNode = null; }
  appendChild(child) { child.parentNode = this; this.childNodes.push(child); return child; }
  removeChild(child) { const i = this.childNodes.indexOf(child); if (i >= 0) { this.childNodes.splice(i, 1); child.parentNode = null; } return child; }
}

function appendText(stack, text, doc) {
  text = text.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ');
  if (!text) return;
  const parent = stack[stack.length - 1];
  if (parent.childNodes && parent.appendChild) parent.appendChild(new TextNode(text));
  else parent.childNodes.push(new TextNode(text));
}
function attach(parent, el, doc) {
  if (parent.appendChild) parent.appendChild(el);
  else { el.parentNode = parent; parent.childNodes.push(el); }
}

function parseAttrs(s, el) {
  const re = /([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
  let m;
  while ((m = re.exec(s))) {
    const k = m[1];
    const v = m[2] !== undefined ? m[2] : (m[3] !== undefined ? m[3] : (m[4] !== undefined ? m[4] : ''));
    el._attrs[k] = v;
    if (k === 'disabled') el.disabled = true;
    if (k === 'value') el._value = v;
  }
}

// ---------------- 选择器匹配（支持 tag / #id / .class / [attr] / [attr="v"] / 组合） ----------------
function splitTopLevel(sel) {
  const parts = [];
  let cur = '';
  let depth = 0;
  for (const ch of sel) {
    if (ch === '[') depth++;
    if (ch === ']') depth--;
    if (/\s/.test(ch) && depth === 0) { if (cur) { parts.push(cur); cur = ''; } continue; }
    cur += ch;
  }
  if (cur) parts.push(cur);
  return parts;
}
function matchSimple(el, part) {
  // part like tag#id.cls[a="b"]:pseudo
  let s = part;
  // strip pseudo
  const pidx = s.search(/:(?!:)/);
  if (pidx >= 0) s = s.slice(0, pidx);
  if (!s || s === '*') return true;
  const tokens = s.match(/^[A-Za-z][\w-]*|#[^.#\[\]\s]+|\.[^.#\[\]\s]+|\[[^\]]+\]/g) || [];
  if (tokens.join('') !== s && tokens.length === 0) return false;
  for (const t of tokens) {
    if (t.startsWith('#')) { if (el.id !== t.slice(1)) return false; }
    else if (t.startsWith('.')) { if (!el.classList.contains(t.slice(1))) return false; }
    else if (t.startsWith('[')) {
      const inner = t.slice(1, -1);
      const eq = inner.indexOf('=');
      if (eq < 0) { if (!el.hasAttribute(inner)) return false; }
      else {
        const k = inner.slice(0, eq).trim();
        let v = inner.slice(eq + 1).trim();
        if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) v = v.slice(1, -1);
        if (el.getAttribute(k) !== v) return false;
      }
    } else { if (el.tagLower !== t.toLowerCase()) return false; }
  }
  return true;
}
function matchSelector(el, selector) {
  // 支持逗号分隔的并列选择器，以及后代组合（空格）
  const alternatives = selector.split(',').map(s => s.trim()).filter(Boolean);
  for (const alt of alternatives) {
    const parts = splitTopLevel(alt);
    if (parts.length === 0) continue;
    if (!matchSimple(el, parts[parts.length - 1])) continue;
    let node = el.parentNode;
    let i = parts.length - 2;
    let ok = true;
    while (i >= 0 && node && node.nodeType === 1) {
      if (matchSimple(node, parts[i])) i--;
      node = node.parentNode;
    }
    if (i < 0) ok = true; else ok = false;
    if (ok) {
      // 处理直接子代 '>'：简单起见不支持（作品选择器未使用）
      if (alt.includes('>')) continue;
      return true;
    }
  }
  return false;
}

// ---------------- Document / Window ----------------
class Document {
  constructor() {
    this.readyState = 'complete';
    this._listeners = {};
    this._errors = [];
    this.documentElement = null;
    this.body = null;
    this.head = null;
    this._created = [];
  }
  _recordError(e) { this._errors.push(e); }
  createElement(tag) {
    const el = new Element(tag, this);
    this._created.push(el);
    return el;
  }
  createTextNode(t) { return new TextNode(t); }
  getElementById(id) {
    const all = (this.documentElement ? this.documentElement._descendants() : []);
    return all.find(e => e.id === id) || null;
  }
  querySelector(sel) {
    const all = (this.documentElement ? [this.documentElement].concat(this.documentElement._descendants()) : []);
    return all.find(e => matchSelector(e, sel)) || null;
  }
  querySelectorAll(sel) {
    const all = (this.documentElement ? [this.documentElement].concat(this.documentElement._descendants()) : []);
    return all.filter(e => matchSelector(e, sel));
  }
  addEventListener(type, fn) { (this._listeners[type] = this._listeners[type] || []).push(fn); }
  removeEventListener(type, fn) { const a = this._listeners[type]; if (a) { const i = a.indexOf(fn); if (i >= 0) a.splice(i, 1); } }
  dispatchEvent(ev) {
    ev.target = ev.target || this;
    ev.currentTarget = this;
    const list = (this._listeners[ev.type] || []).slice();
    for (const fn of list) {
      try { fn.call(this, ev); } catch (e) { this._errors.push(e); }
    }
    return !ev.defaultPrevented;
  }
  _bubbleToWindow(ev) {
    if (this._win && !ev._stopped) {
      const list = ((this._win._listeners && this._win._listeners[ev.type]) || []).slice();
      const self = this._win;
      for (const fn of list) {
        try { fn.call(self, ev); } catch (e) { this._errors.push(e); }
        if (ev._stopped) break;
      }
    }
  }
  get activeElement() { return null; }
}

function createStorage() {
  const map = new Map();
  return {
    _map: map,
    getItem(k) { return map.has(k) ? map.get(k) : null; },
    setItem(k, v) { map.set(String(k), String(v)); },
    removeItem(k) { map.delete(k); },
    clear() { map.clear(); },
    keys() { return Array.from(map.keys()); },
  };
}

/**
 * 从 HTML 源码创建环境：解析、挂 document/window 到 vm 上下文，执行内联 <script>。
 * 返回 { ctx, document, window, errors }
 */
function createEnv(html, opts) {
  const options = opts || {};
  const vm = require('vm');
  // 去掉 script 与 style 内容，只保留 body 结构给解析器
  const bodyMatch = html.match(/<html[\s\S]*<\/html>/i) || [html];
  let shell = html;
  const scripts = [];
  shell = shell.replace(/<script([^>]*)>([\s\S]*?)<\/script>/gi, (m, attrs, code) => {
    scripts.push({ attrs: attrs, code: code });
    return '';
  });
  shell = shell.replace(/<style[\s\S]*?<\/style>/gi, '');
  shell = shell.replace(/<head[\s\S]*?<\/head>/i, '');
  // 解析 body：先把源码里的 <html>...<body> 外壳去掉，避免出现嵌套 html（重复冒泡链）
  shell = shell.replace(/<!DOCTYPE[^>]*>/i, '').replace(/<\/?html[^>]*>/gi, '');
  const doc = new Document();
  doc.documentElement = new Element('html', doc);
  const parsed = parseFragment(shell, doc);
  for (const c of parsed.slice()) doc.documentElement.appendChild(c);
  doc.documentElement._descendants().forEach(e => {
    if (e.tagLower === 'body') doc.body = e;
    if (e.tagLower === 'head') doc.head = e;
  });
  if (!doc.body) { doc.body = new Element('body', doc); doc.documentElement.appendChild(doc.body); }

  const window = {
    document: doc,
    _listeners: {},
    addEventListener(type, fn) { (window._listeners[type] = window._listeners[type] || []).push(fn); },
    removeEventListener(type, fn) { const a = window._listeners[type]; if (a) { const i = a.indexOf(fn); if (i >= 0) a.splice(i, 1); } },
    dispatchEvent(ev) {
      ev.target = ev.target || window;
      ev.currentTarget = window;
      const list = (window._listeners[ev.type] || []).slice();
      for (const fn of list) {
        try { fn.call(window, ev); } catch (e) { doc._errors.push(e); }
      }
      return !ev.defaultPrevented;
    },
    devicePixelRatio: options.dpr || 1,
    innerWidth: 1280, innerHeight: 800,
    requestAnimationFrame(cb) { return setTimeout(() => cb(Date.now()), 0); },
    cancelAnimationFrame(id) { clearTimeout(id); },
    setTimeout, clearTimeout, setInterval, clearInterval,
    localStorage: options.storage || createStorage(),
    location: { href: 'file:///index.html', protocol: 'file:' },
    navigator: { userAgent: 'node-dom-stub' },
    CSS: undefined,
    URL: { createObjectURL: () => 'blob:stub', revokeObjectURL: () => {} },
    Blob: class Blob { constructor(parts, o) { this.parts = parts; this.type = o && o.type; } },
    MouseEvent: Event,
    KeyboardEvent: Event,
    WheelEvent: Event,
    Event: Event,
    getComputedStyle() { return {}; },
    alert() {}, console: { log() {}, warn() {}, error() {} },
  };
  window.window = window;
  window.self = window;
  window.globalThis = window;
  doc._win = window;
  // 关键：window 上不能有 parentNode（否则 dispatchEvent 冒泡链会把 window 再 push 一次，
  // 导致 window 上的 mousemove 监听被调用两次）。真实浏览器 window 属于 Window，不是 Element。
  delete window.parentNode;

  // 需要在执行前可用的全局对象
  const context = vm.createContext(window);
  // 注意：window 对象本身作为全局上下文；不要再 context.window = window（vm 会把 context 包装成 Proxy，
  // 并把上下文对象的 getter/window 属性展开成访问器，访问 context.window 会经过 getter 包装 —— 这里保持简单：
  // window 已有 window===window 的自引用属性，document 也在 window 上，无需额外赋值）。

  // 注入注册表（记录 dispatchEvent 的 target 顺序）
  for (const s of scripts) {
    try {
      vm.runInContext(s.code, context, { filename: 'inline-script.js' });
    } catch (e) {
      doc._errors.push(e);
    }
  }
  // DOMContentLoaded + load（若脚本到加载完才注册会错过，这里补一次）
  try { doc.dispatchEvent(new Event('DOMContentLoaded', { bubbles: false })); } catch (e) { doc._errors.push(e); }
  try { window.dispatchEvent(new Event('load', { bubbles: false })); } catch (e) { doc._errors.push(e); }

  return { ctx: context, document: doc, window, errors: doc._errors, scripts };
}

module.exports = {
  createEnv, Event, createStorage, Document, Element, parseFragment, matchSelector,
  makeEvent: (type, init) => new Event(type, init),
};
