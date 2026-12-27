'use strict';
// Self-HDC 纯逻辑测试（无需设备、无需联网、不加载任何 @ohos.* SDK 模块）。
//
// 运行（Windows）：
//   $env:STARTER_DEVECO='D:\Huawei\DevEco Studio'
//   & 'D:\Huawei\DevEco Studio\tools\node\node.exe' --test tests/hdc.test.cjs
//
// 覆盖：
//  - 帧编码黄金字节、protobuf 握手、TLV、UTF-8、checksum；
//  - TCP 拆包（逐字节、任意切分点）与粘包（多帧合并）；
//  - 非法 magic / 版本 / 长度 / vCode / 保护字段 / 校验和 / 超大声明；
//  - 握手、认证失败（AUTH_REQUIRED / AUTH_FAILED）、超时、连接失败、并发 connect；
//  - shell 分片输出、字节级切分（含 UTF-8 跨帧）、非 0 退出码、通知帧、结束帧与 ack；
//  - 命令超时、取消、断线、协议错误、未知命令、输出超限、BUSY、自动重连。
//
// 真实设备联调见 tests/hdc.live.cjs（需先 `hdc fport tcp:18710 tcp:8710`；默认测试不执行）。

const test = require('node:test');
const assert = require('node:assert/strict');
const { loader } = require('./loader.cjs');

const load = loader();
const proto = load('platform/hdc/HdcProtocol');
const clientModule = load('platform/hdc/HdcShellClient');
const errorModule = load('platform/hdc/HdcError');
const { HdcError, HdcErrorCode } = errorModule;
const { HdcShellClient, buildExitCodeWrappedCommand, parseExitMarker } = clientModule;

const BANNER = 'OHOS HDC';
const VERSION = 'Ver: 3.2.0c';
const RC_END = '__HDC_RC_END__';

function bytesHex(bytes) {
  return Buffer.from(bytes).toString('hex');
}

