const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');
const dsh = loader()('core/DshProtocol');

test('DSH base URL/authority normalization rejects unsafe URLs', () => {
  assert.equal(dsh.normalizeDshBaseUrl('  http://10.88.100.104:3080/  '), 'http://10.88.100.104:3080');
  assert.deepEqual(dsh.parseDshAuthority('http://10.88.100.104:3080'), { host: '10.88.100.104', port: 3080, authority: '10.88.100.104:3080' });
  assert.deepEqual(dsh.parseDshAuthority('http://127.0.0.1:3080'), { host: '127.0.0.1', port: 3080, authority: '127.0.0.1:3080' });
  assert.throws(() => dsh.normalizeDshBaseUrl('http://x:3080/?token=secret'));
  assert.throws(() => dsh.normalizeDshBaseUrl('file:///tmp/x'));
});

test('DSH connect response cookie is extracted by name=v2.value without attributes', () => {
  assert.equal(dsh.extractDshCookie('dsh-auth-abc_DEF-123=v2.eyJmb28iOjF9.sig_ABC-9; Max-Age=2592000; Path=/; HttpOnly'),
    'dsh-auth-abc_DEF-123=v2.eyJmb28iOjF9.sig_ABC-9');
  assert.equal(dsh.extractDshCookie('other=x, dsh-auth-hash=v2.abc.def; Path=/'),
    'dsh-auth-hash=v2.abc.def');
  assert.throws(() => dsh.extractDshCookie('other=value; Path=/'));
  assert.throws(() => dsh.extractDshCookie(''));
});

test('assistant final text uses newest non-interrupted text block and ignores reasoning/tool', () => {
  const records = [
    { type: 'event', event: { type: 'assistant/message', seq: 21, data: { message: { content: [{ type: 'text', text: 'DSH_OK' }, { type: 'reasoning', text: 'secret' }] } } } },
    { type: 'event', event: { type: 'assistant/message', seq: 15, data: { message: { content: [{ type: 'tool-call', name: 'read' }] } } } },
    { type: 'event', event: { type: 'assistant/message', seq: 10, data: { message: { content: [{ type: 'text', text: 'older' }] } } } }
  ];
  assert.equal(dsh.extractAssistantText(records), 'DSH_OK');
  assert.equal(dsh.extractAssistantText([{ type: 'event', event: { type: 'assistant/message', data: { message: { interrupted: true, content: [{ type: 'text', text: 'partial' }] } } } }]), '');
  assert.equal(dsh.extractAssistantText([]), '');
});

test('turn/end after baseline determines completed/error/aborted rather than HTTP acceptance', () => {
  const records = [
    { type: 'event', event: { type: 'turn/end', seq: 5, data: { reason: { kind: 'error', error: { message: 'old error' } } } } },
    { type: 'event', event: { type: 'turn/end', seq: 22, data: { reason: { kind: 'completed' } } } }
  ];
  const latest = dsh.findLastTurnEnd(records, 10);
  assert.deepEqual(latest, { found: true, kind: 'completed', message: '' });
  assert.match(dsh.describeTurnEnd(latest), /完成/);
  assert.match(dsh.describeTurnEnd(dsh.findLastTurnEnd([{ type: 'event', event: { type: 'turn/end', seq: 30, data: { reason: { kind: 'error', error: { message: 'model failed' } } } } }], 10)), /model failed/);
  assert.match(dsh.describeTurnEnd(dsh.findLastTurnEnd([], 10)), /未返回/);
});
