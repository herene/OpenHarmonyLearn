const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');
const local = loader()('core/LocalInference');

test('local prompt is the Qwen3 chat template with an empty think block', () => {
  assert.equal(local.buildLocalPrompt('What is 2 + 2?'),
    '<|im_start|>user\nWhat is 2 + 2?<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n');
});

test('local model is the default and local input is bounded for the 2048 context', () => {
  const types = loader()('core/Types');
  assert.equal(types.defaultSettings().localModel, true);
  assert.equal(local.LOCAL_MODEL_DIR, '/data/local/tmp/llama_model');
  assert.equal(local.LOCAL_MODEL_FILE, 'Qwen3-0.6B-Q8_0.gguf');
  assert.equal(local.LOCAL_THREADS, 2);
  assert.equal(local.LOCAL_BATCH_THREADS, 2);
  local.validateLocalInput('x'.repeat(local.LOCAL_MAX_INPUT_CHARS));
  assert.throws(() => local.validateLocalInput('x'.repeat(local.LOCAL_MAX_INPUT_CHARS + 1)), /输入过长/);
  assert.throws(() => local.validateLocalInput('   '), /不能为空/);
  assert.throws(() => local.validateLocalInput('a\0b'), /空字符/);
});

test('text attachments are appended to the local question; images are rejected in the service path', () => {
  const text = local.makeLocalQuestion(' 请总结 ', [
    { kind: 'text', name: 'a.txt', text: '正文\n第二行' },
    { kind: 'image', name: 'p.png', text: '' }
  ]);
  assert.equal(text, '请总结\n\n[资料 a.txt]\n正文\n第二行');
  assert.equal(local.makeLocalQuestion('问题', []), '问题');
});

test('parseLocalOutput trims llama-completion stdout and strips only the EOS marker', () => {
  assert.equal(local.parseLocalOutput('\n\n2 + 2 = 4. [end of text]\n\n\n'), '2 + 2 = 4.');
  assert.equal(local.parseLocalOutput('line1\r\nline2\r\n'), 'line1\nline2');
  assert.equal(local.parseLocalOutput('没有结束标记的回答'), '没有结束标记的回答');
  assert.throws(() => local.parseLocalOutput(' \n [end of text] \n '), /没有返回内容/);
});

test('temporary prompt names and base64 payloads are validated before entering a shell command', () => {
  assert.equal(local.buildLocalTempPath('123_456'), '/data/local/tmp/clawmate_prompt_123_456.txt');
  assert.throws(() => local.buildLocalTempPath('../x'), /临时文件名无效/);
  assert.equal(local.validateBase64('5L2g5aW9\n'), '5L2g5aW9');
  assert.throws(() => local.validateBase64('5L2g;touch /tmp/x'), /编码无效/);
});