function concat(list) {
  return proto.concatBytes(list);
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function expectReject(promise, code, pattern) {
  let caught = null;
  try {
    await promise;
  } catch (err) {
    caught = err;
  }
  assert.ok(caught instanceof HdcError, 'expected HdcError, got ' + (caught && caught.stack));
  assert.equal(caught.code, code);
  if (pattern) {
    assert.match(caught.message, pattern);
  }
  return caught;
}

function expectThrowsCode(fn, code, pattern) {
  let caught = null;
  try {
    fn();
  } catch (err) {
    caught = err;
  }
  assert.ok(caught instanceof HdcError, 'expected HdcError, got ' + (caught && caught.stack));
  assert.equal(caught.code, code);
  if (pattern) {
    assert.match(caught.message, pattern);
  }
  return caught;
}

// 与真实设备（SysLong RoboPi / hdcd 3.2.0c）一次 AUTH_OK 握手响应的原样 payload（235 字节）。
// 前 19 字节 = protobuf: f1 "OHOS HDC", f2 authType=4, f3 sessionId=0, f4 connectKey="", f5 len=203；
// 中间 203 字节 = 字符串 TLV；最后 13 字节 = f6 version "Ver: 3.2.0c"。
const REAL_AUTH_OK_TLV_HEX =
  '656d676d736720202020202020202020302020202020202020202020202020206465766e616d65202020202020202020392020202020202020202020202020206c6f63616c686f73746461656d6f6e6175746873746174757337202020202020202020202020202020535543434553533132303020202020202020202020202036202020202020202020202020202020656e61626c65737570706f7274666561747572657320323120202020202020202020202020206865617274626561742c656e63727970745f746370';
const REAL_AUTH_OK_PAYLOAD_HEX =
  '0a084f484f53204844431004180022002acb01' + REAL_AUTH_OK_TLV_HEX + '320b5665723a20332e322e3063';

// =======================================================================================
// 测试用假 transport / 假 hdcd
// =======================================================================================

class FakeTransport {
  constructor(daemon) {
    this.daemon = daemon;
    this.dataCb = null;
    this.closeCb = null;
    this.closed = false;
    this.connectCalls = 0;
    this.connectArgs = null;
  }

  setCallbacks(onData, onClose) {
    this.dataCb = onData;
    this.closeCb = onClose;
  }

  async connect(host, port, timeoutMs) {
    this.connectCalls++;
    this.connectArgs = { host, port, timeoutMs };
    if (this.daemon.connectHang) {
      return new Promise(() => {});
    }
    if (this.daemon.connectError) {
      throw this.daemon.connectError;
    }
    if (this.daemon.connectDelayMs > 0) {
      await wait(this.daemon.connectDelayMs);
    }
    this.daemon.attach(this);
  }

  async send(data) {
    if (this.closed) {
      throw new Error('fake transport is closed');
    }
    this.daemon.receive(this, Uint8Array.from(data));
  }

  async close() {
    if (this.closed) {
      return;
    }
    this.closed = true;
    this.daemon.onTransportClosed(this);
  }

  deliverBytes(bytes) {
    if (this.closed || this.dataCb === null) {
      return;
    }
    this.dataCb(Uint8Array.from(bytes));
  }

  peerClose(reason = 'peer closed') {
    if (this.closed) {
      return;
    }
    this.closed = true;
    this.daemon.onTransportClosed(this);
    if (this.closeCb !== null) {
      this.closeCb(reason);
    }
  }
}

class FakeDaemon {
  constructor(options = {}) {
    this.options = options;
    this.auth = options.auth || 'ok';
    this.version = options.version || VERSION;
    this.devname = options.devname || 'localhost';
    this.handshakeSplit = options.handshakeSplit || 0;
    this.handshakeDelayMs = options.handshakeDelayMs || 0;
    this.silentHandshake = !!options.silentHandshake;
    this.shellHandler = options.shellHandler || null;
    this.connectError = options.connectError || null;
    this.connectHang = !!options.connectHang;
    this.connectDelayMs = options.connectDelayMs || 0;
    this.connections = [];
    this.frames = [];
    this.handshakes = [];
    this.shellRequests = [];
    this.closeAcks = [];
  }

  attach(transport) {
    const conn = {
      id: this.connections.length + 1,
      transport,
      decoder: new proto.HdcFrameDecoder(),
      closed: false
    };
    this.connections.push(conn);
    return conn;
  }

  onTransportClosed(transport) {
    for (const conn of this.connections) {
      if (conn.transport === transport) {
        conn.closed = true;
      }
    }
  }

  receive(transport, bytes) {
    let conn = null;
    for (const c of this.connections) {
      if (c.transport === transport) {
        conn = c;
      }
    }
    if (conn === null) {
      return;
    }
    let frames;
    try {
      frames = conn.decoder.push(bytes);
    } catch (err) {
      transport.peerClose('fake daemon could not decode client frame: ' + err.message);
      return;
    }
    for (const frame of frames) {
      this.frames.push(frame);
      this.onFrame(conn, frame);
    }
  }

  onFrame(conn, frame) {
    if (frame.channelId === 0 && frame.command === 1) {
      this.onHandshake(conn, frame);
      return;
    }
    if (frame.command === 2) {
      this.closeAcks.push({ channelId: frame.channelId, payload: Array.from(frame.payload) });
      return;
    }
    if (frame.command === 1001) {
      this.onShell(conn, frame);
    }
  }

  buildOkTlv() {
    let tlv = new Uint8Array(0);
    tlv = proto.appendTlv(tlv, 'emgmsg', '');
    tlv = proto.appendTlv(tlv, 'devname', this.devname);
    tlv = proto.appendTlv(tlv, 'daemonauthstatus', 'SUCCESS');
    tlv = proto.appendTlv(tlv, 'supportfeatures', 'heartbeat,encrypt_tcp');
    return tlv;
  }

  onHandshake(conn, frame) {
    this.handshakes.push(proto.decodeHandshake(frame.payload));
    if (this.silentHandshake) {
      return;
    }
    let bytes;
    if (this.auth === 'ok') {
      const payload = proto.encodeHandshakePayload({
        banner: BANNER,
        authType: 4,
        sessionId: 0,
        connectKey: '',
        buf: this.buildOkTlv(),
        version: this.version
      });
      bytes = concat([proto.encodeFrame(0, 1, payload), proto.encodeFrame(0, 2, new Uint8Array([1]))]);
    } else if (this.auth === 'required') {
      let tlv = new Uint8Array(0);
      tlv = proto.appendTlv(tlv, 'authtype', '1');
      const payload = proto.encodeHandshakePayload({
        banner: BANNER,
        authType: 3,
        sessionId: 0,
        connectKey: '',
        buf: tlv,
        version: this.version
      });
      bytes = proto.encodeFrame(0, 1, payload);
    } else if (this.auth === 'unauth') {
      let tlv = new Uint8Array(0);
      tlv = proto.appendTlv(tlv, 'emgmsg', '[E000002]:The device unauthorized.');
      tlv = proto.appendTlv(tlv, 'devname', this.devname);
      tlv = proto.appendTlv(tlv, 'daemonauthstatus', 'DAEMON_UNAUTH');
      const payload = proto.encodeHandshakePayload({
        banner: BANNER,
        authType: 4,
        sessionId: 0,
        connectKey: '',
        buf: tlv,
        version: this.version
      });
      bytes = concat([proto.encodeFrame(0, 1, payload), proto.encodeFrame(0, 2, new Uint8Array([1]))]);
    } else if (this.auth === 'failed-banner') {
      const payload = proto.encodeHandshakePayload({
        banner: 'HS FAILED',
        authType: 4,
        sessionId: 0,
        connectKey: '',
        buf: new Uint8Array(0),
        version: this.version
      });
      bytes = proto.encodeFrame(0, 1, payload);
    } else if (this.auth === 'bad-banner') {
      const payload = proto.encodeHandshakePayload({
        banner: 'NOT HDC',
        authType: 4,
        sessionId: 0,
        connectKey: '',
        buf: new Uint8Array(0),
        version: this.version
      });
      bytes = proto.encodeFrame(0, 1, payload);
    } else {
      throw new Error('unknown fake auth mode: ' + this.auth);
    }
    this.deliver(conn, bytes, this.handshakeSplit, this.handshakeDelayMs);
  }

  onShell(conn, frame) {
    const wrapped = proto.utf8Decode(frame.payload);
    const match = /__HDC_RC_[0-9a-f]+__/.exec(wrapped);
    const req = {
      conn,
      channelId: frame.channelId,
      frame,
      wrapped,
      marker: match ? match[0] : null
    };
    this.shellRequests.push(req);
    if (this.shellHandler !== null) {
      this.shellHandler(req, this);
    }
  }

  deliver(conn, bytes, chunkSize, delayMs) {
    if (delayMs > 0) {
      setTimeout(() => this.deliverNow(conn, bytes, chunkSize), delayMs);
      return;
    }
    this.deliverNow(conn, bytes, chunkSize);
  }

  deliverNow(conn, bytes, chunkSize) {
    if (conn.transport.closed) {
      return;
    }
    if (!chunkSize || chunkSize >= bytes.length) {
      conn.transport.deliverBytes(bytes);
      return;
    }
    for (let i = 0; i < bytes.length; i += chunkSize) {
      if (conn.transport.closed) {
        return;
      }
      conn.transport.deliverBytes(bytes.slice(i, i + chunkSize));
    }
  }

  sendFrame(conn, channelId, command, payload) {
    conn.transport.deliverBytes(proto.encodeFrame(channelId, command, payload));
  }

  sendOutput(req, payload) {
    this.sendFrame(req.conn, req.channelId, 10, payload);
  }

  sendNotice(req, level, text) {
    const textBytes = proto.utf8Encode(text);
    const payload = new Uint8Array(1 + textBytes.length);
    payload[0] = level;
    payload.set(textBytes, 1);
    this.sendFrame(req.conn, req.channelId, 8, payload);
  }

  sendClose(req, payload = new Uint8Array([1])) {
    this.sendFrame(req.conn, req.channelId, 2, payload);
  }

  // 模拟真实 daemon 的 shell 收尾：
  // stdout/stderr 原始字节 + "\n" + marker + rc + "__HDC_RC_END__" + "\n"，随后 CHANNEL_CLOSE(01)。
  finish(req, output, exitCode = 0, options = {}) {
    assert.ok(req.marker !== null, 'shell command must carry an exit marker');
    const fullText = output + '\n' + req.marker + String(exitCode) + RC_END + '\n';
    const full = proto.utf8Encode(fullText);
    const chunkSize = options.chunkSize || 0;
    if (chunkSize > 0) {
      for (let i = 0; i < full.length; i += chunkSize) {
        this.sendOutput(req, full.slice(i, i + chunkSize));
      }
    } else {
      this.sendOutput(req, full);
    }
    if (options.close !== false) {
      this.sendClose(req, options.closePayload || new Uint8Array([1]));
    }
  }
}

function makeClient(daemon, options = {}) {
  const transports = [];
  const client = new HdcShellClient(options, () => {
    const transport = new FakeTransport(daemon);
    transports.push(transport);
    return transport;
  });
  return { client, transports };
}

// =======================================================================================
// 一、协议层：帧、protobuf、TLV、UTF-8、checksum、哨兵
// =======================================================================================

test('protocol: encodeFrame matches the real hdcd frame layout (golden bytes)', () => {
  const frame = proto.encodeFrame(0x77, 10, proto.utf8Encode('HELLO_HDC\n'));
  // 11B header: "HW" 0000 01 0008 0000000a
  // protect: 08 77 (channelId=119) 10 0a (command=10) 18 00 (checksum=0) 20 09 (vCode=9)
  assert.equal(
    bytesHex(frame),
    '485700000100080000000a0877100a18002009' + Buffer.from('HELLO_HDC\n', 'utf8').toString('hex')
  );
  const decoder = new proto.HdcFrameDecoder();
  const frames = decoder.push(frame);
  assert.equal(frames.length, 1);
  assert.equal(frames[0].channelId, 0x77);
  assert.equal(frames[0].command, 10);
  assert.equal(frames[0].checkSum, 0);
  assert.equal(frames[0].protocolVersion, 1);
  assert.equal(proto.utf8Decode(frames[0].payload), 'HELLO_HDC\n');
  assert.equal(decoder.bufferedBytes, 0);
});

test('protocol: varint boundaries and invalid values', () => {
  for (const value of [0, 1, 127, 128, 300, 1001, 0x1234abcd, 0x7fffffff, 0xffffffff]) {
    const encoded = proto.encodeVarint(value);
    const fields = proto.decodeProtoFields(concat([proto.encodeTag(1, 0), encoded]));
    assert.equal(fields.get(1).varint, value, 'roundtrip ' + value);
    assert.equal(fields.get(1).wireType, 0);
  }
  assert.equal(bytesHex(proto.encodeVarint(300)), 'ac02');
  assert.equal(bytesHex(proto.encodeVarint(0xffffffff)), 'ffffffff0f');
  expectThrowsCode(() => proto.encodeVarint(-1), HdcErrorCode.InvalidArgument);
  expectThrowsCode(() => proto.encodeVarint(0x100000000), HdcErrorCode.InvalidArgument);
  expectThrowsCode(() => proto.decodeProtoFields(new Uint8Array([0x80])), HdcErrorCode.Protocol, /truncated varint/);
  expectThrowsCode(
    () => proto.decodeProtoFields(new Uint8Array([0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x01])),
    HdcErrorCode.Protocol, /too long/
  );
});

test('protocol: utf8 encode/decode roundtrip, emoji, and invalid bytes', () => {
  for (const text of ['', 'abc', '今天完成了应用迁移和搜索测试', 'line1\nline2\n', 'emoji 😀 end', "quote'\"$`\\"]) {
    assert.equal(proto.utf8Decode(proto.utf8Encode(text)), text);
  }
  assert.equal(bytesHex(proto.utf8Encode('中')), 'e4b8ad');
  assert.equal(proto.utf8Decode(new Uint8Array([0xff, 0xfe])), '\ufffd\ufffd');
  // 截断的多字节序列：宽松解码器逐字节替换（不抛异常，保证错误路径也能返回已收输出）
  assert.equal(proto.utf8Decode(new Uint8Array([0xe4, 0xb8])), '\ufffd\ufffd');
  assert.equal(proto.utf8Decode(new Uint8Array([0xf0, 0x9f, 0x98, 0x80])), '😀');
});

test('protocol: frame decoder handles byte-by-byte delivery and every 2-way split', () => {
  const payloads = [new Uint8Array(0), proto.utf8Encode('a'), proto.utf8Encode('中文输出\nline2')];
  const frames = [
    proto.encodeFrame(0, 2, payloads[0]),
    proto.encodeFrame(7, 10, payloads[1]),
    proto.encodeFrame(0x1234, 1001, payloads[2])
  ];
  const all = concat(frames);

  // 逐字节
  {
    const decoder = new proto.HdcFrameDecoder();
    const out = [];
    for (let i = 0; i < all.length; i++) {
      out.push(...decoder.push(all.slice(i, i + 1)));
    }
    assert.equal(out.length, 3);
    assert.equal(out[0].channelId, 0);
    assert.equal(out[0].command, 2);
    assert.equal(out[0].payload.length, 0);
    assert.equal(out[1].channelId, 7);
    assert.equal(proto.utf8Decode(out[1].payload), 'a');
    assert.equal(out[2].channelId, 0x1234);
    assert.equal(proto.utf8Decode(out[2].payload), '中文输出\nline2');
  }

  // 任意切分点：把拼接后的字节在每一个位置切开，分别喂两次，结果必须一致
  for (let cut = 0; cut <= all.length; cut++) {
    const decoder = new proto.HdcFrameDecoder();
    const a = decoder.push(all.slice(0, cut));
    const b = decoder.push(all.slice(cut));
    const out = a.concat(b);
    assert.equal(out.length, 3, 'cut ' + cut);
    assert.equal(out[0].channelId, 0);
    assert.equal(out[1].channelId, 7);
    assert.equal(out[2].channelId, 0x1234);
    assert.equal(proto.utf8Decode(out[2].payload), '中文输出\nline2');
    assert.equal(decoder.bufferedBytes, 0);
  }
});

test('protocol: frame decoder handles coalesced frames + partial trailing frame', () => {
  const f1 = proto.encodeFrame(11, 10, proto.utf8Encode('one\n'));
  const f2 = proto.encodeFrame(11, 8, new Uint8Array([0]));
  const f3 = proto.encodeFrame(0, 2, new Uint8Array([1]));
  const f4 = proto.encodeFrame(12, 10, proto.utf8Encode('four'));
  const decoder = new proto.HdcFrameDecoder();
  const first = decoder.push(concat([f1, f2, f3, f4.slice(0, 5)]));
  assert.equal(first.length, 3);
  assert.equal(first[0].command, 10);
  assert.equal(first[1].command, 8);
  assert.equal(first[2].command, 2);
  assert.equal(decoder.bufferedBytes, 5);
  const rest = decoder.push(f4.slice(5));
  assert.equal(rest.length, 1);
  assert.equal(rest[0].channelId, 12);
  assert.equal(proto.utf8Decode(rest[0].payload), 'four');
  assert.equal(decoder.bufferedBytes, 0);
  assert.deepEqual(decoder.push(new Uint8Array(0)), []);
});

function rawFrame(opts) {
  // 手工构造任意（含非法）帧，用于负向测试
  const channelId = opts.channelId === undefined ? 1 : opts.channelId;
  const command = opts.command === undefined ? 1001 : opts.command;
  const payload = opts.payload === undefined ? new Uint8Array(0) : opts.payload;
  let protect;
  if (opts.protect !== undefined) {
    protect = opts.protect;
  } else {
    const checksum = opts.checksum === undefined ? 0 : opts.checksum;
    const vcode = opts.vcode === undefined ? 9 : opts.vcode;
    protect = proto.encodeProtect(channelId, command, checksum, vcode);
  }
  const headSize = opts.headSize === undefined ? protect.length : opts.headSize;
  const dataSize = opts.dataSize === undefined ? payload.length : opts.dataSize;
  const header = new Uint8Array(11);
  header[0] = 0x48;
  header[1] = 0x57;
  header[2] = 0;
  header[3] = 0;
  header[4] = opts.protocolVer === undefined ? 1 : opts.protocolVer;
  header[5] = (headSize >>> 8) & 0xff;
  header[6] = headSize & 0xff;
  header[7] = (dataSize >>> 24) & 0xff;
  header[8] = (dataSize >>> 16) & 0xff;
  header[9] = (dataSize >>> 8) & 0xff;
  header[10] = dataSize & 0xff;
  return concat([header, protect, payload]);
}

test('protocol: rejects invalid magic, protocol version, vCode, lengths and protect fields', () => {
  const good = proto.encodeFrame(5, 10, proto.utf8Encode('ok'));
  const decoder = () => new proto.HdcFrameDecoder();

  // magic
  {
    const bad = Uint8Array.from(good);
    bad[0] = 0x47;
    expectThrowsCode(() => decoder().push(bad), HdcErrorCode.Protocol, /magic/);
  }
  // protocol version
  {
    const bad = Uint8Array.from(good);
    bad[4] = 2;
    expectThrowsCode(() => decoder().push(bad), HdcErrorCode.Protocol, /protocolVer/);
  }
  // headSize 0 / 3（过小）
  for (const headSize of [0, 3]) {
    expectThrowsCode(
      () => decoder().push(rawFrame({ headSize, payload: new Uint8Array(0) })),
      HdcErrorCode.Protocol, /headSize/
    );
  }
  // headSize 65（超过客户端上限 64）
  expectThrowsCode(
    () => decoder().push(rawFrame({ headSize: 65, payload: new Uint8Array(0) })),
    HdcErrorCode.Protocol, /headSize/
  );
  // dataSize 超限：即便还没收到 payload 也必须立刻拒绝，不能等/不能分配
  {
    const huge = rawFrame({ payload: new Uint8Array(0), dataSize: 0xffffffff, headSize: 8 });
    const d = decoder();
    expectThrowsCode(() => d.push(huge), HdcErrorCode.Protocol, /dataSize/);
  }
  {
    const d = new proto.HdcFrameDecoder({ maxPayloadBytes: 4 });
    const declared = rawFrame({ payload: new Uint8Array(0), dataSize: 5 });
    expectThrowsCode(() => d.push(declared), HdcErrorCode.Protocol, /dataSize/);
  }
  // vCode 错误（0x08 != 0x09）
  {
    const bad = rawFrame({ vcode: 8, payload: proto.utf8Encode('x') });
    expectThrowsCode(() => decoder().push(bad), HdcErrorCode.Protocol, /vCode/);
  }
  // 未知 PayloadProtect 字段
  {
    const protect = concat([proto.encodeProtect(1, 1001, 0, 9), proto.encodeVarintField(5, 1)]);
    expectThrowsCode(
      () => decoder().push(rawFrame({ protect, payload: new Uint8Array(0) })),
      HdcErrorCode.Protocol, /unexpected PayloadProtect field/
    );
  }
  // 非 varint wire type
  {
    const protect = concat([proto.encodeProtect(1, 1001, 0, 9), new Uint8Array([0x0a, 0x00])]);
    expectThrowsCode(
      () => decoder().push(rawFrame({ protect, payload: new Uint8Array(0) })),
      HdcErrorCode.Protocol, /wire type/
    );
  }
  // 保护头全 0（field number 0 非法）
  expectThrowsCode(
    () => decoder().push(rawFrame({ protect: new Uint8Array(4), headSize: 4, payload: new Uint8Array(0) })),
    HdcErrorCode.Protocol, /unexpected PayloadProtect field 0/
  );
  // 解析失败后 decoder 进入 failed 状态，后续 push 直接拒绝
  {
    const d = decoder();
    expectThrowsCode(() => d.push(rawFrame({ vcode: 1 })), HdcErrorCode.Protocol);
    expectThrowsCode(() => d.push(good), HdcErrorCode.Protocol, /failed state/);
  }
});

test('protocol: checksum is verified only when non-zero; computeChecksum emits a valid sum', () => {
  const payload = proto.utf8Encode('checksum me 校验');
  const sum = proto.hdcChecksum(payload);
  const frame = proto.encodeFrame(9, 10, payload, { computeChecksum: true });
  const frames = new proto.HdcFrameDecoder().push(frame);
  assert.equal(frames.length, 1);
  assert.equal(frames[0].checkSum, sum);
  assert.equal(proto.hdcChecksum(frames[0].payload), sum);

  // 默认发送 checkSum=0（与上游 ENABLE_IO_CHECKSUM=false 一致），解码不校验
  const plain = proto.encodeFrame(9, 10, payload);
  const plainFrame = new proto.HdcFrameDecoder().push(plain)[0];
  assert.equal(plainFrame.checkSum, 0);

  // 非 0 但错误的校验和 => 拒绝
  const bad = rawFrame({ checksum: (sum + 1) & 0xff, payload });
  expectThrowsCode(() => new proto.HdcFrameDecoder().push(bad), HdcErrorCode.Protocol, /checksum mismatch/);

  // 正确校验和 + 篡改 payload => 拒绝
  const tampered = Uint8Array.from(frame);
  tampered[tampered.length - 1] ^= 0x01;
  expectThrowsCode(() => new proto.HdcFrameDecoder().push(tampered), HdcErrorCode.Protocol, /checksum mismatch/);
});

test('protocol: handshake encode/decode roundtrip and the real-device AUTH_OK payload', () => {
  const request = {
    banner: BANNER,
    authType: 0,
    sessionId: 0x1234abcd,
    connectKey: 'self-hdc',
    buf: proto.appendTlv(new Uint8Array(0), 'authtype', '1'),
    version: VERSION
  };
  const encoded = proto.encodeHandshakePayload(request);
  const decoded = proto.decodeHandshake(encoded);
  assert.equal(decoded.banner, BANNER);
  assert.equal(decoded.authType, 0);
  assert.equal(decoded.sessionId, 0x1234abcd);
  assert.equal(decoded.connectKey, 'self-hdc');
  assert.equal(decoded.version, VERSION);
  assert.equal(decoded.tlv.get('authtype'), '1');

  // 真实设备抓到的 AUTH_OK 响应 payload（见文件顶部说明）
  const real = Uint8Array.from(Buffer.from(REAL_AUTH_OK_PAYLOAD_HEX, 'hex'));
  assert.equal(real.length, 235);
  const hs = proto.decodeHandshake(real);
  assert.equal(hs.banner, 'OHOS HDC');
  assert.equal(hs.authType, 4);
  assert.equal(hs.sessionId, 0);
  assert.equal(hs.connectKey, '');
  assert.equal(hs.version, 'Ver: 3.2.0c');
  assert.equal(hs.buf.length, 203);
  assert.equal(hs.tlv.get('emgmsg'), '');
  assert.equal(hs.tlv.get('devname'), 'localhost');
  assert.equal(hs.tlv.get('daemonauthstatus'), 'SUCCESS');
  assert.equal(hs.tlv.get('supportfeatures'), 'heartbeat,encrypt_tcp');
});

test('protocol: handshake rejects bad/absent banner and accepts HS FAILED for auth handling', () => {
  const good = proto.decodeHandshake(proto.encodeHandshakePayload({
    banner: 'OHOS HDC', authType: 4, sessionId: 0, connectKey: '', buf: new Uint8Array(0), version: VERSION
  }));
  assert.equal(good.banner, 'OHOS HDC');

  const bad = proto.encodeHandshakePayload({
    banner: 'NOT HDC', authType: 4, sessionId: 0, connectKey: '', buf: new Uint8Array(0), version: VERSION
  });
  expectThrowsCode(() => proto.decodeHandshake(bad), HdcErrorCode.Handshake, /banner/);

  // 空 payload：缺 banner
  expectThrowsCode(() => proto.decodeHandshake(new Uint8Array(0)), HdcErrorCode.Handshake, /missing banner/);

  // banner 字段 wire type 错误
  const wrongWire = concat([proto.encodeVarintField(1, 1), proto.encodeVarintField(2, 4)]);
  expectThrowsCode(() => proto.decodeHandshake(wrongWire), HdcErrorCode.Handshake, /banner/);

  // HS FAILED：解析成功，由客户端判为 AUTH_FAILED
  const failed = proto.decodeHandshake(proto.encodeHandshakePayload({
    banner: 'HS FAILED', authType: 4, sessionId: 0, connectKey: '', buf: new Uint8Array(0), version: VERSION
  }));
  assert.equal(failed.banner, 'HS FAILED');
});

test('protocol: handshake string-TLV parsing (valid, empty, malformed, spaces)', () => {
  let tlv = new Uint8Array(0);
  tlv = proto.appendTlv(tlv, 'devname', 'localhost');
  tlv = proto.appendTlv(tlv, 'emgmsg', '[E000002]:The device unauthorized.');
  tlv = proto.appendTlv(tlv, 'daemonauthstatus', 'DAEMON_UNAUTH');
  tlv = proto.appendTlv(tlv, 'supportfeatures', 'heartbeat,encrypt_tcp');
  const map = proto.parseHandshakeTlv(tlv);
  assert.equal(map.size, 4);
  assert.equal(map.get('devname'), 'localhost');
  assert.equal(map.get('emgmsg'), '[E000002]:The device unauthorized.');
  assert.equal(map.get('daemonauthstatus'), 'DAEMON_UNAUTH');
  assert.equal(map.get('supportfeatures'), 'heartbeat,encrypt_tcp');

  assert.equal(proto.parseHandshakeTlv(new Uint8Array(0)).size, 0);
  // 旧版 daemon 的纯主机名 buf（不足 32 字节 / 长度非数字）=> null，不抛
  assert.equal(proto.parseHandshakeTlv(proto.utf8Encode('localhost')), null);
  // 非数字长度
  assert.equal(proto.parseHandshakeTlv(proto.utf8Encode('devname         ' + 'abc             ' + 'x')), null);
  // 长度越界
  assert.equal(proto.parseHandshakeTlv(proto.utf8Encode('devname         ' + '999             ' + 'x')), null);
  // 尾部残缺
  assert.equal(proto.parseHandshakeTlv(proto.utf8Encode('devname         ' + '1               ' + 'x' + 'y')), null);
});

test('protocol: exit marker wrapping and parsing recovers exact stdout and exit code', () => {
  const marker = '__HDC_RC_00112233deadbeef__';
  const wrapped = buildExitCodeWrappedCommand('echo hello', marker);
  assert.equal(
    wrapped,
    "( echo hello\n); __hdc_rc=$?; printf '\\n" + marker + "%d__HDC_RC_END__\\n' \"$__hdc_rc\""
  );
  // 命令里的 exit 在子 shell 中执行，不影响后面的 rc 输出
  assert.match(buildExitCodeWrappedCommand('sh -c "exit 7"', marker), /^\( sh -c "exit 7"\n\); __hdc_rc=\$\?; printf/);

  function bytesText(text) {
    return proto.utf8Encode(text);
  }
  function tail(rc) {
    return '\n' + marker + String(rc) + RC_END + '\n';
  }

  // 无换行输出 + rc=0：我们注入的引导换行被剥离
  {
    const parsed = parseExitMarker(bytesText('hello' + tail(0)), marker);
    assert.equal(parsed.exitCodeKnown, true);
    assert.equal(parsed.exitCode, 0);
    assert.equal(proto.utf8Decode(parsed.output), 'hello');
  }
  // 原本就以换行结尾的输出：保留它自己的换行
  {
    const parsed = parseExitMarker(bytesText('line1\nline2\n' + tail(0)), marker);
    assert.equal(parsed.exitCode, 0);
    assert.equal(proto.utf8Decode(parsed.output), 'line1\nline2\n');
  }
  // 非 0 退出码 + 中文输出
  {
    const parsed = parseExitMarker(bytesText('错误输出\n' + tail(127)), marker);
    assert.equal(parsed.exitCode, 127);
    assert.equal(parsed.exitCodeKnown, true);
    assert.equal(proto.utf8Decode(parsed.output), '错误输出\n');
  }
  // 输出里碰巧出现同形状文本时，取最后一个（真正的收尾哨兵）
  {
    const fake = '\n' + marker + '99' + RC_END + '\n';
    const parsed = parseExitMarker(bytesText('prefix' + fake + 'real' + tail(3)), marker);
    assert.equal(parsed.exitCode, 3);
    assert.equal(parsed.exitCodeKnown, true);
    assert.equal(proto.utf8Decode(parsed.output), 'prefix' + fake + 'real');
  }
  // 哨兵缺失（命令被 exec / 被信号终止 / daemon 未执行）：不得假成功
  {
    const raw = bytesText('only output');
    const parsed = parseExitMarker(raw, marker);
    assert.equal(parsed.exitCodeKnown, false);
    assert.equal(parsed.exitCode, -1);
    assert.equal(proto.utf8Decode(parsed.output), 'only output');
  }
  // 哨兵格式损坏
  {
    const parsed = parseExitMarker(bytesText('x\n' + marker + 'abc' + RC_END + '\n'), marker);
    assert.equal(parsed.exitCodeKnown, false);
    assert.equal(parsed.exitCode, -1);
  }
});

// =======================================================================================
// 二、会话客户端：握手 / 认证 / 连接错误
// =======================================================================================

test('client: handshake success, diagnostics, and shell frame layout', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon);
  await client.connect();
  assert.equal(client.isConnected, true);
  assert.equal(client.serverVersion, VERSION);
  assert.equal(client.deviceName, 'localhost');
  assert.equal(client.daemonAuthStatus, 'SUCCESS');
  assert.deepEqual(client.serverFeatures, ['heartbeat', 'encrypt_tcp']);
  assert.equal(transports.length, 1);
  assert.equal(transports[0].connectCalls, 1);
  assert.equal(transports[0].connectArgs.host, '127.0.0.1');
  assert.equal(transports[0].connectArgs.port, 8710);

  // 客户端发出的握手帧
  assert.equal(daemon.handshakes.length, 1);
  const hs = daemon.handshakes[0];
  assert.equal(hs.banner, 'OHOS HDC');
  assert.equal(hs.authType, 0);
  assert.equal(hs.connectKey, 'self-hdc');
  assert.equal(hs.version, VERSION);
  assert.notEqual(hs.sessionId, 0);
  assert.equal(daemon.frames[0].channelId, 0);
  assert.equal(daemon.frames[0].command, 1);

  // shell
  daemon.shellHandler = (req, d) => d.finish(req, 'hello\n', 0);
  const result = await client.shell('echo hello');
  assert.equal(result.ok, true);
  assert.equal(result.exitCode, 0);
  assert.equal(result.exitCodeKnown, true);
  assert.equal(result.output, 'hello\n');
  assert.equal(result.outputBytes, 6);
  assert.deepEqual(result.notices, []);
  assert.equal(daemon.shellRequests.length, 1);
  const req = daemon.shellRequests[0];
  assert.equal(req.channelId, result.channelId);
  assert.notEqual(req.channelId, 0);
  assert.equal(req.frame.command, 1001);
  assert.ok(req.wrapped.startsWith('( echo hello\n); __hdc_rc=$?; printf'), req.wrapped);
  assert.ok(req.marker !== null);
  // 与 host 一致的 CHANNEL_CLOSE ack：daemon 发 01，客户端回 00
  assert.equal(daemon.closeAcks.length, 1);
  assert.deepEqual(daemon.closeAcks[0], { channelId: req.channelId, payload: [0] });
});

