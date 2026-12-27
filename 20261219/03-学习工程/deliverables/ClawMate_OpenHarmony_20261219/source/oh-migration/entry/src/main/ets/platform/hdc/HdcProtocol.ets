// OpenHarmony Self-HDC 线协议（纯逻辑，无 SDK / Node 依赖；可被 tests/loader.cjs 转译加载）。
//
// ============================ 协议依据（请勿凭空改动常量） ============================
// 公开源码：OpenHarmony developtools_hdc，2026-12-19 读取 master 分支（源码自报 3.2.0g，
// HDC_VERSION_NUMBER=0x30200600）：
//   https://github.com/openharmony/developtools_hdc
//   https://gitee.com/openharmony/developtools_hdc
//   本目录 README.md 有逐文件 URL/行号摘录。
// 关键源码位置：
//   src/common/define.h          PACKET_FLAG="HW", VER_PROTOCOL=0x01, ENABLE_IO_CHECKSUM=false,
//                                HDC_VERSION_NUMBER, HANDSHAKE_MESSAGE="OHOS HDC"
//   src/common/session.h         struct PayloadHead { flag[2]; reserve[2]; protocolVer;
//                                uint16 headSize; uint32 dataSize; } (packed, 11 字节)
//                                struct PayloadProtect { channelId; commandFlag; checkSum; vCode; }
//                                struct SessionHandShake { banner; authType; sessionId; connectKey; buf; version; }
//   src/common/session.cpp       HdcSessionBase::Send()（组帧）与 OnRead()/DecryptPayload()（解帧、校验）
//   src/common/serial_struct_define.h / serial_struct.h
//                                上述结构用 protobuf 线格式序列化（tag<<3|wireType，varint / length-delimited）
//   src/common/define_enum.h     HdcCommand / AuthType 枚举
//   src/daemon/daemon.cpp        DaemonSessionHandshake / HandDaemonAuth / SendAuthOkMsg / FetchCommand
//   src/daemon/daemon_unity.cpp  CMD_UNITY_EXECUTE：shell -c <payload>；输出用 CMD_KERNEL_ECHO_RAW
//   src/daemon/shell.cpp         CMD_SHELL_INIT/DATA 的交互 shell（本客户端不使用）
//   src/common/async_cmd.cpp     FinishShellProc 把退出码交给回调，但 daemon_unity 的 AsyncCmdOut
//                                在 finish 分支丢弃 exitStatus —— 协议层不传退出码。
//   src/common/task.cpp          TaskFinish() -> SendToAnother(CMD_KERNEL_CHANNEL_CLOSE, [1])
//
// 实测凭据（2026-12-19）：设备 SysLong RoboPi / OpenHarmony 6.1.0.35（API23，root），
//   `hdcd -v` => "Ver: 3.2.0c"；`param get const.hdc.secure` => 0；设备 0.0.0.0:8710 由 hdcd 监听。
//   用 SDK 的 hdc.exe（3.2.0c）执行 `hdc fport tcp:18710 tcp:8710` 后，从 PC 以本协议的原始字节
//   直连 127.0.0.1:18710 实测：握手得到 authType=4(AUTH_OK)、daemonAuthStatus=SUCCESS、version
//   "Ver: 3.2.0c"；channel=0x77、command=1001 的 shell 命令收到 command=10 的 stdout 帧和
//   command=2（payload 01）的结束帧；stderr 合并进 stdout；未见任何退出码字段。
//   注意：源码主分支为 3.2.0g，设备为 3.2.0c；本次线格式（11 字节头/protobuf/命令字）已在
//   真实设备上验证兼容。版本号字符串的设备侧 hash 后缀由构建期生成（scripts/hdc_hash_gen.py），
//   本客户端发送 "Ver: 3.2.0c"；daemon 的版本不等检查在未定义 HDC_CHECK_CHECK 时只打日志（已实测通过）。
//
// 安全边界：本客户端只实现课程设备实际使用的 const.hdc.secure=0（root，无认证）路径。
//   如果设备回 authType=PUBLICKEY/SIGNATURE/TLS_PSK 或 daemonauthstatus=DAEMON_UNAUTH，
//   立即以 AuthRequired/AuthFailed 失败，不尝试伪造、绕过或继续发命令。

import { HdcError, HdcErrorCode } from './HdcError';

export const HDC_DEFAULT_HOST: string = '127.0.0.1';
export const HDC_DEFAULT_PORT: number = 8710;
/** 发往真实板端的默认版本串，来自 `hdcd -v` 实测与 hdc.exe 3.2.0c。可在 options.version 覆盖。 */
export const HDC_DEFAULT_VERSION: string = 'Ver: 3.2.0c';

