const { test } = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');
const shell = loader()('platform/ShellQuote');

test('shell quoting keeps spaces, quotes, $, newlines and Chinese as data', () => {
  assert.equal(shell.shellQuote('abc'), "'abc'");
  assert.equal(shell.shellQuote("a'b"), "'a'\\''b'");
  assert.equal(shell.shellQuote('$(touch /tmp/x) `id` $HOME\n中文'), "'$(touch /tmp/x) `id` $HOME\n中文'");
  assert.throws(() => shell.shellQuote('bad\0value'));
  assert.equal(shell.shellCommand(['uitest', 'uiInput', 'click', '10', '20']), "'uitest' 'uiInput' 'click' '10' '20'");
});

test('base64 command only interpolates validated base64 and quotes decoded output', () => {
  const command = shell.base64Command(['uitest', 'uiInput', 'text'], '5L2g5aW9');
  assert.equal(command, "'uitest' 'uiInput' 'text' \"$(printf %s 5L2g5aW9 | base64 -d)\"");
  assert.throws(() => shell.base64Command(['uitest', 'uiInput', 'text'], '5L2g;touch /tmp/x'));
});
