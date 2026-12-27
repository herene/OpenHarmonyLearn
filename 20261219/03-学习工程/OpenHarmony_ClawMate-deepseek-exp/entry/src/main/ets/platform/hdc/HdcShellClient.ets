// Self-HDC 会话客户端（纯逻辑，不 import 任何 @ohos.* / Node 模块）。
//
// 职责：
//  1. TCP 连接 + SessionHandShake 握手（authType=AUTH_NONE 发起）与会话鉴权结论判定；
//  2. 在一条连接上用 CMD_UNITY_EXECUTE(1001) 顺序执行 shell 命令，按 channelId 路由
//     CMD_KERNEL_ECHO_RAW(10) 输出 / CMD_KERNEL_ECHO(8) 通知 / CMD_KERNEL_CHANNEL_CLOSE(2) 结束；
//  3. 通过命令包裹恢复远端退出码（协议本身不传退出码，见 README 的说明）；
//  4. 超时、取消、断线、输出超限的边界：全部 reject 为 HdcError，并丢弃当前连接；
//     下一次 shell() 自动重新 connect + handshake。
//
// 协议依据与实测记录详见 HdcProtocol.ets 顶部注释与同目录 README.md。

import { HdcError, HdcErrorCode } from './HdcError';
import { HdcTransport, HdcTransportFactory } from './HdcTransport';
import {
  HdcAuthType,
  HdcCommand,
  HdcFrame,
  HdcFrameDecoder,
  HdcHandshake,
  HDC_AUTH_STATUS_SUCCESS,
  HDC_DEFAULT_HOST,
  HDC_DEFAULT_PORT,
  HDC_DEFAULT_VERSION,
  HDC_HANDSHAKE_BANNER,
  HDC_HANDSHAKE_FAILED_BANNER,
  HDC_TLV_AUTHSTATUS,
  HDC_TLV_AUTHTYPE,
  HDC_TLV_DEVNAME,
  HDC_TLV_EMGMSG,
  HDC_TLV_SUPPORT_FEATURES,
  HDC_DEFAULT_MAX_FRAME_PAYLOAD,
  asciiDecode,
  concatBytes,
  decodeHandshake,
  encodeFrame,
  encodeHandshakePayload,
  indexOfBytes,
  utf8Decode,
  utf8Encode
} from './HdcProtocol';

export const HDC_EXIT_MARKER_END: string = '__HDC_RC_END__';
export const HDC_DEFAULT_CONNECT_TIMEOUT_MS: number = 3000;
export const HDC_DEFAULT_HANDSHAKE_TIMEOUT_MS: number = 5000;
export const HDC_DEFAULT_COMMAND_TIMEOUT_MS: number = 30000;
export const HDC_DEFAULT_MAX_OUTPUT_BYTES: number = 32 * 1024 * 1024;

/** HdcShellClient 构造参数。host/port 默认 127.0.0.1:8710（App 内直连板端 hdcd）。 */
export interface HdcShellOptions {
  host?: string;
  port?: number;
  connectTimeoutMs?: number;
  handshakeTimeoutMs?: number;
  commandTimeoutMs?: number;
  /** 握手 version 字段；默认 "Ver: 3.2.0c"（实测设备版本）。 */
  version?: string;
  /** 握手 connectKey 字段；仅作为会话标识，不参与本客户端的路由。 */
  connectKey?: string;
  /** 固定 sessionId；默认每次连接随机生成非 0 uint32。 */
  sessionId?: number;
  maxFramePayloadBytes?: number;
  maxOutputBytes?: number;
}

/** 每次 shell() 调用可覆盖的参数。 */
export interface HdcShellRunOptions {
  timeoutMs?: number;
  maxOutputBytes?: number;
}

/** CMD_KERNEL_ECHO 通知（daemon 的 [Fail]/[Info] 等消息，不代表 stdout）。 */
export interface HdcNotice {
  /** 0=MSG_FAIL, 1=MSG_INFO, 2=MSG_OK（src/common/define_enum.h MessageLevel）。 */
  level: number;
  text: string;
}

/**
 * shell() 的正常返回（命令在通道上跑完，daemon 发出了 CHANNEL_CLOSE）。
 * 注意：协议层不传退出码，exitCode 由本客户端包裹命令后附带的哨兵恢复：
 *  - exitCodeKnown=true：exitCode 为远端 shell 的 $?（0..255），ok=(exitCode===0)；
 *  - exitCodeKnown=false（如命令含 exec/被信号终止/daemon 未执行而直接关通道）：
 *    exitCode=-1，ok=false，output 为已收到的全部字节。此时绝不会假装成功。
 */
