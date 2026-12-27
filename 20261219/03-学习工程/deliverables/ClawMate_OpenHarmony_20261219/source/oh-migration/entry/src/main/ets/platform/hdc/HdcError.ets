// HDC 协议层错误类型。纯 ArkTS/TS，无 SDK 依赖，可被 tests/loader.cjs 直接转译加载。
//
// 设计约定：
//  - 只有“命令已经正常执行完”才返回 ShellResult（其中 ok/exitCode 表达命令自身成功失败）。
//  - 连接、握手、认证、协议校验、超时、取消、输出超限等均抛 HdcError，并带稳定的 code。
//  - 绝不把认证失败、通道异常或未收到退出码哨兵伪装成 exitCode=0。

export enum HdcErrorCode {
  /** 帧/保护头/protobuf 等线格式错误 */
  Protocol = 'HDC_PROTOCOL',
  /** 握手帧 banner 不合法、握手帧结构错误 */
  Handshake = 'HDC_HANDSHAKE',
  /** 设备要求认证（authType=PUBLICKEY/SIGNATURE/TLS_PSK 等），本客户端不绕过认证 */
  AuthRequired = 'HDC_AUTH_REQUIRED',
  /** 设备明确拒绝认证（daemonauthstatus != SUCCESS / HS FAILED） */
  AuthFailed = 'HDC_AUTH_FAILED',
  /** TCP 连接失败（含地址不可达、端口未监听、连接超时） */
  ConnectFailed = 'HDC_CONNECT_FAILED',
  /** 握手/命令/输出等待超时；触发后连接已关闭，下一次调用会自动重连 */
  Timeout = 'HDC_TIMEOUT',
  /** 调用方 cancel()/close() 终止了在途操作 */
  Cancelled = 'HDC_CANCELLED',
  /** 对端关闭连接或 EOF */
  ConnectionClosed = 'HDC_CONNECTION_CLOSED',
  /** 同一客户端同时只允许一条在途 shell 命令 */
  Busy = 'HDC_BUSY',
  /** 输出超过 maxOutputBytes，客户端主动断开避免 OOM */
  OutputLimit = 'HDC_OUTPUT_LIMIT',
  /** 当前通道上收到协议未定义的命令字，或头部字段越界 */
  UnexpectedCommand = 'HDC_UNEXPECTED_COMMAND',
  /** 调用参数不合法（空命令、坏端口等） */
  InvalidArgument = 'HDC_INVALID_ARGUMENT',
  /** 未提供 transport 工厂（纯协议层测试时需注入 fake transport） */
  NoTransport = 'HDC_NO_TRANSPORT'
}

export class HdcError extends Error {
  readonly code: HdcErrorCode;
  /** 额外诊断信息（对端消息、TLV 原文、原始错误文本等），可能为空串 */
  readonly detail: string;

  constructor(code: HdcErrorCode, message: string, detail: string = '') {
    super(message);
    this.name = 'HdcError';
    this.code = code;
    this.detail = detail;
  }
}

export function isHdcError(value: Object | null | undefined): boolean {
  return value instanceof HdcError;
}
