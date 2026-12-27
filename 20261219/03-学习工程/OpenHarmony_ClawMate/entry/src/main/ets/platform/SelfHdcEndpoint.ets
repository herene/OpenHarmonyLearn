export interface SelfHdcEndpoint {
  host: string;
  port: number;
}

export const DEFAULT_HDC_HOST: string = '127.0.0.1';
export const DEFAULT_HDC_PORT: number = 8710;

export function parseSelfHdcEndpoint(value: string): SelfHdcEndpoint {
  let text = value.trim();
  if (!text) { return { host: DEFAULT_HDC_HOST, port: DEFAULT_HDC_PORT }; }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(text)) {
    if (!/^(?:tcp|http):\/\//i.test(text)) { throw new Error('Self-HDC 地址仅支持 tcp:// 或 http:// 形式。'); }
    text = text.replace(/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//, '');
  }
  let slash = text.indexOf('/');
  if (slash >= 0) { text = text.substring(0, slash); }
  if (!text || /\s/.test(text)) { throw new Error('Self-HDC 地址不能为空或包含空白。'); }
  let host = '';
  let port = DEFAULT_HDC_PORT;
  if (text.startsWith('[')) {
    let end = text.indexOf(']');
    if (end < 0) { throw new Error('Self-HDC IPv6 地址缺少右括号。'); }
    host = text.substring(1, end);
    let rest = text.substring(end + 1);
    if (rest) {
      if (!rest.startsWith(':')) { throw new Error('Self-HDC 地址端口格式错误。'); }
      port = Number(rest.substring(1));
    }
  } else {
    let colon = text.lastIndexOf(':');
    if (colon >= 0) {
      host = text.substring(0, colon);
      let portText = text.substring(colon + 1);
      if (!/^\d+$/.test(portText)) { throw new Error('Self-HDC 端口必须是数字。'); }
      port = Number(portText);
    } else {
      host = text;
    }
  }
  if (!host) { throw new Error('Self-HDC 主机不能为空。'); }
  if (!Number.isInteger(port) || port < 1 || port > 65535) { throw new Error('Self-HDC 端口必须在 1–65535 之间。'); }
  return { host: host, port: port };
}