export interface ShellResult {
  ok: boolean;
  output: string;
  /** output 的 UTF-8 字节数（哨兵已剥离）。 */
  outputBytes: number;
  exitCode: number;
  exitCodeKnown: boolean;
  notices: HdcNotice[];
  channelId: number;
  durationMs: number;
  /** 预留给未来流式截断；当前输出超限直接抛 HDC_OUTPUT_LIMIT，不会返回截断结果。 */
  truncated: boolean;
}

interface ResolvedHdcShellOptions {
  host: string;
  port: number;
  connectTimeoutMs: number;
  handshakeTimeoutMs: number;
  commandTimeoutMs: number;
  version: string;
  connectKey: string;
  sessionId: number;
  maxFramePayloadBytes: number;
  maxOutputBytes: number;
}

interface HandshakeWaiter {
  resolve: (value: HdcHandshake) => void;
  reject: (error: HdcError) => void;
  timer: number;
}

interface CommandWaiter {
  channelId: number;
  chunks: Uint8Array[];
  byteCount: number;
  notices: HdcNotice[];
  timer: number;
  startedAt: number;
  maxOutputBytes: number;
  marker: string;
  resolve: (value: ShellResult) => void;
  reject: (error: HdcError) => void;
}

export interface ExitMarkerParse {
  exitCode: number;
  exitCodeKnown: boolean;
  /** 哨兵之前的命令输出字节；哨兵缺失时为全部原始字节。 */
  output: Uint8Array;
}

function errorText(err: Object | null | undefined): string {
  if (err === null || err === undefined) {
    return 'unknown error';
  }
  const e = err as Error;
  if (e.message !== undefined && e.message !== null && e.message !== '') {
    return e.message;
  }
  return 'unknown error';
}

function randomUint32(): number {
  return Math.floor(Math.random() * 0x100000000) >>> 0;
}

function hex32(value: number): string {
  let s = (value >>> 0).toString(16);
  while (s.length < 8) {
    s = '0' + s;
  }
  return s;
}

function positiveNumber(value: number, what: string): number {
  if (!Number.isFinite(value) || value <= 0) {
    throw new HdcError(HdcErrorCode.InvalidArgument, what + ' must be a positive number, got ' + String(value));
  }
  return value;
}

function resolveOptions(options: HdcShellOptions): ResolvedHdcShellOptions {
  const host = options.host !== undefined && options.host.length > 0 ? options.host : HDC_DEFAULT_HOST;
  const port = options.port !== undefined ? options.port : HDC_DEFAULT_PORT;
  if (!Number.isFinite(port) || Math.floor(port) !== port || port < 1 || port > 65535) {
    throw new HdcError(HdcErrorCode.InvalidArgument, 'port must be an integer in 1..65535, got ' + String(port));
  }
  const connectTimeoutMs = positiveNumber(options.connectTimeoutMs !== undefined ?
    options.connectTimeoutMs : HDC_DEFAULT_CONNECT_TIMEOUT_MS, 'connectTimeoutMs');
  const handshakeTimeoutMs = positiveNumber(options.handshakeTimeoutMs !== undefined ?
    options.handshakeTimeoutMs : HDC_DEFAULT_HANDSHAKE_TIMEOUT_MS, 'handshakeTimeoutMs');
  const commandTimeoutMs = positiveNumber(options.commandTimeoutMs !== undefined ?
    options.commandTimeoutMs : HDC_DEFAULT_COMMAND_TIMEOUT_MS, 'commandTimeoutMs');
  const maxFramePayloadBytes = positiveNumber(options.maxFramePayloadBytes !== undefined ?
    options.maxFramePayloadBytes : HDC_DEFAULT_MAX_FRAME_PAYLOAD, 'maxFramePayloadBytes');
  const maxOutputBytes = positiveNumber(options.maxOutputBytes !== undefined ?
    options.maxOutputBytes : HDC_DEFAULT_MAX_OUTPUT_BYTES, 'maxOutputBytes');
  const version = options.version !== undefined ? options.version : HDC_DEFAULT_VERSION;
  const connectKey = options.connectKey !== undefined ? options.connectKey : 'self-hdc';
  const sessionId = options.sessionId !== undefined ? (options.sessionId >>> 0) : 0;
  return {
    host: host,
    port: port,
    connectTimeoutMs: connectTimeoutMs,
    handshakeTimeoutMs: handshakeTimeoutMs,
    commandTimeoutMs: commandTimeoutMs,
    version: version,
    connectKey: connectKey,
    sessionId: sessionId,
    maxFramePayloadBytes: maxFramePayloadBytes,
    maxOutputBytes: maxOutputBytes
  };
}

