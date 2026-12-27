const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');
const endpoints = loader()('platform/SelfHdcEndpoint');

test('Self-HDC endpoint defaults to device loopback and accepts configurable tcp endpoints', () => {
  assert.deepEqual(endpoints.parseSelfHdcEndpoint(''), { host: '127.0.0.1', port: 8710 });
  assert.deepEqual(endpoints.parseSelfHdcEndpoint('  127.0.0.1:8710  '), { host: '127.0.0.1', port: 8710 });
  assert.deepEqual(endpoints.parseSelfHdcEndpoint('http://127.0.0.1:18710/'), { host: '127.0.0.1', port: 18710 });
  assert.deepEqual(endpoints.parseSelfHdcEndpoint('tcp://192.168.1.8'), { host: '192.168.1.8', port: 8710 });
});

test('Self-HDC endpoint rejects non-tcp schemes and invalid ports', () => {
  assert.throws(() => endpoints.parseSelfHdcEndpoint('https://127.0.0.1:8710'));
  assert.throws(() => endpoints.parseSelfHdcEndpoint('127.0.0.1:0'));
  assert.throws(() => endpoints.parseSelfHdcEndpoint('127.0.0.1:abc'));
  assert.throws(() => endpoints.parseSelfHdcEndpoint('bad host:8710'));
});
