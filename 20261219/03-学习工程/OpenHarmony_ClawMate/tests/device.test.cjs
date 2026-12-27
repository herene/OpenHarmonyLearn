const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');
const view = loader()('platform/DeviceView');

test('0-1000 normalized coordinates map to physical pixels at both edges', () => {
  assert.equal(view.normalizedToPixel(0, 800), 0);
  assert.equal(view.normalizedToPixel(500, 800), 400);
  assert.equal(view.normalizedToPixel(1000, 800), 799);
  assert.equal(view.normalizedToPixel(1000, 1280), 1279);
  assert.throws(() => view.normalizedToPixel(1001, 800));
  assert.throws(() => view.normalizedToPixel(500, 1));
});

const jpeg = new Uint8Array([
  0xff, 0xd8,
  0xff, 0xe0, 0x00, 0x04, 0x00, 0x00,
  0xff, 0xc0, 0x00, 0x11, 0x08, 0x05, 0x00, 0x03, 0x20, 0x03, 0x01, 0x11, 0x00,
  0x02, 0x11, 0x01, 0x03, 0x11, 0x01,
  0xff, 0xd9
]);

test('image dimensions require real JPEG SOF and PNG IHDR bytes', () => {
  assert.deepEqual(view.readImageDimensions(jpeg), { mime: 'image/jpeg', width: 800, height: 1280 });
  const png = new Uint8Array(24);
  png.set([137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82], 0);
  png.set([0, 0, 1, 144, 0, 0, 0, 64], 16);
  assert.deepEqual(view.readImageDimensions(png), { mime: 'image/png', width: 400, height: 64 });
  assert.throws(() => view.readImageDimensions(new Uint8Array([1, 2, 3, 4])));
  assert.throws(() => view.readImageDimensions(new Uint8Array([0xff, 0xd8, 0xff, 0xd9])));
});

function layout() {
  return { attributes: {}, children: [
    { attributes: { focused: 'false', bundleName: 'com.ohos.sceneboard', type: 'root', bounds: '[0,0][800,1280]' }, children: [
      { attributes: { focused: 'false', visible: 'true', enabled: 'true', type: 'Button', clickable: 'true', text: '状态栏', bounds: '[0,0][800,80]' } }
    ] },
    { attributes: { focused: 'true', bundleName: 'com.ohos.note', type: 'root', bounds: '[0,80][800,1200]' }, children: [
      { attributes: { visible: 'true', enabled: 'true', type: 'Text', clickable: 'true', text: '备忘录', bounds: '[24,104][240,160]' } },
      { attributes: { visible: 'true', enabled: 'true', type: 'TextInput', clickable: 'false', text: '', hint: '搜索', bounds: '[300,104][776,180]' } },
      { attributes: { visible: 'true', enabled: 'false', type: 'Button', clickable: 'true', text: '禁用', bounds: '[20,200][200,260]' } },
      { attributes: { visible: 'true', enabled: 'true', type: 'Button', clickable: 'false', text: '静态文本', bounds: '[20,300][200,360]' } }
    ] }
  ] };
}

test('screen targets only use focused app controls fully visible in the screenshot', () => {
  const targets = view.screenTargets(layout(), 800, 1280);
  assert.equal(targets.length, 2);
  assert.equal(targets[0].label, '备忘录');
  assert.ok(Math.abs(targets[0].x - 132 / 799 * 1000) < 0.001);
  assert.ok(Math.abs(targets[0].y - 132 / 1279 * 1000) < 0.001);
  assert.equal(targets[1].label, '搜索');
});

test('screen text excludes launcher, invisible and offscreen nodes and deduplicates', () => {
  const tree = layout();
  tree.children[1].children[0].attributes.text = '备忘录';
  tree.children[1].children[1].attributes.hint = '';
  tree.children[1].children[1].attributes.text = '备忘录';
  tree.children[1].children[2].attributes.visible = 'false';
  tree.children[1].children[2].attributes.text = '隐藏项';
  tree.children[1].children[2].attributes.type = 'Text';
  tree.children[1].children[2].attributes.clickable = 'true';
  tree.children[1].children[2].attributes.enabled = 'false';
  tree.children[1].children.push({ attributes: { visible: 'true', type: 'Text', text: '屏幕外', bounds: '[900,10][1000,50]' } });
  const text = view.screenText(tree, 800, 1280);
  assert.match(text, /备忘录/);
  assert.doesNotMatch(text, /状态栏|隐藏项|屏幕外|禁用/);
  assert.equal(text.split('备忘录').length - 1, 1);
});

test('clickable Web editor exposes a usable body target without leaking resource: text', () => {
  const tree = { attributes: {}, children: [
    { attributes: { focused: 'true', bundleName: 'com.ohos.note' }, children: [
      { attributes: { visible: 'true', enabled: 'true', type: 'Web', clickable: 'true', text: 'resource:/RAWFILE/editor.html', bounds: '[36,238][764,1200]' } }
    ] }
  ] };
  const targets = view.screenTargets(tree, 800, 1280);
  assert.equal(targets.length, 1);
  assert.equal(targets[0].label, '网页/正文区域');
  assert.ok(Math.abs(targets[0].x - 400 / 799 * 1000) < 0.001);
});