/**
 * 把用户命令包成可回传退出码的 shell 片段。
 * 以子 shell `( ... )` 执行：命令里的 `exit N` 只退出子 shell，后面的 $? 与 printf 仍会执行。
 * 输出前不追加任何内容；随后 printf 以 "\n" + marker + "<rc>" + END + "\n" 收尾，
 * 解析时把 marker 前那一个我们自己加的 "\n" 去掉，得到与原始 stdout 完全一致的 output。
 */
export function buildExitCodeWrappedCommand(command: string, marker: string): string {
  return '( ' + command + '\n); __hdc_rc=$?; printf \'\\n' + marker + '%d' + HDC_EXIT_MARKER_END +
    '\\n\' "$__hdc_rc"';
}

/**
 * 从通道输出字节里剥离退出码哨兵。哨兵格式固定，marker 由调用方随机生成。
 * 找不到合法哨兵 => exitCodeKnown=false / exitCode=-1 / output=原始全部字节。
 */
export function parseExitMarker(bytes: Uint8Array, marker: string): ExitMarkerParse {
  const prefix = utf8Encode('\n' + marker);
  let last = -1;
  let search = 0;
  while (search <= bytes.length - prefix.length) {
    const found = indexOfBytes(bytes, prefix, search);
    if (found < 0) {
      break;
    }
    last = found;
    search = found + 1;
  }
  if (last < 0) {
    return { exitCode: -1, exitCodeKnown: false, output: bytes };
  }
  const tailStart = last + prefix.length;
  const tailLen = Math.min(bytes.length - tailStart, 48);
  const tail = asciiDecode(bytes, tailStart, tailLen);
  const endIdx = tail.indexOf(HDC_EXIT_MARKER_END);
  if (endIdx <= 0) {
    return { exitCode: -1, exitCodeKnown: false, output: bytes };
  }
  const digits = tail.substring(0, endIdx);
  for (let i = 0; i < digits.length; i++) {
    const c = digits.charCodeAt(i);
    if (c < 0x30 || c > 0x39) {
      return { exitCode: -1, exitCodeKnown: false, output: bytes };
    }
  }
  const rc = parseInt(digits, 10);
  if (!Number.isFinite(rc) || rc < 0 || rc > 255) {
    return { exitCode: -1, exitCodeKnown: false, output: bytes };
  }
  return { exitCode: rc, exitCodeKnown: true, output: bytes.slice(0, last) };
}

/**
 * 一条到板端 hdcd 的 Self-HDC 会话（可跨多条 shell 命令复用；出错后自动重连）。
 *
 * 典型用法：
 *   const client = new HdcShellClient({ host:'127.0.0.1', port:8710 }, () => new HdcTcpTransport());
 *   const r = await client.shell('id');            // 自动 connect + handshake + 执行
 *   if (!r.ok) { ... r.output / r.notices ... }     // 非 0 退出码是正常返回，不是抛异常
 *   await client.cancel();                          // 终止在途命令，reject 为 HDC_CANCELLED
 *
 * 并发：同一时刻只允许一条在途 shell（否则 HDC_BUSY）。超时/取消/协议错误/断线都会关闭连接，
 * 并把在途 Promise reject 为对应 HdcError；下一次 shell() 重新 connect + handshake。
 */
export class HdcShellClient {
  private readonly options: ResolvedHdcShellOptions;
  private readonly transportFactory: HdcTransportFactory;
  private transport: HdcTransport | null = null;
  private decoder: HdcFrameDecoder;
  private state: string = 'idle';
  private connecting: Promise<void> | null = null;
  private pendingHandshake: HandshakeWaiter | null = null;
  private activeCommand: CommandWaiter | null = null;
  private suppressClose: boolean = false;
  private cancelEpoch: number = 0;
  private lastFailure: HdcError | null = null;
  private channelCounter: number = 0;
  private nonceCounter: number = 0;
  private shellBusy: boolean = false;
  private serverVersionValue: string = '';
  private deviceNameValue: string = '';
  private serverFeaturesValue: string[] = [];
  private daemonAuthStatusValue: string = '';
  private lastCloseReasonValue: string = '';

  constructor(options: HdcShellOptions, transportFactory: HdcTransportFactory) {
    this.options = resolveOptions(options);
    if (transportFactory === undefined || transportFactory === null) {
      throw new HdcError(HdcErrorCode.NoTransport,
        'HdcShellClient requires a transport factory (e.g. () => new HdcTcpTransport())');
    }
    this.transportFactory = transportFactory;
    this.decoder = new HdcFrameDecoder({ maxPayloadBytes: this.options.maxFramePayloadBytes });
    this.channelCounter = (randomUint32() % 0x3FFFFFFF) + 1;
    this.nonceCounter = randomUint32();
  }

  /** 当前是否已完成握手、可立即发命令。 */
  get isConnected(): boolean {
    return this.state === 'ready';
  }

