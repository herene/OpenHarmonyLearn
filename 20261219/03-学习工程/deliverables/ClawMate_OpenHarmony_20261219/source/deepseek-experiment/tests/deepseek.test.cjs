const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');

function harness() {
  const requests = [];
  const load = loader({
    'core/TeacherDefaults': {
      DEFAULT_MODEL_URL: 'https://qwen.example', DEFAULT_MODEL_NAME: 'test-qwen-model', DEFAULT_MODEL_KEY: 'test-key'
    },
    'platform/HttpJson': {
      requestJson: async (url, body, scope, token, attempts, onDiagnostic) => {
        requests.push({ url, body: JSON.parse(body), token, attempts, hasDiagnostic: typeof onDiagnostic === 'function' });
        return { choices: [{ message: { content: '{"ok":true}' } }] };
      }
    }
  });
  const defaults = load('core/Types').defaultSettings();
  return { requests, defaults, load };
}

function visionBody() {
  return {
    model: 'deepseek-flash', temperature: 0, max_tokens: 100,
    messages: [{ role: 'user', content: [
      { type: 'text', text: '看截图选择动作，只返回 JSON' },
      { type: 'image_url', image_url: { url: 'data:image/jpeg;base64,AAAA' } }
    ] }]
  };
}

test('DeepSeek official vision request disables thinking and uses JSON mode without Qwen parameters', async () => {
  const h = harness();
  const settings = {
    ...h.defaults, modelUrl: 'https://api.deepseek.com/chat/completions', model: 'deepseek-flash', modelKey: 'test-deepseek-key'
  };
  const body = visionBody();
  body.chat_template_kwargs = { enable_thinking: true };
  const diagnostics = [];
  const reply = await h.load('core/ModelService').complete(settings, body, h.load('core/RunScope').RunScope ? new (h.load('core/RunScope').RunScope)() : {},
    line => diagnostics.push(line), true);
  assert.equal(reply, '{"ok":true}');
  assert.equal(h.requests.length, 1);
  const req = h.requests[0];
  assert.equal(req.url, 'https://api.deepseek.com/chat/completions');
  assert.equal(req.token, 'test-deepseek-key');
  assert.equal(req.attempts, 2);
  assert.equal(req.hasDiagnostic, true);
  assert.equal(req.body.model, 'deepseek-flash');
  assert.deepEqual(req.body.thinking, { type: 'disabled' });
  assert.deepEqual(req.body.response_format, { type: 'json_object' });
  assert.equal(req.body.chat_template_kwargs, undefined);
  assert.equal(Object.hasOwn(req.body, 'chat_template_kwargs'), false);
  assert.equal(req.body.messages[0].content[1].type, 'image_url');
  assert.equal(req.body.messages[0].content[1].image_url.url, 'data:image/jpeg;base64,AAAA');
  assert.equal(h.load('core/ModelService').isDeepSeekOfficial(settings), true);
});

test('DeepSeek non-structured document answer disables thinking but does not force JSON output', async () => {
  const h = harness();
  const settings = { ...h.defaults, modelUrl: 'https://api.deepseek.com', model: 'deepseek-flash' };
  const body = visionBody();
  await h.load('core/ModelService').complete(settings, body, new (h.load('core/RunScope').RunScope)());
  const req = h.requests[0];
  assert.equal(req.url, 'https://api.deepseek.com/chat/completions');
  assert.deepEqual(req.body.thinking, { type: 'disabled' });
  assert.equal(req.body.response_format, undefined);
  assert.equal(req.body.chat_template_kwargs, undefined);
});

test('Qwen and generic providers keep legacy request shape and never get DeepSeek-only fields', async () => {
  const h = harness();
  const qwen = { ...h.defaults };
  const body = visionBody();
  body.model = qwen.model;
  await h.load('core/ModelService').complete(qwen, body, new (h.load('core/RunScope').RunScope)(), undefined, true);
  assert.deepEqual(h.requests[0].body.chat_template_kwargs, { enable_thinking: false });
  assert.equal(h.requests[0].body.thinking, undefined);
  assert.equal(h.requests[0].body.response_format, undefined);
  assert.equal(h.load('core/ModelService').isDeepSeekOfficial(qwen), false);

  const generic = { ...qwen, model: 'other-model' };
  const genericBody = visionBody();
  genericBody.model = 'other-model';
  genericBody.thinking = { type: 'disabled' };
  await h.load('core/ModelService').complete(generic, genericBody, new (h.load('core/RunScope').RunScope)(), undefined, true);
  assert.equal(h.requests[1].body.thinking, undefined);
  assert.equal(h.requests[1].body.response_format, undefined);
  assert.equal(h.requests[1].body.chat_template_kwargs, undefined);
});

test('DeepSeek-like model on another URL is not treated as official DeepSeek', async () => {
  const h = harness();
  const settings = { ...h.defaults, modelUrl: 'https://proxy.example/chat/completions', model: 'deepseek-flash' };
  assert.equal(h.load('core/ModelService').isDeepSeekOfficial(settings), false);
});

test('structuredModel asks complete for structured JSON mode and reports timing via optional report', async () => {
  const calls = [];
  let report;
  const load = loader({ 'core/ModelService': { complete: async (settings, body, scope, diag, structured) => {
    calls.push({ structured, hasDiag: typeof diag === 'function' });
    if (typeof diag === 'function') diag('模型请求超时，进行第 2 次尝试（共 2 次上限）。');
    return '{"ok":true}';
  } } });
  const out = await load('core/StructuredModel').structuredModel({}, { messages: [] },
    new (load('core/RunScope').RunScope)(), text => JSON.parse(text),
    { log() {}, phase() {}, report: line => { report = line; } });
  assert.deepEqual(out, { ok: true });
  assert.equal(calls[0].structured, true);
  assert.match(report, /模型响应耗时：\d+ ms/);
});
