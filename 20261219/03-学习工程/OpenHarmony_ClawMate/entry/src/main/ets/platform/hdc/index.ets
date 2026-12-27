// OpenHarmony Self-HDC 协议模块公共入口。
//
// 推荐给 OpenHarmonySelfHdcExecutor 的用法（见同目录 README.md）：
//   import { createHdcSelfHdcClient, HdcShellClient, HdcError, HdcErrorCode,
//            HdcShellOptions, ShellResult } from '../platform/hdc';
//
// 注意：本文件会间接 import HdcTcpTransport（@kit.NetworkKit），因此只应在 ArkTS 工程中加载；
// Node 纯逻辑测试应直接加载 hdc/HdcProtocol、hdc/HdcShellClient（以及 hdc/HdcTransport 类型）。

export { HdcError, HdcErrorCode, isHdcError } from './HdcError';
export { HdcTransport, HdcTransportFactory } from './HdcTransport';
export {
  HdcCommand,
  HdcAuthType,
  HdcFrame,
  HdcFrameDecoder,
  HdcFrameDecoderOptions,
  HdcFrameEncodeOptions,
  HdcHandshake,
  HdcHandshakeRequest,
  HdcProtect,
  ProtoField,
  HDC_DEFAULT_HOST,
  HDC_DEFAULT_PORT,
  HDC_DEFAULT_VERSION,
  HDC_DEFAULT_MAX_FRAME_PAYLOAD,
  HDC_HEADER_SIZE,
  HDC_PROTOCOL_VERSION,
  HDC_PROTECT_VCODE,
  HDC_HANDSHAKE_BANNER,
  HDC_HANDSHAKE_FAILED_BANNER,
  HDC_AUTH_STATUS_SUCCESS,
  HDC_AUTH_STATUS_UNAUTH,
  HDC_TLV_DEVNAME,
  HDC_TLV_EMGMSG,
  HDC_TLV_AUTHSTATUS,
  HDC_TLV_AUTHTYPE,
  HDC_TLV_SUPPORT_FEATURES,
  HDC_TLV_ENCRYPT_TCP,
  encodeFrame,
  decodeProtect,
  encodeProtect,
  encodeHandshakePayload,
  decodeHandshake,
  encodeVarint,
  encodeTag,
  encodeVarintField,
  encodeBytesField,
  encodeStringField,
  decodeProtoFields,
  parseHandshakeTlv,
  appendTlv,
  hdcChecksum,
  concatBytes,
  utf8Encode,
  utf8Decode,
  asciiDecode,
  bytesEqual,
  indexOfBytes,
  readUInt16BE,
  readUInt32BE
} from './HdcProtocol';
export {
  HdcShellClient,
  HdcShellOptions,
  HdcShellRunOptions,
  HdcNotice,
  ShellResult,
  ExitMarkerParse,
  HDC_EXIT_MARKER_END,
  HDC_DEFAULT_CONNECT_TIMEOUT_MS,
  HDC_DEFAULT_HANDSHAKE_TIMEOUT_MS,
  HDC_DEFAULT_COMMAND_TIMEOUT_MS,
  HDC_DEFAULT_MAX_OUTPUT_BYTES,
  buildExitCodeWrappedCommand,
  parseExitMarker
} from './HdcShellClient';
export { HdcTcpTransport } from './HdcTcpTransport';
export { createHdcSelfHdcClient, runHdcShellOnce } from './HdcSelfHdc';