  /** 握手响应里的 daemon version（仅诊断用；未知为空串）。 */
  get serverVersion(): string {
    return this.serverVersionValue;
  }

  /** 握手 TLV devname（仅诊断用；未知为空串）。 */
  get deviceName(): string {
    return this.deviceNameValue;
  }

  /** 握手 TLV supportfeatures 拆出的列表（仅诊断用）。 */
  get serverFeatures(): string[] {
    return this.serverFeaturesValue;
  }

  /** 握手 TLV daemonauthstatus（实测设备为 SUCCESS；未知为空串）。 */
  get daemonAuthStatus(): string {
    return this.daemonAuthStatusValue;
  }

  get lastCloseReason(): string {
    return this.lastCloseReasonValue;
  }

  /** 建立 TCP 连接并完成握手；已连接时直接 resolve；并发调用共享同一次连接尝试。 */
  connect(): Promise<void> {
    if (this.state === 'ready') {
      return Promise.resolve();
    }
    if (this.connecting !== null) {
      return this.connecting;
    }
    const p = this.doConnect();
    this.connecting = p;
    p.then((): void => {
      if (this.connecting === p) {
        this.connecting = null;
      }
    }, (): void => {
      if (this.connecting === p) {
        this.connecting = null;
      }
    });
    return p;
  }

  /**
   * 执行一条 shell 命令（等价于 `hdc shell <command>` 的一次性命令通道）。
   * 命令非 0 退出不是异常：返回 ok=false / exitCode；只有连接/协议/超时/取消等才 reject。
   * 空命令抛 HDC_INVALID_ARGUMENT；并发调用抛 HDC_BUSY。
   */
  async shell(command: string, runOptions?: HdcShellRunOptions): Promise<ShellResult> {
    if (typeof command !== 'string' || command.trim().length === 0) {
      throw new HdcError(HdcErrorCode.InvalidArgument, 'HDC shell command must be a non-empty string');
    }
    if (this.shellBusy) {
      throw new HdcError(HdcErrorCode.Busy, 'another HDC shell command is already in flight');
    }
    this.shellBusy = true;
    try {
      if (this.state !== 'ready') {
        await this.connect();
      }
      const transport = this.transport;
      if (this.state !== 'ready' || transport === null) {
        throw new HdcError(HdcErrorCode.ConnectionClosed, 'HDC connection is not ready');
      }
      if (this.activeCommand !== null) {
        throw new HdcError(HdcErrorCode.Busy, 'another HDC shell command is already in flight');
      }
      const timeoutMs = runOptions !== undefined && runOptions.timeoutMs !== undefined ?
        runOptions.timeoutMs : this.options.commandTimeoutMs;
      const maxOutputBytes = runOptions !== undefined && runOptions.maxOutputBytes !== undefined ?
        runOptions.maxOutputBytes : this.options.maxOutputBytes;
      positiveNumber(timeoutMs, 'timeoutMs');
      positiveNumber(maxOutputBytes, 'maxOutputBytes');

      const channelId = this.nextChannelId();
      const marker = '__HDC_RC_' + hex32(randomUint32()) + hex32(this.nextNonce()) + '__';
      const wrapped = buildExitCodeWrappedCommand(command, marker);
      const frame = encodeFrame(channelId, HdcCommand.UnityExecute, utf8Encode(wrapped));

      let resolveCmd: (value: ShellResult) => void = (_v: ShellResult): void => {};
      let rejectCmd: (error: HdcError) => void = (_e: HdcError): void => {};
      const promise = new Promise<ShellResult>((resolve, reject) => {
        resolveCmd = resolve;
        rejectCmd = reject;
      });
      const waiter: CommandWaiter = {
        channelId: channelId,
        chunks: [],
        byteCount: 0,
        notices: [],
        timer: -1,
        startedAt: Date.now(),
        maxOutputBytes: maxOutputBytes,
        marker: marker,
        resolve: resolveCmd,
        reject: rejectCmd
      };
      this.activeCommand = waiter;
      const waitMs = Math.min(timeoutMs, 0x7FFFFFFF);
      waiter.timer = setTimeout((): void => {
        if (this.activeCommand !== waiter) {
          return;
        }
        this.activeCommand = null;
        clearTimeout(waiter.timer);
        let message = 'HDC shell command timed out after ' + String(timeoutMs) + ' ms (channel ' +
          String(channelId) + ')';
        const partial = this.partialOutputText(waiter);
        if (partial.length > 0) {
          message += '; partial output: ' + partial;
        }
        waiter.reject(new HdcError(HdcErrorCode.Timeout, message));
        this.discardTransport(transport);
      }, waitMs);

      try {
        await transport.send(frame);
      } catch (sendErr) {
        if (this.activeCommand === waiter) {
          this.activeCommand = null;
          clearTimeout(waiter.timer);
          const mapped = sendErr instanceof HdcError ? sendErr :
            new HdcError(HdcErrorCode.ConnectionClosed,
              'failed to send HDC shell command: ' + errorText(sendErr));
          waiter.reject(mapped);
          this.releaseTransport(transport);
        }
      }
      return await promise;
    } finally {
      this.shellBusy = false;
    }
  }