/** PACKET_FLAG = "HW"（src/common/define.h） */
export const HDC_MAGIC_0: number = 0x48;
export const HDC_MAGIC_1: number = 0x57;
export const HDC_MAGIC_TEXT: string = 'HW';
/** VER_PROTOCOL = 0x01 */
export const HDC_PROTOCOL_VERSION: number = 1;
/** PayloadProtect.vCode 的固定值（src/common/session.h: payloadProtectStaticVcode = 0x09） */
export const HDC_PROTECT_VCODE: number = 0x09;
/** struct PayloadHead 的 packed 长度：2+2+1+2+4 = 11 */
export const HDC_HEADER_SIZE: number = 11;
/** PayloadProtect 的序列化长度上限（4 个 varint 字段，实测 8 字节；留余量容忍未来扩展） */
export const HDC_MAX_PROTECT_BYTES: number = 64;
/** 协议没有显式限制（HDC_BUF_MAX_BYTES=INT_MAX），客户端为防止 OOM 自行设上限，可按需覆盖。 */
export const HDC_DEFAULT_MAX_FRAME_PAYLOAD: number = 16 * 1024 * 1024;

export const HDC_HANDSHAKE_BANNER: string = 'OHOS HDC';
export const HDC_HANDSHAKE_FAILED_BANNER: string = 'HS FAILED';

/** 握手 buf 中使用的字符串 TLV 标签（src/common/base.h）。 */
export const HDC_TLV_DEVNAME: string = 'devname';
export const HDC_TLV_EMGMSG: string = 'emgmsg';
export const HDC_TLV_AUTHSTATUS: string = 'daemonauthstatus';
export const HDC_TLV_AUTHTYPE: string = 'authtype';
export const HDC_TLV_SUPPORT_FEATURES: string = 'supportfeatures';
export const HDC_TLV_ENCRYPT_TCP: string = 'encrypttcp';
export const HDC_AUTH_STATUS_SUCCESS: string = 'SUCCESS';
export const HDC_AUTH_STATUS_UNAUTH: string = 'DAEMON_UNAUTH';

/** src/common/define_enum.h: enum HdcCommand（只列出本客户端用到/识别的值）。 */
export enum HdcCommand {
  KernelHandshake = 1,
  KernelChannelClose = 2,
  KernelEcho = 8,
  KernelEchoRaw = 10,
  UnityExecute = 1001,
  UnityExecuteEx = 1200,
  ShellInit = 2000,
  ShellData = 2001
}

/** src/common/session.h: enum AuthType。 */
export enum HdcAuthType {
  None = 0,
  Token = 1,
  Signature = 2,
  PublicKey = 3,
  Ok = 4,
  Fail = 5,
  SslTlsPsk = 6
}

const PROTO_WIRE_VARINT: number = 0;
const PROTO_WIRE_FIXED64: number = 1;
const PROTO_WIRE_BYTES: number = 2;
const PROTO_WIRE_FIXED32: number = 5;
const MAX_SAFE_INTEGER: number = 9007199254740991;

// ---------------------------------------------------------------------------------------
// 基础工具：UTF-8（不依赖 TextEncoder/TextDecoder，API18 与 Node 均可用）、字节拼接、校验和
// ---------------------------------------------------------------------------------------

export function concatBytes(parts: Uint8Array[]): Uint8Array {
  let total = 0;
  for (let i = 0; i < parts.length; i++) {
    total += parts[i].length;
  }
  const out = new Uint8Array(total);
  let offset = 0;
  for (let i = 0; i < parts.length; i++) {
    out.set(parts[i], offset);
    offset += parts[i].length;
  }
  return out;
}

export function utf8Encode(text: string): Uint8Array {
  const out: number[] = [];
  for (let i = 0; i < text.length; i++) {
    let code = text.charCodeAt(i);
    if (code >= 0xD800 && code <= 0xDBFF && i + 1 < text.length) {
      const next = text.charCodeAt(i + 1);
      if (next >= 0xDC00 && next <= 0xDFFF) {
        code = 0x10000 + ((code - 0xD800) << 10) + (next - 0xDC00);
        i++;
      }
    }
    if (code < 0x80) {
      out.push(code);
    } else if (code < 0x800) {
      out.push(0xC0 | (code >> 6));
      out.push(0x80 | (code & 0x3F));
    } else if (code < 0x10000) {
      out.push(0xE0 | (code >> 12));
      out.push(0x80 | ((code >> 6) & 0x3F));
      out.push(0x80 | (code & 0x3F));
    } else {
      out.push(0xF0 | (code >> 18));
      out.push(0x80 | ((code >> 12) & 0x3F));
      out.push(0x80 | ((code >> 6) & 0x3F));
      out.push(0x80 | (code & 0x3F));
    }
  }
  return new Uint8Array(out);
}

