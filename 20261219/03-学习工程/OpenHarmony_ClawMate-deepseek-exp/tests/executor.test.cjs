const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');

const jpeg = Uint8Array.from([
  0xff, 0xd8, 0xff, 0xe0, 0x00, 0x04, 0x00, 0x00,
  0xff, 0xc0, 0x00, 0x11, 0x08, 0x05, 0x00, 0x03, 0x20, 0x03, 0x01, 0x11, 0x00,
  0x02, 0x11, 0x01, 0x03, 0x11, 0x01, 0xff, 0xd9
]);
const layout = { attributes: {}, children: [
  { attributes: { focused: 'true', bundleName: 'com.ohos.note' }, children: [
    { attributes: { visible: 'true', enabled: 'true', type: 'TextInput', clickable: 'false', hint: '标题', text: '', bounds: '[24,100][776,180]' } },
    { attributes: { visible: 'true', enabled: 'true', type: 'Button', clickable: 'true', text: '保存', bounds: '[600,1100][760,1180]' } }
  ] }
] };

function makeEnv() {
  const calls = [];
  const created = [];
  const pastes = [];
  let clipboard = '';
  let deferred = false;
  let rejectPending = null;
  class FakeClient {
    constructor(options) { this.options = options; this.cancelled = 0; this.closed = 0; this.lastImage = ''; created.push(this); }
    async shell(command) {
      calls.push(command);
      if (command === 'id') return { ok: true, output: 'uid=0(root) gid=0(root)', exitCode: 0, exitCodeKnown: true };
      if (command.startsWith('command -v aa')) return { ok: true, output: '/bin/aa\n/bin/bm', exitCode: 0, exitCodeKnown: true };
      if (command.includes("'bm' 'dump'") && command.includes('com.ohos.note')) return { ok: true, output: '{ "mainAbility": "MainAbility" }', exitCode: 0, exitCodeKnown: true };
      if (command.includes("'bm' 'dump'") && command.includes('ohos.samples.distributedcalc')) return { ok: true, output: '{ "mainAbility": "MainAbility" }', exitCode: 0, exitCodeKnown: true };
      if (command.includes("'bm' 'dump'")) return { ok: false, output: 'not installed', exitCode: 1, exitCodeKnown: true };
      if (command.includes("'snapshot_display'")) {
        const m = /'(\/data\/local\/tmp\/[^']+\.jpeg)'/.exec(command);
        this.lastImage = m ? m[1] : '';
        return { ok: true, output: 'success: snapshot display', exitCode: 0, exitCodeKnown: true };
      }
      if (command.includes("'uitest' 'dumpLayout'")) return { ok: true, output: 'DumpLayout saved', exitCode: 0, exitCodeKnown: true };
      if (command.startsWith("'base64'")) {
        if (command.includes('.json')) return { ok: true, output: Buffer.from(JSON.stringify(layout)).toString('base64') + '\n', exitCode: 0, exitCodeKnown: true };
        return { ok: true, output: Buffer.from(jpeg).toString('base64') + '\n', exitCode: 0, exitCodeKnown: true };
      }
      if (command.includes("'aa' 'start'")) return { ok: true, output: 'start ability successfully.', exitCode: 0, exitCodeKnown: true };
      if (command.includes("'rm' '-f'")) return { ok: true, output: '', exitCode: 0, exitCodeKnown: true };
      const uiInput = command.includes("'uitest' 'uiInput'") || command.startsWith('uitest uiInput ');
      if (uiInput && deferred) {
        deferred = false;
        return await new Promise((resolve, reject) => { rejectPending = reject; });
      }
      if (uiInput) return { ok: true, output: 'No Error', exitCode: 0, exitCodeKnown: true };
      return { ok: false, output: 'unexpected fake command', exitCode: 1, exitCodeKnown: true };
    }
    async cancel() { this.cancelled++; if (rejectPending) { const r = rejectPending; rejectPending = null; r(new Error('cancelled')); } }
    async close() { this.closed++; }
  }
  const mocks = {
    '@kit.BasicServicesKit': { pasteboard: {
      MIMETYPE_TEXT_PLAIN: 'text/plain',
      createData: (mime, value) => ({ value }),
      getSystemPasteboard: () => ({
        setData: async (data) => { clipboard = data.value; pastes.push(data.value); },
        clearData: async () => { clipboard = ''; }
      })
    } },
    '@kit.ImageKit': { image: {} },
    '@kit.ArkTS': { util: {
      Base64Helper: class {
        encodeToStringSync(bytes) { return Buffer.from(bytes).toString('base64'); }
        decodeSync(text) { return new Uint8Array(Buffer.from(text, 'base64')); }
      },
      TextDecoder: class {
        static create() { return new this(); }
        decodeToString(bytes) { return Buffer.from(bytes).toString('utf8'); }
      }
    } },
    'platform/hdc': { createHdcSelfHdcClient: (options) => new FakeClient(options) }
  };
  const load = loader(mocks);
  const Exec = load('platform/OpenHarmonySelfHdcExecutor').OpenHarmonySelfHdcExecutor;
  const RunScope = load('core/RunScope').RunScope;
  const executor = new Exec({ bridgeUrl: '127.0.0.1:8710' });
  return { executor, created, calls, pastes, RunScope, getClipboard: () => clipboard, deferNext: () => { deferred = true; } };
}