test('client: handshake reply split byte-by-byte and coalesced with channel-0 close', async () => {
  for (const handshakeSplit of [1, 2, 7, 31]) {
    const daemon = new FakeDaemon({ handshakeSplit });
    const { client } = makeClient(daemon);
    await client.connect();
    assert.equal(client.isConnected, true, 'split ' + handshakeSplit);
    assert.equal(client.deviceName, 'localhost');
    daemon.shellHandler = (req, d) => d.finish(req, 'ok' + handshakeSplit, 0);
    const r = await client.shell('echo ok');
    assert.equal(r.ok, true);
    assert.equal(r.output, 'ok' + handshakeSplit);
    await client.close();
  }
});

test('client: auth challenge (authType=PUBLICKEY) -> HDC_AUTH_REQUIRED, no shell sent', async () => {
  const daemon = new FakeDaemon({ auth: 'required' });
  const { client, transports } = makeClient(daemon);
  const err = await expectReject(client.connect(), HdcErrorCode.AuthRequired, /authentication/);
  assert.match(err.message, /does not bypass|not bypass/i);
  assert.match(err.detail, /authType=3/);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
  assert.equal(daemon.handshakes.length, 1);
  assert.equal(daemon.shellRequests.length, 0);
});

test('client: AUTH_OK + daemonauthstatus=DAEMON_UNAUTH -> HDC_AUTH_FAILED with device message', async () => {
  const daemon = new FakeDaemon({ auth: 'unauth' });
  const { client, transports } = makeClient(daemon);
  const err = await expectReject(client.connect(), HdcErrorCode.AuthFailed, /unauthorized/);
  assert.match(err.message, /E000002/);
  assert.match(err.detail, /DAEMON_UNAUTH/);
  assert.equal(client.daemonAuthStatus, 'DAEMON_UNAUTH');
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
  assert.equal(daemon.shellRequests.length, 0);
});