/** 宽松 UTF-8 解码：非法序列以 U+FFFD 替换（绝不抛异常，保证错误路径也能带回输出）。 */
export function utf8Decode(bytes: Uint8Array, offset: number = 0, length: number = -1): string {
  const end = length < 0 ? bytes.length : Math.min(bytes.length, offset + length);
  let out = '';
  let i = offset;
  while (i < end) {
    const b0 = bytes[i++];
    let cp = 0xFFFD;
    if (b0 < 0x80) {
      cp = b0;
    } else if ((b0 & 0xE0) === 0xC0) {
      if (i < end && (bytes[i] & 0xC0) === 0x80) {
        const v = ((b0 & 0x1F) << 6) | (bytes[i] & 0x3F);
        i++;
        if (v >= 0x80) {
          cp = v;
        }
      }
    } else if ((b0 & 0xF0) === 0xE0) {
      if (i + 1 < end && (bytes[i] & 0xC0) === 0x80 && (bytes[i + 1] & 0xC0) === 0x80) {
        const v = ((b0 & 0x0F) << 12) | ((bytes[i] & 0x3F) << 6) | (bytes[i + 1] & 0x3F);
        i += 2;
        if (v >= 0x800 && !(v >= 0xD800 && v <= 0xDFFF)) {
          cp = v;
        }
      }
    } else if ((b0 & 0xF8) === 0xF0) {
      if (i + 2 < end && (bytes[i] & 0xC0) === 0x80 && (bytes[i + 1] & 0xC0) === 0x80 &&
        (bytes[i + 2] & 0xC0) === 0x80) {
        const v = ((b0 & 0x07) << 18) | ((bytes[i] & 0x3F) << 12) | ((bytes[i + 1] & 0x3F) << 6) |
          (bytes[i + 2] & 0x3F);
        i += 3;
        if (v >= 0x10000 && v <= 0x10FFFF) {
          cp = v;
        }
      }
    }
    if (cp <= 0xFFFF) {
      out += String.fromCharCode(cp);
    } else {
      const v = cp - 0x10000;
      out += String.fromCharCode(0xD800 + (v >> 10));
      out += String.fromCharCode(0xDC00 + (v & 0x3FF));
    }
  }
  return out;
}

export function asciiDecode(bytes: Uint8Array, offset: number = 0, length: number = -1): string {
  const end = length < 0 ? bytes.length : Math.min(bytes.length, offset + length);
  let out = '';
  for (let i = offset; i < end; i++) {
    out += String.fromCharCode(bytes[i] & 0x7F);
  }
  return out;
}

/** Base::CalcCheckSum：逐字节求和取低 8 位（src/common/base.cpp）。 */
export function hdcChecksum(bytes: Uint8Array, offset: number = 0, length: number = -1): number {
  const end = length < 0 ? bytes.length : Math.min(bytes.length, offset + length);
  let sum = 0;
  for (let i = offset; i < end; i++) {
    sum = (sum + bytes[i]) & 0xFF;
  }
  return sum;
}

export function bytesEqual(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) {
    return false;
  }
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) {
      return false;
    }
  }
  return true;
}

/** 在 haystack[from..] 中查找 needle，返回下标或 -1。用于解析退出码哨兵。 */
export function indexOfBytes(haystack: Uint8Array, needle: Uint8Array, from: number = 0): number {
  if (needle.length === 0) {
    return from <= haystack.length ? from : -1;
  }
  const limit = haystack.length - needle.length;
  for (let i = Math.max(0, from); i <= limit; i++) {
    let ok = true;
    for (let j = 0; j < needle.length; j++) {
      if (haystack[i + j] !== needle[j]) {
        ok = false;
        break;
      }
    }
    if (ok) {
      return i;
    }
  }
  return -1;
}

// ---------------------------------------------------------------------------------------
// protobuf 线格式（对应 src/common/serial_struct_define.h 的 Serialize/Parse）
// 字段号 << 3 | wireType；所有 HDC 结构字段都是 varint(0) 或 length-delimited(2)。
// ---------------------------------------------------------------------------------------

export interface ProtoField {
  fieldNumber: number;
  wireType: number;
  varint: number;
  data: Uint8Array;
}

interface VarintCursor {
  value: number;
  next: number;
}

const EMPTY_BYTES: Uint8Array = new Uint8Array(0);

function readVarintAt(bytes: Uint8Array, pos: number, limit: number): VarintCursor {
  let value = 0;
  let multiplier = 1;
  let count = 0;
  while (pos < limit) {
    const b = bytes[pos];
    pos++;
    count++;
    value += (b & 0x7F) * multiplier;
    if (value > MAX_SAFE_INTEGER) {
      throw new HdcError(HdcErrorCode.Protocol, 'varint overflow');
    }
    if ((b & 0x80) === 0) {
      return { value: value, next: pos };
    }
    multiplier *= 128;
    if (count >= 10) {
      throw new HdcError(HdcErrorCode.Protocol, 'varint is too long');
    }
  }
  throw new HdcError(HdcErrorCode.Protocol, 'truncated varint');
}

