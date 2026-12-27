// ArkTS TCP transport：把 @ohos.net.socket 的 TCPSocket 适配成 HdcTransport。
//
// API 兼容性（SDK 23 的 @ohos.net.socket.d.ts 已核对）：
//   constructTCPSocketInstance()  since 7
//   bind() / connect(options)     since 7（connect 的 timeout 参数 since 7；NetAddress.family since 7）
//   send({ data: ArrayBuffer })   since 7
//   on('message' | 'close' | 'error') since 7
//   close()                       since 7
// 所以本文件只使用 API 18 设备已具备的接口；不依赖 API 20+ 的 UDS/TLS/代理等新能力。
// 需要在 module.json5 申请 ohos.permission.INTERNET（App 的模型 HTTP 通常已申请）。
//
// 这是唯一 import @ohos.* 的 HDC 文件。纯协议/会话逻辑（HdcProtocol / HdcShellClient）不依赖它，
// 因此 Node 测试可在不 mock SDK 的情况下加载。

import { socket } from '@kit.NetworkKit';
import { HdcError, HdcErrorCode } from './HdcError';
import { HdcTransport } from './HdcTransport';

function socketErrorText(err: Object | null | undefined): string {
  if (err === null || err === undefined) {
    return 'unknown socket error';
  }
  const e = err as Error;
  if (e.message !== undefined && e.message !== null && e.message !== '') {
    return e.message;
  }
  return 'unknown socket error';
}

export class HdcTcpTransport implements HdcTransport {
  private tcp: socket.TCPSocket | null = null;
  private dataCb: ((chunk: Uint8Array) => void) | null = null;
  private closeCb: ((reason: string) => void) | null = null;
  private closing: boolean = false;
  private closeNotified: boolean = false;
  private sendChain: Promise<void> = Promise.resolve();
  private closePromise: Promise<void> | null = null;

  setCallbacks(onData: (chunk: Uint8Array) => void, onClose: (reason: string) => void): void {
    this.dataCb = onData;
    this.closeCb = onClose;
  }

  async connect(host: string, port: number, timeoutMs: number): Promise<void> {
    if (this.tcp !== null) {
      throw new HdcError(HdcErrorCode.ConnectFailed, 'HdcTcpTransport instance already used; create a new one');
    }
    this.closing = false;
    this.closeNotified = false;
    this.closePromise = null;
    this.sendChain = Promise.resolve();
    let tcp: socket.TCPSocket;
    try {
      tcp = socket.constructTCPSocketInstance();
    } catch (createErr) {
      throw new HdcError(HdcErrorCode.ConnectFailed,
        'constructTCPSocketInstance failed: ' + socketErrorText(createErr));
    }
    this.tcp = tcp;

    tcp.on('message', (info: socket.SocketMessageInfo): void => {
      if (this.closing || this.dataCb === null) {
        return;
      }
      try {
        const raw = new Uint8Array(info.message);
        // 复制一份，避免底层 ArrayBuffer 被复用；回调里同步处理（HdcShellClient 会立即拆帧）。
        const chunk = new Uint8Array(raw.length);
        chunk.set(raw);
        this.dataCb(chunk);
      } catch (copyErr) {
        this.notifyClose('failed to read TCP message: ' + socketErrorText(copyErr));
      }
    });
    tcp.on('close', (): void => {
      this.notifyClose('TCP socket closed by peer');
    });
    tcp.on('error', (err: Error): void => {
      this.notifyClose('TCP socket error: ' + socketErrorText(err));
      this.closeQuietly();
    });

    try {
      // 绑定本地任意端口（family=1 即 IPv4）；App 直连 127.0.0.1:8710。
      await tcp.bind({ address: '0.0.0.0', port: 0, family: 1 });
      await tcp.connect({
        address: { address: host, port: port, family: 1 },
        timeout: timeoutMs
      });
    } catch (connectErr) {
      this.closing = true;
      this.tcp = null;
      try {
        await tcp.close();
      } catch (closeErr) {
        // 连接失败时 socket 可能尚未建立，close 报错可忽略。
      }
      if (connectErr instanceof HdcError) {
        throw connectErr;
      }
      throw new HdcError(HdcErrorCode.ConnectFailed,
        'TCP connect to ' + host + ':' + String(port) + ' failed: ' + socketErrorText(connectErr));
    }
  }

  send(data: Uint8Array): Promise<void> {
    const run = this.sendChain.then((): Promise<void> => this.doSend(data));
    this.sendChain = run.then((): void => {}, (): void => {});
    return run;
  }

  private async doSend(data: Uint8Array): Promise<void> {
    if (this.closing || this.tcp === null) {
      throw new HdcError(HdcErrorCode.ConnectionClosed, 'cannot send: TCP socket is already closed');
    }
    // TCPSendOptions.data: string | ArrayBuffer；拷贝为独立 ArrayBuffer 避免视图共享问题。
    const buffer = new ArrayBuffer(data.byteLength);
    const view = new Uint8Array(buffer);
    view.set(data);
    try {
      await this.tcp.send({ data: buffer });
    } catch (sendErr) {
      throw new HdcError(HdcErrorCode.ConnectionClosed,
        'TCP send failed: ' + socketErrorText(sendErr));
    }
  }

  close(): Promise<void> {
    if (this.closePromise !== null) {
      return this.closePromise;
    }
    this.closing = true;
    const tcp: socket.TCPSocket | null = this.tcp;
    this.tcp = null;
    this.closePromise = this.doClose(tcp);
    return this.closePromise;
  }

  private async doClose(tcp: socket.TCPSocket | null): Promise<void> {
    if (tcp === null) {
      return;
    }
    try {
      tcp.off('message');
      tcp.off('close');
      tcp.off('error');
    } catch (offErr) {
      // off 失败不影响关闭
    }
    try {
      await tcp.close();
    } catch (closeErr) {
      // 已经关闭/尚未连接时 close 可能 reject，忽略。
    }
  }

  private closeQuietly(): void {
    this.close().then((): void => {}, (): void => {});
  }

  private notifyClose(reason: string): void {
    if (this.closing || this.closeNotified) {
      return;
    }
    this.closeNotified = true;
    const cb = this.closeCb;
    if (cb !== null) {
      cb(reason);
    }
  }
}