test('client: HS FAILED banner -> HDC_AUTH_FAILED', async () => {
  const daemon = new FakeDaemon({ auth: 'failed-banner' });
  const { client } = makeClient(daemon);
  await expectReject(client.connect(), HdcErrorCode.AuthFailed, /HS FAILED/);
  assert.equal(client.isConnected, false);
});

test('client: unexpected handshake banner -> HDC_HANDSHAKE', async () => {
  const daemon = new FakeDaemon({ auth: 'bad-banner' });
  const { client, transports } = makeClient(daemon);
  await expectReject(client.connect(), HdcErrorCode.Handshake, /banner/);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
});

test('client: handshake timeout -> HDC_TIMEOUT, connection closed, no fake success', async () => {
  const daemon = new FakeDaemon({ silentHandshake: true });
  const { client, transports } = makeClient(daemon, { handshakeTimeoutMs: 60, connectTimeoutMs: 200 });
  const started = Date.now();
  await expectReject(client.connect(), HdcErrorCode.Timeout, /handshake timed out/);
  assert.ok(Date.now() - started >= 40);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
  assert.equal(daemon.shellRequests.length, 0);
});

test('client: TCP connect error -> HDC_CONNECT_FAILED with reason', async () => {
  const daemon = new FakeDaemon();
  daemon.connectError = new Error('ECONNREFUSED 127.0.0.1:8710');
  const { client, transports } = makeClient(daemon);
  const err = await expectReject(client.connect(), HdcErrorCode.ConnectFailed, /ECONNREFUSED/);
  assert.match(err.message, /127\.0\.0\.1:8710/);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
});