/** 编码无符号 varint（uint32 语义；sessionId 等按 >>>0 处理）。 */
export function encodeVarint(value: number): Uint8Array {
  if (!Number.isFinite(value) || value < 0 || value > 0xFFFFFFFF) {
    throw new HdcError(HdcErrorCode.InvalidArgument, 'varint value out of uint32 range: ' + String(value));
  }
  let v = value >>> 0;
  const out: number[] = [];
  do {
    let b = v & 0x7F;
    v = v >>> 7;
    if (v !== 0) {
      b |= 0x80;
    }
    out.push(b);
  } while (v !== 0);
  return new Uint8Array(out);
}

/** tag = (fieldNumber << 3) | wireType 的 varint 字节。 */
export function encodeTag(fieldNumber: number, wireType: number): Uint8Array {
  return encodeVarint(((fieldNumber << 3) | wireType) >>> 0);
}

export function encodeVarintField(fieldNumber: number, value: number): Uint8Array {
  return concatBytes([encodeTag(fieldNumber, PROTO_WIRE_VARINT), encodeVarint(value)]);
}

export function encodeBytesField(fieldNumber: number, data: Uint8Array): Uint8Array {
  return concatBytes([encodeTag(fieldNumber, PROTO_WIRE_BYTES), encodeVarint(data.length), data]);
}

export function encodeStringField(fieldNumber: number, text: string): Uint8Array {
  return encodeBytesField(fieldNumber, utf8Encode(text));
}

/** 解析 protobuf 消息为 fieldNumber -> ProtoField。未知字段按 wireType 正常跳过。 */
export function decodeProtoFields(bytes: Uint8Array, start: number = 0, end: number = -1): Map<number, ProtoField> {
  const limit = end < 0 ? bytes.length : Math.min(end, bytes.length);
  let pos = start;
  const fields = new Map<number, ProtoField>();
  while (pos < limit) {
    const key = readVarintAt(bytes, pos, limit);
    pos = key.next;
    const fieldNumber = Math.floor(key.value / 8);
    const wireType = key.value & 7;
    if (fieldNumber <= 0) {
      throw new HdcError(HdcErrorCode.Protocol, 'protobuf field number must be > 0');
    }
    let varintValue = 0;
    let data: Uint8Array = EMPTY_BYTES;
    if (wireType === PROTO_WIRE_VARINT) {
      const v = readVarintAt(bytes, pos, limit);
      varintValue = v.value;
      pos = v.next;
    } else if (wireType === PROTO_WIRE_BYTES) {
      const len = readVarintAt(bytes, pos, limit);
      pos = len.next;
      if (len.value > limit - pos) {
        throw new HdcError(HdcErrorCode.Protocol, 'protobuf length-delimited field overruns buffer');
      }
      data = bytes.slice(pos, pos + len.value);
      pos += len.value;
    } else if (wireType === PROTO_WIRE_FIXED64) {
      if (limit - pos < 8) {
        throw new HdcError(HdcErrorCode.Protocol, 'truncated fixed64 protobuf field');
      }
      data = bytes.slice(pos, pos + 8);
      pos += 8;
    } else if (wireType === PROTO_WIRE_FIXED32) {
      if (limit - pos < 4) {
        throw new HdcError(HdcErrorCode.Protocol, 'truncated fixed32 protobuf field');
      }
      data = bytes.slice(pos, pos + 4);
      pos += 4;
    } else {
      throw new HdcError(HdcErrorCode.Protocol, 'unsupported protobuf wire type: ' + String(wireType));
    }
    fields.set(fieldNumber, {
      fieldNumber: fieldNumber,
      wireType: wireType,
      varint: varintValue,
      data: data
    });
  }
  return fields;
}

function requireVarint(fields: Map<number, ProtoField>, fieldNumber: number, what: string,
  fallback: number, required: boolean): number {
  const f = fields.get(fieldNumber);
  if (f === undefined) {
    if (required) {
      throw new HdcError(HdcErrorCode.Handshake, 'missing ' + what + ' field ' + String(fieldNumber));
    }
    return fallback;
  }
  if (f.wireType !== PROTO_WIRE_VARINT) {
    throw new HdcError(HdcErrorCode.Handshake, what + ' field must be varint');
  }
  return f.varint;
}

