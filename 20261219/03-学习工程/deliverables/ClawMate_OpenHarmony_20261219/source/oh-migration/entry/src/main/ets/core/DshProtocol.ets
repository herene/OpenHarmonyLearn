// DSH 0.3.0-rc.4 Web unary RPC 的纯数据解析。网络传输在 platform/DshClient.ets。
export interface DshErrorInfo {
  code?: string;
  message?: string;
  details?: Object;
}

export interface DshStateValue {
  cursor?: number;
  active?: boolean;
  running?: boolean;
  pendingInput?: Object[];
}

export interface DshContentBlock {
  type?: string;
  text?: string;
  id?: string;
  name?: string;
}

export interface DshAssistantMessage {
  content?: DshContentBlock[];
  interrupted?: boolean;
}

export interface DshEventData {
  reason?: DshEndReason;
  message?: DshAssistantMessage;
  error?: DshErrorInfo;
  interrupted?: boolean;
}

export interface DshEndReason {
  kind?: string;
  error?: DshErrorInfo;
}

export interface DshEvent {
  type?: string;
  seq?: number;
  data?: DshEventData;
}

export interface DshRecord {
  type?: string;
  event?: DshEvent;
}

export interface DshWaitOutput {
  records?: DshRecord[];
  truncated?: boolean;
}

export interface DshValue {
  sessionId?: string;
  agentPreset?: string;
  accepted?: boolean;
  cursor?: number;
  active?: boolean;
  running?: boolean;
  pendingInput?: Object[];
  reason?: string;
  state?: DshStateValue;
  output?: DshWaitOutput;
  records?: DshRecord[];
  hasMore?: boolean;
}

export interface DshRpcResult {
  ok?: boolean;
  value?: DshValue;
  error?: DshErrorInfo;
}

export interface DshRpcResponse {
  type?: string;
  rpcId?: string;
  result?: DshRpcResult;
}

export interface DshTurnEndResult {
  found: boolean;
  kind: string;
  message: string;
}

export function normalizeDshBaseUrl(value: string): string {
  let text = value.trim().replace(/\/+$/, '');
  if (!/^https?:\/\/[^\s/?#]+(?::\d+)?(?:\/[^\s?#]*)?$/i.test(text)) {
    throw new Error('DSH 地址必须是 http(s)://电脑地址:端口，不能包含查询字符串。');
  }
  return text;
}

export function parseDshAuthority(baseUrl: string): DshAuthority {
  let text = normalizeDshBaseUrl(baseUrl).replace(/^https?:\/\//i, '');
  let slash = text.indexOf('/');
  if (slash >= 0) { text = text.substring(0, slash); }
  let host = text;
  let port = 80;
  if (text.startsWith('[')) {
    let end = text.indexOf(']');
    host = text.substring(1, end);
    let rest = text.substring(end + 1);
    if (rest.startsWith(':')) { port = Number(rest.substring(1)); }
  } else {
    let colon = text.lastIndexOf(':');
    if (colon >= 0) {
      host = text.substring(0, colon);
      port = Number(text.substring(colon + 1));
    }
  }
  if (!host || !Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('DSH 地址或端口无效。');
  }
  return { host: host, port: port, authority: text };
}

export interface DshAuthority {
  host: string;
  port: number;
  authority: string;
}

// 从 Set-Cookie 或 HttpResponse.cookies 中提取 dsh-auth-* cookie 的 name=value。
export function extractDshCookie(raw: string): string {
  let match = /(dsh-auth-[A-Za-z0-9_-]+=v[0-9]+\.[A-Za-z0-9_.-]+)/.exec(raw);
  if (match === null) {
    throw new Error('DSH 认证响应没有返回有效的 dsh-auth Cookie。');
  }
  return match[1];
}

export function extractAssistantText(records: DshRecord[]): string {
  // wait.output.records 为新到旧；取最新一条非中断且有文字的消息。
  for (let record of records) {
    let event = record.event;
    if (event === undefined || event.type !== 'assistant/message' || event.data === undefined) { continue; }
    let message = event.data.message;
    if (message === undefined || message.interrupted === true) { continue; }
    let blocks = message.content || [];
    let parts: string[] = [];
    for (let block of blocks) {
      if (block.type === 'text' && typeof block.text === 'string' && block.text.length > 0) { parts.push(block.text); }
    }
    let text = parts.join('').trim();
    if (text) { return text; }
  }
  return '';
}

export function findLastTurnEnd(records: DshRecord[], baselineSeq: number): DshTurnEndResult {
  let kind = '';
  let message = '';
  let found = false;
  for (let record of records) {
    let event = record.event;
    if (event === undefined || event.type !== 'turn/end' || event.data === undefined) { continue; }
    if (typeof event.seq === 'number' && event.seq <= baselineSeq) { continue; }
    let reason = event.data.reason;
    if (reason === undefined) { continue; }
    found = true;
    kind = reason.kind || '';
    message = '';
    if (reason.error !== undefined) {
      message = (reason.error.message || reason.error.code || '').trim();
    }
  }
  return { found: found, kind: kind, message: message };
}

export function describeTurnEnd(result: DshTurnEndResult): string {
  if (!result.found) { return 'DSH 未返回可核对的 turn/end 终态。'; }
  if (result.kind === 'completed') { return 'DSH 已完成任务。'; }
  if (result.kind === 'aborted') { return 'DSH 任务已中止（aborted）。'; }
  if (result.kind === 'max-tokens') { return 'DSH 模型输出达到 token 上限，任务未完整完成。'; }
  if (result.kind === 'interrupted') { return 'DSH 任务被中断，未完整完成。'; }
  if (result.kind === 'blocked') { return 'DSH 任务被安全策略阻止。'; }
  if (result.kind === 'error') {
    return 'DSH 任务失败' + (result.message ? '：' + result.message : '（error）');
  }
  return 'DSH 返回未知终态：' + result.kind;
}