test('client: connect timeout is enforced even if the transport never settles', async () => {
  const daemon = new FakeDaemon({ connectHang: true });
  const { client, transports } = makeClient(daemon, { connectTimeoutMs: 50, handshakeTimeoutMs: 200 });
  await expectReject(client.connect(), HdcErrorCode.Timeout, /TCP connect timed out/);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);
});

test('client: concurrent connect() calls share one connection and one handshake', async () => {
  const daemon = new FakeDaemon({ handshakeDelayMs: 20 });
  const { client, transports } = makeClient(daemon);
  await Promise.all([client.connect(), client.connect(), client.connect()]);
  assert.equal(client.isConnected, true);
  assert.equal(transports.length, 1);
  assert.equal(daemon.connections.length, 1);
  assert.equal(daemon.handshakes.length, 1);
});

test('client: custom handshake fields (sessionId/connectKey/version) are sent', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon, { sessionId: 0x00c0ffee, connectKey: 'board-1', version: 'Ver: 9.9.9z' });
  await client.connect();
  assert.equal(daemon.handshakes[0].sessionId, 0x00c0ffee);
  assert.equal(daemon.handshakes[0].connectKey, 'board-1');
  assert.equal(daemon.handshakes[0].version, 'Ver: 9.9.9z');
  // 空版本/缺省 sessionId 的边界：sessionId 必须非 0
  const daemon2 = new FakeDaemon();
  const c2 = makeClient(daemon2).client;
  await c2.connect();
  assert.notEqual(daemon2.handshakes[0].sessionId, 0);
});