function requireBytes(fields: Map<number, ProtoField>, fieldNumber: number, what: string,
  required: boolean): Uint8Array {
  const f = fields.get(fieldNumber);
  if (f === undefined) {
    if (required) {
      throw new HdcError(HdcErrorCode.Handshake, 'missing ' + what + ' field ' + String(fieldNumber));
    }
    return EMPTY_BYTES;
  }
  if (f.wireType !== PROTO_WIRE_BYTES) {
    throw new HdcError(HdcErrorCode.Handshake, what + ' field must be length-delimited');
  }
  return f.data;
}

// ---------------------------------------------------------------------------------------
// 握手 buf 的字符串 TLV：16 字节 tag（空格补齐）+ 16 字节十进制长度（空格补齐）+ 值。
// 依据 src/common/base.cpp Base::TlvAppend / Base::TlvToStringMap。
// ---------------------------------------------------------------------------------------

const TLV_TAG_LEN: number = 16;
const TLV_VAL_LEN: number = 16;
const TLV_HEADER_LEN: number = TLV_TAG_LEN + TLV_VAL_LEN;

function trimSpaces(text: string): string {
  let start = 0;
  let end = text.length;
  while (start < end && text.charCodeAt(start) === 0x20) {
    start++;
  }
  while (end > start && text.charCodeAt(end - 1) === 0x20) {
    end--;
  }
  return text.substring(start, end);
}

/**
 * 解析握手 buf 的字符串 TLV。空 buf -> 空 Map；格式不合法（例如旧版 daemon 把 buf 当纯主机名）-> null。
 * 不做 trim 值（与源码一致，值里的空格保留）。
 */
export function parseHandshakeTlv(buf: Uint8Array): Map<string, string> | null {
  const result = new Map<string, string>();
  if (buf.length === 0) {
    return result;
  }
  if (buf.length < TLV_HEADER_LEN) {
    return null;
  }
  let pos = 0;
  while (pos < buf.length) {
    if (buf.length - pos < TLV_HEADER_LEN) {
      return null;
    }
    const tag = trimSpaces(asciiDecode(buf, pos, TLV_TAG_LEN));
    pos += TLV_TAG_LEN;
    const lenText = trimSpaces(asciiDecode(buf, pos, TLV_VAL_LEN));
    pos += TLV_VAL_LEN;
    if (tag.length === 0 || lenText.length === 0) {
      return null;
    }
    for (let i = 0; i < lenText.length; i++) {
      const c = lenText.charCodeAt(i);
      if (c < 0x30 || c > 0x39) {
        return null;
      }
    }
    const valueLen = parseInt(lenText, 10);
    if (!Number.isFinite(valueLen) || valueLen < 0 || valueLen > buf.length - pos) {
      return null;
    }
    const value = utf8Decode(buf, pos, valueLen);
    pos += valueLen;
    result.set(tag, value);
  }
  return result;
}

/** 生成字符串 TLV（用于扩展/测试；握手默认不发送 buf）。 */
export function appendTlv(tlv: Uint8Array, tag: string, value: string): Uint8Array {
  if (tag.length === 0 || tag.length > TLV_TAG_LEN) {
    throw new HdcError(HdcErrorCode.InvalidArgument, 'TLV tag length must be 1..16');
  }
  const valBytes = utf8Encode(value);
  const lenText = String(valBytes.length);
  if (lenText.length > TLV_VAL_LEN) {
    throw new HdcError(HdcErrorCode.InvalidArgument, 'TLV value too long');
  }
  let tagText = tag;
  while (tagText.length < TLV_TAG_LEN) {
    tagText += ' ';
  }
  let lenPadded = lenText;
  while (lenPadded.length < TLV_VAL_LEN) {
    lenPadded += ' ';
  }
  return concatBytes([tlv, utf8Encode(tagText), utf8Encode(lenPadded), valBytes]);
}

// ---------------------------------------------------------------------------------------
// SessionHandShake（握手 payload）
// 字段：1 banner(string) 2 authType(uint8->varint) 3 sessionId(uint32) 4 connectKey(string)
//       5 buf(string) 6 version(string)   —— serial_struct.h Descriptor<SessionHandShake>
// ---------------------------------------------------------------------------------------

export interface HdcHandshakeRequest {
  banner: string;
  authType: number;
  sessionId: number;
  connectKey: string;
  buf: Uint8Array;
  version: string;
}

export interface HdcHandshake {
  banner: string;
  authType: number;
  sessionId: number;
  connectKey: string;
  buf: Uint8Array;
  version: string;
  /** 解析后的字符串 TLV；buf 为空得到空 Map，格式不合法为 null（旧版/异常）。 */
  tlv: Map<string, string> | null;
}

