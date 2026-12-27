import { ScreenTarget } from '../core/Types';

export interface ImageDimensions {
  mime: string;
  width: number;
  height: number;
}

interface LayoutAttributes {
  focused?: string;
  bundleName?: string;
  visible?: string;
  enabled?: string;
  clickable?: string;
  type?: string;
  text?: string;
  hint?: string;
  bounds?: string;
}

export interface LayoutNode {
  attributes?: LayoutAttributes;
  children?: LayoutNode[];
}

interface Bounds {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export function normalizedToPixel(value: number, extent: number): number {
  if (!Number.isFinite(value) || value < 0 || value > 1000 || !Number.isInteger(extent) || extent < 2) {
    throw new Error('坐标或屏幕尺寸无效。');
  }
  return Math.min(extent - 1, Math.round(value / 1000 * (extent - 1)));
}

function visible(attributes: LayoutAttributes): boolean {
  return attributes.visible !== 'false' && attributes.enabled !== 'false';
}

function readIntegers(value: string): number[] {
  let numbers: number[] = [];
  let current = 0;
  let sign = 1;
  let reading = false;
  for (let i = 0; i < value.length; i++) {
    let code = value.charCodeAt(i);
    if (code === 45) {
      sign = -1;
    } else if (code >= 48 && code <= 57) {
      current = current * 10 + code - 48;
      reading = true;
    } else if (reading) {
      numbers.push(sign * current);
      current = 0;
      sign = 1;
      reading = false;
    }
  }
  if (reading) { numbers.push(sign * current); }
  return numbers;
}

function readBounds(value: string | undefined): Bounds | null {
  if (value === undefined || !value.startsWith('[')) { return null; }
  let numbers = readIntegers(value);
  if (numbers.length !== 4) { return null; }
  return { left: numbers[0], top: numbers[1], right: numbers[2], bottom: numbers[3] };
}

function labelFor(node: LayoutNode): string {
  let attributes = node.attributes;
  if (attributes === undefined || !visible(attributes)) { return ''; }
  let own = (attributes.text || attributes.hint || '').trim();
  if (own.startsWith('resource:') || own.startsWith('file:')) { own = ''; }
  if (own) { return own; }
  let pieces: string[] = [];
  let children = node.children || [];
  for (let child of children) {
    let value = labelFor(child);
    if (value) { pieces.push(value); }
  }
  return pieces.join(' ');
}

function focusedRoots(tree: LayoutNode): LayoutNode[] {
  let roots: LayoutNode[] = [];
  let children = tree.children || [];
  for (let root of children) {
    let attributes = root.attributes;
    if (attributes !== undefined && attributes.focused === 'true' && attributes.bundleName !== 'com.ohos.sceneboard') {
      roots.push(root);
    }
  }
  return roots;
}

function visitTargets(node: LayoutNode, targets: ScreenTarget[], width: number, height: number): void {
  let attributes = node.attributes;
  if (targets.length >= 60 || attributes === undefined || !visible(attributes)) { return; }
  let fields = ['TextInput', 'TextArea', 'SearchField', 'input', 'textfield', 'searchbox'];
  let controls = ['Button', 'Text', 'Image', 'button', 'link', 'a', 'Web'];
  let kind = attributes.type || '';
  let isField = fields.indexOf(kind) >= 0;
  let isControl = controls.indexOf(kind) >= 0 && attributes.clickable === 'true';
  if (isField || isControl) {
    let bounds = readBounds(attributes.bounds);
    if (bounds !== null && 0 <= bounds.left && bounds.left < bounds.right && bounds.right <= width &&
      0 <= bounds.top && bounds.top < bounds.bottom && bounds.bottom <= height) {
      let label = labelFor(node).substring(0, 160);
      if (kind === 'Web' && !label) { label = '网页/正文区域'; }
      targets.push({
        id: 't' + targets.length,
        label: label,
        x: Math.floor((bounds.left + bounds.right) / 2) / (width - 1) * 1000,
        y: Math.floor((bounds.top + bounds.bottom) / 2) / (height - 1) * 1000
      });
      return;
    }
  }
  let children = node.children || [];
  for (let child of children) { visitTargets(child, targets, width, height); }
}

export function screenTargets(tree: LayoutNode, width: number, height: number): ScreenTarget[] {
  let targets: ScreenTarget[] = [];
  if (width <= 1 || height <= 1) { return targets; }
  let roots = focusedRoots(tree);
  for (let root of roots) { visitTargets(root, targets, width, height); }
  return targets;
}

function visitText(node: LayoutNode, lines: string[], width: number, height: number, used: number): number {
  let attributes = node.attributes;
  if (used >= 6000 || attributes === undefined || attributes.visible === 'false') { return used; }
  let text = (attributes.text || '').trim();
  let bounds = readBounds(attributes.bounds);
  if (text && lines.indexOf(text) < 0 && bounds !== null &&
    Math.max(bounds.left, 0) < Math.min(bounds.right, width) &&
    Math.max(bounds.top, 0) < Math.min(bounds.bottom, height)) {
    let value = text.substring(0, Math.min(1000, 6000 - used));
    lines.push(value);
    used += value.length;
  }
  let children = node.children || [];
  let next = used;
  for (let child of children) { next = visitText(child, lines, width, height, next); }
  return next;
}

export function screenText(tree: LayoutNode, width: number, height: number): string {
  let lines: string[] = [];
  let used = 0;
  let roots = focusedRoots(tree);
  for (let root of roots) { used = visitText(root, lines, width, height, used); }
  return lines.join('\n');
}

function readBigEndian(bytes: Uint8Array, offset: number): number {
  return bytes[offset] * 256 + bytes[offset + 1];
}

export function readImageDimensions(data: Uint8Array): ImageDimensions {
  if (data.length >= 24 && data[0] === 137 && data[1] === 80 && data[2] === 78 && data[3] === 71 &&
    data[4] === 13 && data[5] === 10 && data[6] === 26 && data[7] === 10) {
    let width = data[16] * 16777216 + data[17] * 65536 + data[18] * 256 + data[19];
    let height = data[20] * 16777216 + data[21] * 65536 + data[22] * 256 + data[23];
    if (width < 1 || height < 1 || width > 16384 || height > 16384) { throw new Error('截图 PNG 尺寸无效。'); }
    return { mime: 'image/png', width: width, height: height };
  }
  if (data.length < 4 || data[0] !== 255 || data[1] !== 216) {
    throw new Error('截屏没有生成受支持的 JPEG 或 PNG。');
  }
  let offset = 2;
  while (offset + 4 <= data.length) {
    if (data[offset] !== 255) { offset++; continue; }
    let marker = data[offset + 1];
    offset += 2;
    if (marker === 216 || marker === 217 || (marker >= 208 && marker <= 215)) { continue; }
    if (offset + 2 > data.length) { break; }
    let length = readBigEndian(data, offset);
    if (length < 2 || offset + length > data.length) { throw new Error('截图 JPEG 帧长度无效。'); }
    if (marker === 192 || marker === 193 || marker === 194) {
      if (length < 7) { throw new Error('截图 JPEG 尺寸帧无效。'); }
      let height = readBigEndian(data, offset + 3);
      let width = readBigEndian(data, offset + 5);
      if (width < 1 || height < 1 || width > 16384 || height > 16384) { throw new Error('截图 JPEG 尺寸无效。'); }
      return { mime: 'image/jpeg', width: width, height: height };
    }
    offset += length;
  }
  throw new Error('截图 JPEG 中找不到尺寸信息。');
}