// =======================================================================================
// 三、shell 会话：分片输出、退出码、错误与恢复
// =======================================================================================

test('client: shell auto-connects and returns exact fragmented/UTF-8 output with rc', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  const expected = '第一行\nsecond line\n😀 tail';
  daemon.shellHandler = (req, d) => d.finish(req, expected, 0, { chunkSize: 1 });
  const result = await client.shell('printf ...');
  assert.equal(result.ok, true);
  assert.equal(result.exitCode, 0);
  assert.equal(result.exitCodeKnown, true);
  assert.equal(result.output, expected);
  assert.equal(result.outputBytes, proto.utf8Encode(expected).length);
  assert.equal(daemon.connections.length, 1);
  assert.equal(daemon.handshakes.length, 1);
});

test('client: non-zero exit code is a normal result (ok=false), not an exception', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = (req, d) => d.finish(req, 'ls: /nope: No such file or directory\n', 2);
  const r = await client.shell('ls /nope');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, true);
  assert.equal(r.exitCode, 2);
  assert.equal(r.output, 'ls: /nope: No such file or directory\n');
  assert.equal(client.isConnected, true);

  daemon.shellHandler = (req, d) => d.finish(req, '', 7);
  const r2 = await client.shell('sh -c "exit 7"');
  assert.equal(r2.ok, false);
  assert.equal(r2.exitCode, 7);
  assert.equal(r2.exitCodeKnown, true);
  assert.equal(r2.output, '');
  assert.equal(r2.outputBytes, 0);
});