export function encodeHandshakePayload(handshake: HdcHandshakeRequest): Uint8Array {
  const parts: Uint8Array[] = [];
  parts.push(encodeStringField(1, handshake.banner));
  parts.push(encodeVarintField(2, handshake.authType));
  parts.push(encodeVarintField(3, handshake.sessionId));
  parts.push(encodeStringField(4, handshake.connectKey));
  if (handshake.buf.length > 0) {
    parts.push(encodeBytesField(5, handshake.buf));
  }
  if (handshake.version.length > 0) {
    parts.push(encodeStringField(6, handshake.version));
  }
  return concatBytes(parts);
}

export function decodeHandshake(payload: Uint8Array): HdcHandshake {
  const fields = decodeProtoFields(payload);
  const banner = utf8Decode(requireBytes(fields, 1, 'banner', true));
  if (banner !== HDC_HANDSHAKE_BANNER && banner !== HDC_HANDSHAKE_FAILED_BANNER) {
    throw new HdcError(HdcErrorCode.Handshake, 'unexpected HDC handshake banner: ' + JSON.stringify(banner));
  }
  const authType = requireVarint(fields, 2, 'authType', 0, false);
  if (authType > 255) {
    throw new HdcError(HdcErrorCode.Handshake, 'authType out of range: ' + String(authType));
  }
  const sessionId = requireVarint(fields, 3, 'sessionId', 0, false) >>> 0;
  const connectKey = utf8Decode(requireBytes(fields, 4, 'connectKey', false));
  const buf = requireBytes(fields, 5, 'buf', false);
  const version = utf8Decode(requireBytes(fields, 6, 'version', false));
  return {
    banner: banner,
    authType: authType,
    sessionId: sessionId,
    connectKey: connectKey,
    buf: buf,
    version: version,
    tlv: parseHandshakeTlv(buf)
  };
}

// ---------------------------------------------------------------------------------------
// 帧：PayloadHead(11B) + PayloadProtect(protobuf) + payload
//   flag[0..1]='HW'; reserve[0..1]=0; protocolVer=1; headSize=BE16; dataSize=BE32
//   PayloadProtect: f1 channelId, f2 commandFlag, f3 checkSum, f4 vCode=0x09（都是 varint）
// 校验：magic、protocolVer、headSize/dataSize 范围、channelId/command 范围、vCode、非零 checkSum。
// checkSum 只在非 0 时校验（与源码 ENABLE_IO_CHECKSUM=false 的发送行为一致；见 README 说明）。
// ---------------------------------------------------------------------------------------

export interface HdcFrame {
  channelId: number;
  command: number;
  payload: Uint8Array;
  checkSum: number;
  protocolVersion: number;
}

export interface HdcFrameEncodeOptions {
  /** 是否写入校验和；默认 false（上游 ENABLE_IO_CHECKSUM=false，checkSum 字段写 0）。 */
  computeChecksum?: boolean;
}

export interface HdcProtect {
  channelId: number;
  command: number;
  checkSum: number;
  vCode: number;
}

function toUint32(value: number, what: string): number {
  if (!Number.isFinite(value) || value < 0 || value > 0xFFFFFFFF) {
    throw new HdcError(HdcErrorCode.InvalidArgument, what + ' must be uint32, got ' + String(value));
  }
  return value >>> 0;
}

/** 编码 PayloadProtect。保留字段字段顺序与源码一致：channelId, command, checkSum, vCode。 */
export function encodeProtect(channelId: number, command: number, checkSum: number,
  vCode: number = HDC_PROTECT_VCODE): Uint8Array {
  return concatBytes([
    encodeVarintField(1, toUint32(channelId, 'channelId')),
    encodeVarintField(2, toUint32(command, 'command')),
    encodeVarintField(3, toUint32(checkSum & 0xFF, 'checkSum')),
    encodeVarintField(4, toUint32(vCode, 'vCode'))
  ]);
}

export interface DecodedProtect {
  protect: HdcProtect;
  /** 保护头解析消耗的字节数（用于严格校验恰好等于 headSize）。 */
  consumed: number;
}

/**
 * 解析 PayloadProtect。严格模式：只接受 4 个已知 varint 字段（源码 ReadMessage 不跳过未知字段，
 * 接受未知字段会与对端解析错位），vCode 必须为 0x09，命令与通道须在范围内。
 */
