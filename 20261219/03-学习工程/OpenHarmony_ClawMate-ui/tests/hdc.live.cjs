'use strict';
// 真实设备联调脚本（不是默认单元测试的一部分；node --test tests/hdc.test.cjs 不会运行它）。
//
// 前置（PC 侧）：
//   hdc.exe fport tcp:18710 tcp:8710        # 把 PC 127.0.0.1:18710 转发到板端 hdcd 的 8710
// 运行：
//   $env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
//   & 'D:\Huawei\DevEco Studio\tools\node\node.exe' tests/hdc.live.cjs
// 结束后清理转发：hdc.exe fport rm tcp:18710 tcp:8710
//
// 本脚本用 Node net.Socket 实现与 HdcTcpTransport 等价的 HdcTransport，加载的是与 App 完全相同的
// HdcProtocol / HdcShellClient 代码；只执行只读命令（echo/id/printf/ls/base64/sleep），不修改设备状态。
// 覆盖：真实握手与认证结论、中文/美元符号/引号、stderr 合并、exit N、非 0 退出码、大输出分片、
//       超时后重连、取消后重连。

const net = require('node:net');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');

const load = loader();
const proto = load('platform/hdc/HdcProtocol');
const { HdcShellClient } = load('platform/hdc/HdcShellClient');
const { HdcError, HdcErrorCode } = load('platform/hdc/HdcError');

const ADDR = process.env.HDC_LIVE_ADDR || '127.0.0.1:18710';
const sep = ADDR.lastIndexOf(':');
const HOST = ADDR.slice(0, sep);
const PORT = Number(ADDR.slice(sep + 1));

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

class NodeTcpTransport {
  constructor() {
    this.socket = null;
    this.dataCb = null;
    this.closeCb = null;
    this.closed = false;
    this.notified = false;
  }

  setCallbacks(onData, onClose) {
    this.dataCb = onData;
    this.closeCb = onClose;
  }

  connect(host, port, timeoutMs) {
    return new Promise((resolve, reject) => {
      let settled = false;
      const socket = net.createConnection({ host, port });
      this.socket = socket;
      socket.setNoDelay(true);
      const timer = setTimeout(() => {
        if (!settled) {
          settled = true;
          socket.destroy();
          reject(new Error('connect timeout after ' + timeoutMs + ' ms'));
        }
      }, timeoutMs);
      socket.once('connect', () => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve();
        }
      });
      socket.on('data', (chunk) => {
        if (this.closed || this.dataCb === null) {
          return;
        }
        // 复制为独立 Uint8Array（与 App 侧 HdcTcpTransport 的行为一致）
        this.dataCb(new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.byteLength).slice());
      });
      socket.on('error', (err) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          reject(err);
        } else {
          this.notifyClose('socket error: ' + err.message);
        }
      });
      socket.on('close', () => {
        clearTimeout(timer);
        if (!settled) {
          settled = true;
          reject(new Error('socket closed before connect'));
        } else {
          this.notifyClose('socket closed by peer');
        }
      });
    });
  }

  send(data) {
    return new Promise((resolve, reject) => {
      if (this.closed || this.socket === null) {
        reject(new Error('transport is closed'));
        return;
      }
      const buffer = Buffer.from(data.buffer, data.byteOffset, data.byteLength);
      this.socket.write(buffer, (err) => {
        if (err) {
          reject(err);
        } else {
          resolve();
        }
      });
    });
  }

  close() {
    this.closed = true;
    if (this.socket !== null) {
      this.socket.removeAllListeners('data');
      this.socket.destroy();
    }
    return Promise.resolve();
  }

  notifyClose(reason) {
    if (this.closed || this.notified) {
      return;
    }
    this.notified = true;
    if (this.closeCb !== null) {
      this.closeCb(reason);
    }
  }
}

function makeClient(extra = {}) {
  return new HdcShellClient({
    host: HOST,
    port: PORT,
    connectTimeoutMs: 3000,
    handshakeTimeoutMs: 5000,
    ...extra
  }, () => new NodeTcpTransport());
}

const passed = [];
function ok(name, detail) {
  passed.push(name);
  console.log('PASS  ' + name + (detail ? '  — ' + detail : ''));
}

async function expectReject(promise, code) {
  let caught = null;
  try {
    await promise;
  } catch (err) {
    caught = err;
  }
  assert.ok(caught instanceof HdcError, 'expected HdcError ' + code + ', got ' + (caught && caught.stack));
  assert.equal(caught.code, code);
  return caught;
}

