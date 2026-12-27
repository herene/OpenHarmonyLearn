// HDC 传输抽象。纯接口，无 SDK 依赖。
// 真实实现见 HdcTcpTransport.ets（@ohos.net.socket TCPSocket，API7+，兼容 API18）；
// 纯逻辑测试使用内存 fake（tests/hdc.test.cjs），HdcShellClient 不直接依赖任何 SDK 模块。

export interface HdcTransport {
  /** 建立到 host:port 的连接；失败/超时以 reject 结束。 */
  connect(host: string, port: number, timeoutMs: number): Promise<void>;
  /** 发送整帧原始字节；必须按调用顺序写出，resolve 表示已交给底层发送。 */
  send(data: Uint8Array): Promise<void>;
  /** 关闭连接，可重复调用；不应抛出未处理异常。 */
  close(): Promise<void>;
  /**
   * 注入数据/关闭回调。onData 的 chunk 可以是任意切分（半个帧、多个帧粘在一起均可）。
   * 对端关闭、socket error 等都应触发 onClose(reason)；主动 close() 不应触发（或由上层抑制）。
   */
  setCallbacks(onData: (chunk: Uint8Array) => void, onClose: (reason: string) => void): void;
}

export type HdcTransportFactory = () => HdcTransport;