test('client: daemon CHANNEL_CLOSE without sentinel -> exitCodeKnown=false, ok=false (no fake success)', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = (req, d) => {
    d.sendNotice(req, 0, 'debugging is not allowed');
    d.sendOutput(req, proto.utf8Encode('partial stdout\n'));
    d.sendClose(req);
  };
  const r = await client.shell('ls /');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, false);
  assert.equal(r.exitCode, -1);
  assert.equal(r.output, 'partial stdout\n');
  assert.equal(r.notices.length, 1);
  assert.equal(r.notices[0].level, 0);
  assert.equal(r.notices[0].text, 'debugging is not allowed');
  assert.equal(client.isConnected, true);
});

test('client: daemon notice + close without any stdout still reports failure', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = (req, d) => {
    d.sendNotice(req, 0, '[Fail] rejected');
    d.sendClose(req);
  };
  const r = await client.shell('id');
  assert.equal(r.ok, false);
  assert.equal(r.exitCodeKnown, false);
  assert.equal(r.output, '');
  assert.deepEqual(r.notices.map((n) => n.text), ['[Fail] rejected']);
});

test('client: command timeout rejects TIMEOUT with partial output, closes, then reconnects', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon, { commandTimeoutMs: 60, connectTimeoutMs: 300 });
  let first = true;
  daemon.shellHandler = (req, d) => {
    if (first) {
      first = false;
      d.sendOutput(req, proto.utf8Encode('partial-data\n'));
      return; // 永不发结束帧
    }
    d.finish(req, 'recovered\n', 0);
  };
  const err = await expectReject(client.shell('sleep 100'), HdcErrorCode.Timeout, /timed out after 60 ms/);
  assert.match(err.message, /partial-data/);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);

  const r = await client.shell('echo recovered');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'recovered\n');
  assert.equal(daemon.connections.length, 2);
  assert.equal(transports.length, 2);
  assert.equal(transports[1].connectCalls, 1);
});

test('client: cancel() rejects in-flight shell with HDC_CANCELLED and closes the socket; next shell reconnects', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon);
  let calls = 0;
  daemon.shellHandler = (req, d) => {
    calls++;
    if (calls === 1) {
      d.sendOutput(req, proto.utf8Encode('before-cancel\n'));
      return; // hang
    }
    d.finish(req, 'after-cancel\n', 0);
  };
  const pending = client.shell('sleep 100');
  await wait(20);
  assert.equal(daemon.shellRequests.length, 1);
  await client.cancel();
  await expectReject(pending, HdcErrorCode.Cancelled);
  assert.equal(client.isConnected, false);
  assert.equal(transports[0].closed, true);

  const r = await client.shell('echo after-cancel');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'after-cancel\n');
  assert.equal(daemon.connections.length, 2);
});

test('client: close() during in-flight shell rejects CANCELLED; repeated close is safe', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = () => {};
  const pending = client.shell('sleep 100');
  await wait(10);
  await client.close();
  await expectReject(pending, HdcErrorCode.Cancelled, /closed/);
  await client.close();
  assert.equal(client.isConnected, false);
  // 关闭后可再次使用（自动重连 + 握手）
  daemon.shellHandler = (req, d) => d.finish(req, 'fresh\n', 0);
  const r = await client.shell('echo fresh');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'fresh\n');
});

test('client: peer close mid-command -> HDC_CONNECTION_CLOSED, next shell reconnects', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  let calls = 0;
  daemon.shellHandler = (req, d) => {
    calls++;
    if (calls === 1) {
      d.sendOutput(req, proto.utf8Encode('half\n'));
      req.conn.transport.peerClose('simulated reset');
      return;
    }
    d.finish(req, 'again\n', 0);
  };
  const err = await expectReject(client.shell('long'), HdcErrorCode.ConnectionClosed, /simulated reset/);
  assert.match(err.message, /connection closed/i);
  assert.equal(client.isConnected, false);
  assert.equal(client.lastCloseReason, 'simulated reset');
  const r = await client.shell('echo again');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'again\n');
  assert.equal(daemon.connections.length, 2);
});