export function decodeProtect(bytes: Uint8Array, start: number, end: number): HdcProtect {
  let pos = start;
  let channelId = 0;
  let command = 0;
  let checkSum = 0;
  let vCode = -1;
  let seen = 0;
  while (pos < end) {
    const key = readVarintAt(bytes, pos, end);
    pos = key.next;
    const fieldNumber = Math.floor(key.value / 8);
    const wireType = key.value & 7;
    if (wireType !== PROTO_WIRE_VARINT) {
      throw new HdcError(HdcErrorCode.Protocol, 'PayloadProtect field ' + String(fieldNumber) +
        ' has unsupported wire type ' + String(wireType));
    }
    if (fieldNumber < 1 || fieldNumber > 4) {
      throw new HdcError(HdcErrorCode.Protocol, 'unexpected PayloadProtect field ' + String(fieldNumber));
    }
    const v = readVarintAt(bytes, pos, end);
    pos = v.next;
    if (fieldNumber === 1) {
      if (v.value > 0xFFFFFFFF) {
        throw new HdcError(HdcErrorCode.Protocol, 'channelId out of uint32 range');
      }
      channelId = v.value >>> 0;
    } else if (fieldNumber === 2) {
      if (v.value > 0xFFFF) {
        throw new HdcError(HdcErrorCode.Protocol, 'command out of uint16 range: ' + String(v.value));
      }
      command = v.value;
    } else if (fieldNumber === 3) {
      if (v.value > 0xFF) {
        throw new HdcError(HdcErrorCode.Protocol, 'checkSum out of uint8 range');
      }
      checkSum = v.value;
    } else {
      if (v.value > 0xFF) {
        throw new HdcError(HdcErrorCode.Protocol, 'vCode out of uint8 range');
      }
      vCode = v.value;
    }
    seen++;
  }
  if (seen === 0) {
    throw new HdcError(HdcErrorCode.Protocol, 'PayloadProtect is empty');
  }
  if (vCode !== HDC_PROTECT_VCODE) {
    throw new HdcError(HdcErrorCode.Protocol,
      'bad PayloadProtect vCode: expected ' + String(HDC_PROTECT_VCODE) + ', got ' + String(vCode));
  }
  return { channelId: channelId, command: command, checkSum: checkSum, vCode: vCode };
}

/** 组一帧。payload 原样发送；checkSum 仅在 options.computeChecksum=true 时计算。 */
export function encodeFrame(channelId: number, command: number, payload: Uint8Array,
  options?: HdcFrameEncodeOptions): Uint8Array {
  const ch = toUint32(channelId, 'channelId');
  const cmd = toUint32(command, 'command');
  if (cmd > 0xFFFF) {
    throw new HdcError(HdcErrorCode.InvalidArgument, 'command must be uint16, got ' + String(command));
  }
  const compute = options !== undefined && options.computeChecksum === true;
  const sum = compute ? hdcChecksum(payload) : 0;
  const protect = encodeProtect(ch, cmd, sum, HDC_PROTECT_VCODE);
  const header = new Uint8Array(HDC_HEADER_SIZE);
  header[0] = HDC_MAGIC_0;
  header[1] = HDC_MAGIC_1;
  header[2] = 0;
  header[3] = 0;
  header[4] = HDC_PROTOCOL_VERSION;
  header[5] = (protect.length >>> 8) & 0xFF;
  header[6] = protect.length & 0xFF;
  header[7] = (payload.length >>> 24) & 0xFF;
  header[8] = (payload.length >>> 16) & 0xFF;
  header[9] = (payload.length >>> 8) & 0xFF;
  header[10] = payload.length & 0xFF;
  return concatBytes([header, protect, payload]);
}

export function readUInt16BE(bytes: Uint8Array, offset: number): number {
  return ((bytes[offset] << 8) | bytes[offset + 1]) >>> 0;
}

export function readUInt32BE(bytes: Uint8Array, offset: number): number {
  return ((bytes[offset] * 0x1000000) + (bytes[offset + 1] << 16) + (bytes[offset + 2] << 8) +
    bytes[offset + 3]) >>> 0;
}

export interface HdcFrameDecoderOptions {
  maxPayloadBytes?: number;
  maxProtectBytes?: number;
}

/**
 * 流式帧解码器：
 *  - 任意 TCP 拆包/粘包：push(chunk) 返回本次凑齐的所有完整帧，残缺部分留在内部缓冲等待后续字节。
 *  - 先校验 11 字节头，再等齐整帧后才解析 protect 与 payload，避免半包误报。
 *  - 遇到非法 magic/ver/vCode/长度/保护字段/校验和立即抛 HdcError(Protocol/…)；
 *    解析失败后连接不可复用（调用方 HdcShellClient 会关闭并重连）。
 *  - 缓冲上限由 maxPayloadBytes 约束（单帧），不会因对端声明超大长度而无限扩容。
 */
export class HdcFrameDecoder {
  private buffer: Uint8Array = new Uint8Array(0);
  private begin: number = 0;
  private end: number = 0;
  private readonly maxPayloadBytes: number;
  private readonly maxProtectBytes: number;
  private failed: boolean = false;