async function main() {
  console.log('LIVE target ' + HOST + ':' + PORT + ' (must be hdcd via hdc fport; not HTTP)');
  const client = makeClient();

  // --- 1. 握手 + 认证结论 ---
  await client.connect();
  assert.equal(client.isConnected, true);
  assert.equal(client.serverVersion, 'Ver: 3.2.0c');
  assert.equal(client.daemonAuthStatus, 'SUCCESS');
  assert.equal(client.deviceName, 'localhost');
  assert.ok(client.serverFeatures.includes('heartbeat'));
  ok('handshake/auth', 'serverVersion=' + client.serverVersion + ', authStatus=' + client.daemonAuthStatus +
    ', devname=' + client.deviceName + ', features=' + client.serverFeatures.join('|'));

  // --- 2. 基本命令 ---
  let r = await client.shell('echo HELLO_SELF_HDC');
  assert.equal(r.ok, true);
  assert.equal(r.exitCodeKnown, true);
  assert.equal(r.exitCode, 0);
  assert.equal(r.output, 'HELLO_SELF_HDC\n');
  ok('echo', JSON.stringify(r.output));

  r = await client.shell('id');
  assert.equal(r.ok, true);
  assert.match(r.output, /uid=0\(root\)/);
  ok('id', 'uid=0(root)');

  // --- 3. 中文 / 引号 / 变量，验证包裹命令不破坏引用 ---
  r = await client.shell('printf "%s\\n" "中文 输出" "single\'quote" "$((6*7))"');
  assert.equal(r.ok, true);
  assert.equal(r.output, '中文 输出\nsingle\'quote\n42\n');
  ok('quoting+utf8', JSON.stringify(r.output));

  // --- 4. stderr 合并 + 非 0 退出码（正常返回，ok=false） ---
  r = await client.shell('printf "OUT\\n"; printf "ERR\\n" >&2; exit 7');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, true);
  assert.equal(r.exitCode, 7);
  assert.ok(r.output.includes('OUT\n'));
  assert.ok(r.output.includes('ERR\n'));
  assert.equal(r.output, 'OUT\nERR\n');
  ok('stderr-merged+exit7', JSON.stringify(r.output));

  // --- 5. 命令里的 exit 由子 shell 吸收，仍能回传退出码 ---
  r = await client.shell('exit 5');
  assert.equal(r.exitCodeKnown, true);
  assert.equal(r.exitCode, 5);
  assert.equal(r.ok, false);
  ok('exit-builtin', 'exitCode=' + r.exitCode + ', output=' + JSON.stringify(r.output));

  // --- 6. 命令不存在 ---
  r = await client.shell('definitely_not_a_command_hdc_xyz');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, true);
  assert.notEqual(r.exitCode, 0);
  assert.match(r.output, /not found|inaccessible|No such file/i);
  ok('command-not-found', 'exitCode=' + r.exitCode + ', output=' + JSON.stringify(r.output.trim()));

  // --- 7. 失败命令（ls 不存在路径） ---
  r = await client.shell('ls /nonexistent_hdc_self_test_path');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, true);
  assert.notEqual(r.exitCode, 0);
  ok('ls-missing', 'exitCode=' + r.exitCode);

  // --- 8. 大输出（200000 字节零 → base64 ≈ 270 KB，多帧/多次读） ---
  r = await client.shell('dd if=/dev/zero bs=1000 count=200 2>/dev/null | base64');
  assert.equal(r.ok, true);
  assert.equal(r.exitCodeKnown, true);
  assert.ok(r.outputBytes > 260000, 'large output bytes=' + r.outputBytes);
  assert.ok(r.output.startsWith('AAAAAAAA'));
  assert.equal(r.output.replace(/[A-Za-z0-9+/=\r\n]/g, ''), '');
  ok('large-output', 'outputBytes=' + r.outputBytes + ', frames reassembled, exitCode=0');

  // --- 9. 超时 → HDC_TIMEOUT → 自动重连 ---
  const timeoutErr = await expectReject(client.shell('sleep 3', { timeoutMs: 300 }), HdcErrorCode.Timeout);
  assert.match(timeoutErr.message, /timed out/);
  assert.equal(client.isConnected, false);
  r = await client.shell('echo after-timeout');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'after-timeout\n');
  ok('timeout+reconnect', 'sleep 3 timed out at 300ms; next shell reconnected');

  // --- 10. 取消 → HDC_CANCELLED → 自动重连 ---
  const pending = client.shell('sleep 5');
  await wait(150);
  await client.cancel();
  await expectReject(pending, HdcErrorCode.Cancelled);
  assert.equal(client.isConnected, false);
  r = await client.shell('echo after-cancel');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'after-cancel\n');
  ok('cancel+reconnect', 'in-flight sleep cancelled; next shell reconnected');

  await client.close();
  assert.equal(client.isConnected, false);

  // --- 11. 一次性客户端（新连接） ---
  const c2 = makeClient({ commandTimeoutMs: 5000 });
  r = await c2.shell('echo fresh-connection');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'fresh-connection\n');
  await c2.close();
  ok('fresh-connection', 'new TCP connection + handshake works');

  console.log('\nLIVE RESULT: PASS ' + passed.length + ' checks');
}

main().catch((err) => {
  console.error('\nLIVE RESULT: FAIL');
  console.error(err && err.stack ? err.stack : err);
  process.exit(1);
});