test('client: malformed frame during shell -> HDC_PROTOCOL, closes, next shell reconnects', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon);
  let calls = 0;
  daemon.shellHandler = (req, d) => {
    calls++;
    if (calls === 1) {
      // 绕过 daemon 的帧编码，直接往客户端 TCP 流里写坏 magic 的原始字节（模拟串流/代理损坏）
      req.conn.transport.deliverBytes(new Uint8Array([0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b]));
      return;
    }
    d.finish(req, 'clean\n', 0);
  };
  await expectReject(client.shell('bad'), HdcErrorCode.Protocol, /magic/);
  assert.equal(transports[0].closed, true);
  const r = await client.shell('echo clean');
  assert.equal(r.ok, true);
  assert.equal(r.output, 'clean\n');
  assert.equal(daemon.connections.length, 2);
});

test('client: unexpected command on active channel -> HDC_UNEXPECTED_COMMAND', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = (req, d) => {
    d.sendFrame(req.conn, req.channelId, 9999, proto.utf8Encode('what'));
  };
  await expectReject(client.shell('id'), HdcErrorCode.UnexpectedCommand, /9999/);
  assert.equal(client.isConnected, false);
});

test('client: output limit -> HDC_OUTPUT_LIMIT and socket closed', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon);
  daemon.shellHandler = (req, d) => d.finish(req, 'x'.repeat(300), 0);
  await expectReject(client.shell('big', { maxOutputBytes: 64 }), HdcErrorCode.OutputLimit, /exceeded 64/);
  assert.equal(transports[0].closed, true);
  assert.equal(client.isConnected, false);
});

test('client: BUSY when a second shell is started while one is in flight', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  await client.connect();
  let release = null;
  daemon.shellHandler = (req, d) => {
    release = () => d.finish(req, 'first-done\n', 0);
  };
  const first = client.shell('first');
  await wait(10);
  await expectReject(client.shell('second'), HdcErrorCode.Busy, /already in flight/);
  assert.equal(daemon.shellRequests.length, 1);
  assert.ok(release !== null);
  release();
  const r = await first;
  assert.equal(r.ok, true);
  assert.equal(r.output, 'first-done\n');
  // 前一条结束后可以继续
  daemon.shellHandler = (req, d) => d.finish(req, 'second-done\n', 0);
  const r2 = await client.shell('second');
  assert.equal(r2.ok, true);
  assert.equal(r2.output, 'second-done\n');
});

test('client: empty/whitespace command and bad options -> HDC_INVALID_ARGUMENT', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  await client.connect();
  await expectReject(client.shell(''), HdcErrorCode.InvalidArgument, /non-empty/);
  await expectReject(client.shell('   \n\t'), HdcErrorCode.InvalidArgument);
  await expectReject(client.shell('id', { timeoutMs: 0 }), HdcErrorCode.InvalidArgument, /timeoutMs/);
  await expectReject(client.shell('id', { maxOutputBytes: -1 }), HdcErrorCode.InvalidArgument, /maxOutputBytes/);
  assert.equal(daemon.shellRequests.length, 0);

  expectThrowsCode(() => makeClient(new FakeDaemon(), { port: 0 }).client, HdcErrorCode.InvalidArgument, /port/);
  expectThrowsCode(() => makeClient(new FakeDaemon(), { port: 70000 }).client, HdcErrorCode.InvalidArgument, /port/);
  expectThrowsCode(() => makeClient(new FakeDaemon(), { connectTimeoutMs: 0 }).client,
    HdcErrorCode.InvalidArgument, /connectTimeoutMs/);
  expectThrowsCode(() => new HdcShellClient({}, undefined), HdcErrorCode.NoTransport);
});

test('client: stale frames for an old channel are ignored; sequential channels are distinct', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  await client.connect();
  daemon.shellHandler = (req, d) => d.finish(req, 'one\n', 0);
  const r1 = await client.shell('echo one');
  daemon.shellHandler = (req, d) => {
    // 收到新命令时先伪造一条旧 channel 的 ECHO_RAW（daemon 极少会这样，但客户端必须不串台）
    const oldChannel = r1.channelId;
    d.sendFrame(req.conn, oldChannel, 10, proto.utf8Encode('STALE-OLD-CHANNEL\n'));
    d.finish(req, 'two\n', 0);
  };
  const r2 = await client.shell('echo two');
  assert.equal(r2.ok, true);
  assert.equal(r2.output, 'two\n');
  assert.notEqual(r1.channelId, r2.channelId);
  assert.equal(daemon.shellRequests.length, 2);
  assert.notEqual(daemon.shellRequests[0].channelId, daemon.shellRequests[1].channelId);
});

test('client: CHANNEL_CLOSE payload > 1 is acked with payload-1; zero is not acked', async () => {
  const daemon = new FakeDaemon();
  const { client } = makeClient(daemon);
  daemon.shellHandler = (req, d) => d.finish(req, 'a\n', 0, { closePayload: new Uint8Array([2]) });
  await client.shell('echo a');
  assert.equal(daemon.closeAcks.length, 1);
  assert.deepEqual(daemon.closeAcks[0].payload, [1]);

  daemon.closeAcks.length = 0;
  daemon.shellHandler = (req, d) => d.finish(req, 'b\n', 0, { closePayload: new Uint8Array([0]) });
  const r = await client.shell('echo b');
  assert.equal(r.ok, true);
  assert.equal(daemon.closeAcks.length, 0);
});

test('client: multiple sequential commands reuse one connection and handshake', async () => {
  const daemon = new FakeDaemon();
  const { client, transports } = makeClient(daemon);
  daemon.shellHandler = (req, d) => d.finish(req, 'out:' + daemon.shellRequests.length + '\n', 0);
  const results = [];
  for (let i = 0; i < 5; i++) {
    results.push(await client.shell('echo ' + i));
  }
  assert.deepEqual(results.map((r) => r.output), ['out:1\n', 'out:2\n', 'out:3\n', 'out:4\n', 'out:5\n']);
  assert.equal(transports.length, 1);
  assert.equal(daemon.connections.length, 1);
  assert.equal(daemon.handshakes.length, 1);
  assert.equal(daemon.shellRequests.length, 5);
  assert.equal(new Set(daemon.shellRequests.map((r) => r.channelId)).size, 5);
});