  /** 取消在途操作（握手或命令），reject 为 HDC_CANCELLED，并关闭当前连接。可重复调用。 */
  async cancel(): Promise<void> {
    await this.shutdown(HdcErrorCode.Cancelled, 'HDC operation cancelled by caller');
  }

  /** 关闭客户端并释放连接；在途操作 reject 为 HDC_CANCELLED。可重复调用。 */
  async close(): Promise<void> {
    await this.shutdown(HdcErrorCode.Cancelled, 'HDC client closed');
  }

  // ------------------------------ 内部实现 ------------------------------

  private async shutdown(code: HdcErrorCode, message: string): Promise<void> {
    this.cancelEpoch++;
    this.connecting = null;
    const error = new HdcError(code, message);
    if (this.pendingHandshake !== null) {
      const waiter = this.pendingHandshake;
      this.pendingHandshake = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
    if (this.activeCommand !== null) {
      const waiter = this.activeCommand;
      this.activeCommand = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
    this.suppressClose = true;
    this.state = 'closed';
    const transport = this.transport;
    this.transport = null;
    if (transport !== null) {
      try {
        await transport.close();
      } catch (closeErr) {
        // 关闭失败不影响调用方；连接对象已丢弃，下次调用会新建 transport。
      }
    }
  }

  private async doConnect(): Promise<void> {
    this.lastFailure = null;
    this.suppressClose = false;
    this.lastCloseReasonValue = '';
    const epoch = this.cancelEpoch;
    const transport = this.transportFactory();
    this.transport = transport;
    this.decoder = new HdcFrameDecoder({ maxPayloadBytes: this.options.maxFramePayloadBytes });
    this.state = 'connecting';
    transport.setCallbacks(
      (chunk: Uint8Array): void => {
        if (this.transport === transport) {
          this.handleChunk(chunk);
        }
      },
      (reason: string): void => {
        if (this.transport === transport) {
          this.handleTransportClose(reason);
        }
      }
    );

    const host = this.options.host;
    const port = this.options.port;
    const connectMs = this.options.connectTimeoutMs;
    let connectTimer = -1;
    const connectTimeout = new Promise<void>((_resolve, reject) => {
      connectTimer = setTimeout((): void => {
        reject(new HdcError(HdcErrorCode.Timeout,
          'HDC TCP connect timed out after ' + String(connectMs) + ' ms to ' + host + ':' + String(port)));
      }, connectMs);
    });
    try {
      await Promise.race([transport.connect(host, port, connectMs), connectTimeout]);
    } catch (connectErr) {
      clearTimeout(connectTimer);
      let mapped: HdcError;
      if (this.cancelEpoch !== epoch) {
        mapped = new HdcError(HdcErrorCode.Cancelled, 'HDC connect cancelled');
      } else if (connectErr instanceof HdcError) {
        mapped = connectErr;
      } else {
        mapped = new HdcError(HdcErrorCode.ConnectFailed,
          'HDC TCP connect to ' + host + ':' + String(port) + ' failed: ' + errorText(connectErr));
      }
      this.releaseTransport(transport);
      throw mapped;
    }
    clearTimeout(connectTimer);
    if (this.cancelEpoch !== epoch) {
      this.releaseTransport(transport);
      throw new HdcError(HdcErrorCode.Cancelled, 'HDC connect cancelled');
    }
    if (this.transport !== transport || this.state === 'closed') {
      const reason = this.lastCloseReasonValue.length > 0 ? ': ' + this.lastCloseReasonValue : '';
      this.releaseTransport(transport);
      throw new HdcError(HdcErrorCode.ConnectionClosed, 'HDC connection closed during connect' + reason);
    }

    // ---- session handshake (channel 0, command CMD_KERNEL_HANDSHAKE) ----
    this.state = 'handshaking';
    let resolveHs: (value: HdcHandshake) => void = (_v: HdcHandshake): void => {};
    let rejectHs: (error: HdcError) => void = (_e: HdcError): void => {};
    const handshakePromise = new Promise<HdcHandshake>((resolve, reject) => {
      resolveHs = resolve;
      rejectHs = reject;
    });
    const waiter: HandshakeWaiter = { resolve: resolveHs, reject: rejectHs, timer: -1 };
    this.pendingHandshake = waiter;
    const hsMs = this.options.handshakeTimeoutMs;
    waiter.timer = setTimeout((): void => {
      if (this.pendingHandshake !== waiter) {
        return;
      }
      this.pendingHandshake = null;
      waiter.reject(new HdcError(HdcErrorCode.Timeout,
        'HDC handshake timed out after ' + String(hsMs) + ' ms'));
      this.discardTransport(transport);
    }, Math.min(hsMs, 0x7FFFFFFF));

    const sessionId = this.options.sessionId !== 0 ? this.options.sessionId : this.makeSessionId();
    const payload = encodeHandshakePayload({
      banner: HDC_HANDSHAKE_BANNER,
      authType: HdcAuthType.None,
      sessionId: sessionId,
      connectKey: this.options.connectKey,
      buf: new Uint8Array(0),
      version: this.options.version
    });
    try {
      await transport.send(encodeFrame(0, HdcCommand.KernelHandshake, payload));
      const handshake = await handshakePromise;
      // 先看认证结论：需要认证 / 被拒绝时抛 AuthRequired / AuthFailed，不继续发命令。
      this.applyHandshakeAuth(handshake);
      if (this.transport !== transport || this.state === 'closed') {
        throw new HdcError(HdcErrorCode.ConnectionClosed, 'HDC connection closed during handshake');
      }
      if (this.lastFailure !== null) {
        throw new HdcError(HdcErrorCode.Protocol, 'HDC handshake failed before completion; reconnect required');
      }
      if (this.cancelEpoch !== epoch) {
        throw new HdcError(HdcErrorCode.Cancelled, 'HDC connect cancelled');
      }
      this.state = 'ready';
    } catch (hsErr) {
      if (this.pendingHandshake !== null) {
        clearTimeout(this.pendingHandshake.timer);
        this.pendingHandshake = null;
      }
      const mapped = hsErr instanceof HdcError ? hsErr :
        new HdcError(HdcErrorCode.Handshake, 'HDC handshake failed: ' + errorText(hsErr));
      this.releaseTransport(transport);
      throw mapped;
    }
  }

  private makeSessionId(): number {
    const mixed = (randomUint32() ^ (Date.now() & 0xFFFFFFFF)) >>> 0;
    return mixed === 0 ? 1 : mixed;
  }

  private nextChannelId(): number {
    this.channelCounter = (this.channelCounter + 1) >>> 0;
    if (this.channelCounter === 0 || this.channelCounter > 0xFFFFFFF0) {
      this.channelCounter = 1;
    }
    return this.channelCounter;
  }

  private nextNonce(): number {
    this.nonceCounter = (this.nonceCounter + 1) >>> 0;
    return this.nonceCounter;
  }

  /**
   * 解析并判定握手鉴权结果：
   *  - banner="HS FAILED" -> AuthFailed
   *  - authType=AUTH_OK(4)：若 TLV daemonauthstatus 存在且 != "SUCCESS" -> AuthFailed（带 emgmsg）
   *  - authType=PUBLICKEY(3)/SIGNATURE(2)/TLS_PSK(6)/TOKEN(1) -> AuthRequired（本客户端不实现）
   *  - 其它 -> Handshake
   */
  private applyHandshakeAuth(handshake: HdcHandshake): void {
    this.serverVersionValue = handshake.version;
    this.deviceNameValue = '';
    this.serverFeaturesValue = [];
    this.daemonAuthStatusValue = '';
    let emgmsg = '';
    let authtypeTag = '';
    if (handshake.tlv !== null) {
      const devname = handshake.tlv.get(HDC_TLV_DEVNAME);
      if (devname !== undefined) {
        this.deviceNameValue = devname;
      }
      const emg = handshake.tlv.get(HDC_TLV_EMGMSG);
      if (emg !== undefined) {
        emgmsg = emg;
      }
      const authstatus = handshake.tlv.get(HDC_TLV_AUTHSTATUS);
      if (authstatus !== undefined) {
        this.daemonAuthStatusValue = authstatus;
      }
      const authTypeTag = handshake.tlv.get(HDC_TLV_AUTHTYPE);
      if (authTypeTag !== undefined) {
        authtypeTag = authTypeTag;
      }
      const features = handshake.tlv.get(HDC_TLV_SUPPORT_FEATURES);
      if (features !== undefined && features.length > 0) {
        this.serverFeaturesValue = features.split(',');
      }
    }
    if (handshake.banner === HDC_HANDSHAKE_FAILED_BANNER) {
      throw new HdcError(HdcErrorCode.AuthFailed,
        'device rejected HDC handshake (HS FAILED)' + (emgmsg.length > 0 ? ': ' + emgmsg : ''), emgmsg);
    }
    if (handshake.authType === HdcAuthType.Ok) {
      if (this.daemonAuthStatusValue.length > 0 &&
        this.daemonAuthStatusValue !== HDC_AUTH_STATUS_SUCCESS) {
        const detail = 'daemonauthstatus=' + this.daemonAuthStatusValue +
          (emgmsg.length > 0 ? '; emgmsg=' + emgmsg : '');
        throw new HdcError(HdcErrorCode.AuthFailed,
          'device rejected HDC auth: ' + (emgmsg.length > 0 ? emgmsg : this.daemonAuthStatusValue), detail);
      }
      return;
    }
    if (handshake.authType === HdcAuthType.PublicKey || handshake.authType === HdcAuthType.Signature ||
      handshake.authType === HdcAuthType.SslTlsPsk || handshake.authType === HdcAuthType.Token) {
      let name = 'UNKNOWN';
      if (handshake.authType === HdcAuthType.PublicKey) {
        name = 'PUBLICKEY';
      } else if (handshake.authType === HdcAuthType.Signature) {
        name = 'SIGNATURE';
      } else if (handshake.authType === HdcAuthType.SslTlsPsk) {
        name = 'SSL_TLS_PSK';
      } else if (handshake.authType === HdcAuthType.Token) {
        name = 'TOKEN';
      }
      const detail = 'authType=' + String(handshake.authType) +
        (authtypeTag.length > 0 ? '; authtype=' + authtypeTag : '') +
        (emgmsg.length > 0 ? '; emgmsg=' + emgmsg : '');
      throw new HdcError(HdcErrorCode.AuthRequired,
        'device requires HDC authentication (authType=' + String(handshake.authType) + ' ' + name +
        '); Self-HDC only supports the course device auth-bypass mode (const.hdc.secure=0). ' +
        'This client does not bypass or fake device authorization.' +
        (emgmsg.length > 0 ? ' Device message: ' + emgmsg : ''), detail);
    }
    if (handshake.authType === HdcAuthType.Fail) {
      throw new HdcError(HdcErrorCode.AuthFailed,
        'device reported HDC auth failure (authType=FAIL)' + (emgmsg.length > 0 ? ': ' + emgmsg : ''), emgmsg);
    }
    throw new HdcError(HdcErrorCode.Handshake,
      'unexpected HDC authType in handshake reply: ' + String(handshake.authType));
  }

  private handleChunk(chunk: Uint8Array): void {
    if (this.state === 'closed') {
      return;
    }
    let frames: HdcFrame[] = [];
    try {
      frames = this.decoder.push(chunk);
    } catch (decodeErr) {
      const mapped = decodeErr instanceof HdcError ? decodeErr :
        new HdcError(HdcErrorCode.Protocol, 'failed to decode HDC frame: ' + errorText(decodeErr));
      this.failAll(mapped);
      return;
    }
    for (let i = 0; i < frames.length; i++) {
      try {
        this.handleFrame(frames[i]);
      } catch (frameErr) {
        const mapped = frameErr instanceof HdcError ? frameErr :
          new HdcError(HdcErrorCode.Protocol, 'failed to handle HDC frame: ' + errorText(frameErr));
        this.failAll(mapped);
        return;
      }
      if (this.state === 'closed') {
        return;
      }
    }
  }

  private handleFrame(frame: HdcFrame): void {
    if (this.pendingHandshake !== null) {
      if (frame.channelId !== 0 || frame.command !== HdcCommand.KernelHandshake) {
        throw new HdcError(HdcErrorCode.Handshake,
          'expected HDC handshake reply on channel 0, got channel ' + String(frame.channelId) +
          ' command ' + String(frame.command));
      }
      const waiter = this.pendingHandshake;
      const handshake = decodeHandshake(frame.payload);
      this.pendingHandshake = null;
      clearTimeout(waiter.timer);
      waiter.resolve(handshake);
      return;
    }

    const active = this.activeCommand;
    if (active !== null && frame.channelId === active.channelId) {
      if (frame.command === HdcCommand.KernelEchoRaw) {
        if (frame.payload.length > 0) {
          active.chunks.push(frame.payload);
          active.byteCount += frame.payload.length;
          if (active.byteCount > active.maxOutputBytes) {
            throw new HdcError(HdcErrorCode.OutputLimit,
              'HDC shell output exceeded ' + String(active.maxOutputBytes) + ' bytes on channel ' +
              String(active.channelId));
          }
        }
        return;
      }
      if (frame.command === HdcCommand.KernelEcho) {
        if (frame.payload.length < 1) {
          throw new HdcError(HdcErrorCode.Protocol, 'CMD_KERNEL_ECHO payload must contain a level byte');
        }
        active.notices.push({
          level: frame.payload[0],
          text: utf8Decode(frame.payload, 1, frame.payload.length - 1)
        });
        return;
      }
      if (frame.command === HdcCommand.KernelChannelClose) {
        this.completeCommand(active, frame);
        return;
      }
      throw new HdcError(HdcErrorCode.UnexpectedCommand,
        'unexpected HDC command ' + String(frame.command) + ' on active shell channel ' +
        String(frame.channelId));
    }

    if (frame.channelId === 0) {
      if (frame.command === HdcCommand.KernelChannelClose) {
        // Handshake 的 auth-ok 帧之后 daemon 会立即关闭 channel 0（SendAuthOkMsg 的固定收尾），忽略。
        return;
      }
      throw new HdcError(HdcErrorCode.UnexpectedCommand,
        'unexpected HDC command ' + String(frame.command) + ' on channel 0');
    }
    // 其它通道（已结束命令的迟到帧等）：忽略，避免污染当前命令。
  }

  private completeCommand(waiter: CommandWaiter, frame: HdcFrame): void {
    this.activeCommand = null;
    clearTimeout(waiter.timer);

    // 与 host 的 HdcServer::HandleChannelClose 对齐：若对端 close payload 非 0，回一个减 1 的 close。
    if (frame.payload.length >= 1 && frame.payload[0] !== 0) {
      const ackPayload = new Uint8Array(1);
      ackPayload[0] = frame.payload[0] - 1;
      try {
        const ack = encodeFrame(waiter.channelId, HdcCommand.KernelChannelClose, ackPayload);
        const transport = this.transport;
        if (transport !== null) {
          transport.send(ack).then((): void => {}, (): void => {});
        }
      } catch (ackErr) {
        // 关闭确认是 best-effort；命令结果已经拿到，不因 ack 发送失败而丢弃。
      }
    }

    const raw = concatBytes(waiter.chunks);
    const parsed = parseExitMarker(raw, waiter.marker);
    const output = utf8Decode(parsed.output);
    const result: ShellResult = {
      ok: parsed.exitCodeKnown && parsed.exitCode === 0,
      output: output,
      outputBytes: parsed.output.length,
      exitCode: parsed.exitCode,
      exitCodeKnown: parsed.exitCodeKnown,
      notices: waiter.notices,
      channelId: waiter.channelId,
      durationMs: Date.now() - waiter.startedAt,
      truncated: false
    };
    waiter.resolve(result);
  }

  private partialOutputText(waiter: CommandWaiter): string {
    if (waiter.byteCount === 0) {
      return '';
    }
    const text = utf8Decode(concatBytes(waiter.chunks));
    const limit = Math.min(text.length, 500);
    return text.substring(0, limit);
  }

  private handleTransportClose(reason: string): void {
    if (this.suppressClose) {
      return;
    }
    this.lastCloseReasonValue = reason;
    this.state = 'closed';
    this.transport = null;
    const error = new HdcError(HdcErrorCode.ConnectionClosed,
      'HDC connection closed' + (reason.length > 0 ? ': ' + reason : ''));
    if (this.pendingHandshake !== null) {
      const waiter = this.pendingHandshake;
      this.pendingHandshake = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
    if (this.activeCommand !== null) {
      const waiter = this.activeCommand;
      this.activeCommand = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
  }

  /** 协议/帧处理失败：reject 在途操作、记录错误并丢弃连接。 */
  private failAll(error: HdcError): void {
    this.lastFailure = error;
    if (this.pendingHandshake !== null) {
      const waiter = this.pendingHandshake;
      this.pendingHandshake = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
    if (this.activeCommand !== null) {
      const waiter = this.activeCommand;
      this.activeCommand = null;
      clearTimeout(waiter.timer);
      waiter.reject(error);
    }
    this.discardTransport(this.transport);
  }

  /** 丢弃当前 transport（标记主动关闭以抑制 onClose 回调）并把客户端置为 closed。 */
  private discardTransport(transport: HdcTransport | null): void {
    this.suppressClose = true;
    this.state = 'closed';
    if (transport !== null && this.transport === transport) {
      this.transport = null;
    }
    if (transport !== null) {
      try {
        transport.close().then((): void => {}, (): void => {});
      } catch (closeErr) {
        // best effort
      }
    }
  }

  /** 仅在 transport 仍是当前 transport 时才清理状态，避免旧连接异步收尾污染新连接。 */
  private releaseTransport(transport: HdcTransport): void {
    if (this.transport === transport) {
      this.transport = null;
      this.suppressClose = true;
      this.state = 'closed';
    }
    try {
      transport.close().then((): void => {}, (): void => {});
    } catch (closeErr) {
      // best effort
    }
  }
}