test('Self-HDC open discovers only installed allowlisted apps from bm metadata', async () => {
  const env = makeEnv();
  const caps = await env.executor.open(new env.RunScope(10000));
  assert.equal(caps.screenshot, true);
  assert.equal(caps.actions, true);
  assert.deepEqual(caps.apps.map(a => a.bundle), ['com.ohos.note', 'ohos.samples.distributedcalc']);
  assert.equal(caps.apps[0].ability, 'MainAbility');
  assert.deepEqual(env.created[0].options, { host: '127.0.0.1', port: 8710, connectTimeoutMs: 4000, handshakeTimeoutMs: 6000, commandTimeoutMs: 30000 });
});

test('screenshot decodes real dimensions and maps measured target centers to physical pixels', async () => {
  const env = makeEnv();
  await env.executor.open(new env.RunScope(10000));
  const screen = await env.executor.screenshot(new env.RunScope(10000));
  assert.equal(screen.mime, 'image/jpeg');
  assert.equal(screen.width, 800);
  assert.equal(screen.height, 1280);
  assert.deepEqual(screen.targets.map(t => t.label), ['标题', '保存']);
  const save = screen.targets.find(t => t.label === '保存');
  const receipt = await env.executor.execute({ action: 'click', target: save.id }, new env.RunScope(10000));
  assert.match(receipt, /680,1140/);
  assert.ok(env.calls.includes("'uitest' 'uiInput' 'click' '680' '1140'"));
  assert.ok(env.calls.some(c => c.includes("'rm' '-f'") && c.includes('.jpeg') && c.includes('.json')));
});

test('input uses clipboard paste for Unicode and only submits when asked', async () => {
  const env = makeEnv();
  await env.executor.open(new env.RunScope(10000));
  const text = "今天完成了手机 Agent 实验：'$HOME' 与换行\n第二行";
  const receipt = await env.executor.execute({ action: 'input', text, replace: true, submit: false }, new env.RunScope(10000));
  assert.match(receipt, /input 已提交/);
  assert.deepEqual(env.pastes, [text]);
  assert.equal(env.getClipboard(), text, 'clipboard stays available for the asynchronous paste');
  const ui = env.calls.filter(c => c.includes('uitest uiInput'));
  assert.ok(ui.includes('uitest uiInput keyEvent 2072 2017'));
  assert.ok(ui.includes('uitest uiInput keyEvent 2055'));
  assert.ok(ui.includes('uitest uiInput keyEvent 2072 2038'));
  assert.ok(!ui.includes('uitest uiInput keyEvent 2054'));
  assert.ok(!env.calls.some(c => c.includes(text)), 'input text must not enter shell command lines');
});

test('unknown app and out-of-directory app are rejected before any start command', async () => {
  const env = makeEnv();
  await env.executor.open(new env.RunScope(10000));
  await assert.rejects(env.executor.startApp('outside.app', new env.RunScope(10000)), /已核实安装/);
  assert.ok(!env.calls.some(c => c.includes("'aa' 'start'")));
});

test('cancelling during a device shell call rejects as RunStopped and cancels HDC', async () => {
  const env = makeEnv();
  const scope = new env.RunScope(10000);
  await env.executor.open(scope);
  await env.executor.screenshot(scope);
  env.deferNext();
  const pending = env.executor.execute({ action: 'click', x: 500, y: 500 }, scope);
  await new Promise(resolve => setImmediate(resolve));
  scope.stop();
  await assert.rejects(pending, error => error.status === 'cancelled');
  assert.ok(env.created[0].cancelled >= 1);
});

test('returnHost uses an independent short-lived connection and closes it', async () => {
  const env = makeEnv();
  await env.executor.open(new env.RunScope(10000));
  await env.executor.returnHost();
  assert.equal(env.created.length, 2);
  assert.equal(env.created[1].options.commandTimeoutMs, 8000);
  assert.ok(env.calls.some(c => c.includes("'aa' 'start' '-b' 'com.clawmate.ohstarter' '-a' 'EntryAbility'")));
  assert.equal(env.created[1].closed, 1);
});