  constructor(options?: HdcFrameDecoderOptions) {
    this.maxPayloadBytes = options !== undefined && options.maxPayloadBytes !== undefined ?
      options.maxPayloadBytes : HDC_DEFAULT_MAX_FRAME_PAYLOAD;
    this.maxProtectBytes = options !== undefined && options.maxProtectBytes !== undefined ?
      options.maxProtectBytes : HDC_MAX_PROTECT_BYTES;
    if (!(this.maxPayloadBytes > 0)) {
      throw new HdcError(HdcErrorCode.InvalidArgument, 'maxPayloadBytes must be > 0');
    }
  }

  get bufferedBytes(): number {
    return this.end - this.begin;
  }

  reset(): void {
    this.begin = 0;
    this.end = 0;
    this.failed = false;
  }

  push(chunk: Uint8Array): HdcFrame[] {
    if (this.failed) {
      throw new HdcError(HdcErrorCode.Protocol, 'HDC frame decoder is in failed state; reconnect required');
    }
    if (chunk.length === 0) {
      return [];
    }
    this.append(chunk);
    const frames: HdcFrame[] = [];
    try {
      while (this.end - this.begin >= HDC_HEADER_SIZE) {
        const base = this.begin;
        if (this.buffer[base] !== HDC_MAGIC_0 || this.buffer[base + 1] !== HDC_MAGIC_1) {
          throw new HdcError(HdcErrorCode.Protocol,
            'bad HDC frame magic: 0x' + this.hex(this.buffer[base]) + this.hex(this.buffer[base + 1]) +
            ' (expected "HW")');
        }
        const protocolVer = this.buffer[base + 4];
        if (protocolVer !== HDC_PROTOCOL_VERSION) {
          throw new HdcError(HdcErrorCode.Protocol,
            'unsupported HDC protocolVer: ' + String(protocolVer));
        }
        const headSize = readUInt16BE(this.buffer, base + 5);
        const dataSize = readUInt32BE(this.buffer, base + 7);
        if (headSize < 4 || headSize > this.maxProtectBytes) {
          throw new HdcError(HdcErrorCode.Protocol,
            'invalid PayloadProtect headSize: ' + String(headSize) +
            ' (allowed 4..' + String(this.maxProtectBytes) + ')');
        }
        if (dataSize > this.maxPayloadBytes) {
          throw new HdcError(HdcErrorCode.Protocol,
            'HDC payload dataSize ' + String(dataSize) + ' exceeds client limit ' +
            String(this.maxPayloadBytes));
        }
        const total = HDC_HEADER_SIZE + headSize + dataSize;
        if (this.end - base < total) {
          break;
        }
        const protect = decodeProtect(this.buffer, base + HDC_HEADER_SIZE, base + HDC_HEADER_SIZE + headSize);
        const payloadStart = base + HDC_HEADER_SIZE + headSize;
        const payload = this.buffer.slice(payloadStart, payloadStart + dataSize);
        if (protect.checkSum !== 0) {
          const actual = hdcChecksum(payload);
          if (actual !== protect.checkSum) {
            throw new HdcError(HdcErrorCode.Protocol,
              'HDC frame checksum mismatch: header ' + String(protect.checkSum) + ', computed ' + String(actual));
          }
        }
        frames.push({
          channelId: protect.channelId,
          command: protect.command,
          payload: payload,
          checkSum: protect.checkSum,
          protocolVersion: protocolVer
        });
        this.begin = base + total;
      }
    } catch (err) {
      this.failed = true;
      // 出错后丢弃缓冲，防止继续解析不可信数据；连接由上层关闭。
      this.begin = 0;
      this.end = 0;
      if (err instanceof HdcError) {
        throw err;
      }
      throw new HdcError(HdcErrorCode.Protocol, 'failed to decode HDC frame: ' + String(err));
    }
    if (this.begin === this.end) {
      this.begin = 0;
      this.end = 0;
    } else if (this.begin > 0) {
      this.buffer.copyWithin(0, this.begin, this.end);
      this.end = this.end - this.begin;
      this.begin = 0;
    }
    return frames;
  }

  private hex(value: number): string {
    const s = value.toString(16);
    return s.length < 2 ? '0' + s : s;
  }

  private append(chunk: Uint8Array): void {
    const remaining = this.end - this.begin;
    const needed = remaining + chunk.length;
    if (this.begin > 0) {
      this.buffer.copyWithin(0, this.begin, this.end);
      this.begin = 0;
      this.end = remaining;
    }
    if (needed > this.buffer.length) {
      let capacity = this.buffer.length === 0 ? 4096 : this.buffer.length;
      while (capacity < needed) {
        capacity = capacity * 2;
      }
      // 单帧大小已受 maxPayloadBytes + 头/保护上限约束；容量不会超过 needed 的 2 倍。
      const next = new Uint8Array(capacity);
      next.set(this.buffer.subarray(0, this.end), 0);
      this.buffer = next;
    }
    this.buffer.set(chunk, this.end);
    this.end += chunk.length;
  }
}
