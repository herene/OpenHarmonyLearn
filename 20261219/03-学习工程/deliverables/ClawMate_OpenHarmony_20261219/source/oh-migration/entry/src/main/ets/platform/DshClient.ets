import { http, socket } from '@kit.NetworkKit';
import { util } from '@kit.ArkTS';
import { AppEvents, RunResult, Settings } from '../core/Types';
import { RunScope } from '../core/RunScope';
import {
  describeTurnEnd, DshRecord, DshRpcResponse, DshRpcResult, DshValue,
  extractAssistantText, extractDshCookie, findLastTurnEnd, normalizeDshBaseUrl, parseDshAuthority
} from '../core/DshProtocol';

interface DshRpcPayload {
  args: Object;
}

interface DshRpcRequest {
  type: string;
  rpcId: string;
  method: string;
  payload: DshRpcPayload;
}

interface DshCreateRequest {
  cwd?: string;
}

interface DshCreateArgs {
  request: DshCreateRequest;
}

interface DshStateArgs {
  request: DshStateRequest;
}

interface DshPromptItem {
  type: string;
  text: string;
}

interface DshStateRequest {
  sessionId: string;
}

interface DshPromptRequest {
  requestId: string;
  sessionId: string;
  mode: string;
  content: DshPromptItem[];
}

interface DshPromptArgs {
  request: DshPromptRequest;
}

interface DshWaitRequest {
  sessionId: string;
  timeoutMs: number;
  afterSeq: number;
  maxMessages: number;
}

interface DshWaitArgs {
  request: DshWaitRequest;
}

interface DshSessionAddress {
  kind: string;
  sessionId: string;
}

interface DshEventsRequest {
  address: DshSessionAddress;
  throughSeq: number;
  maxMessages: number;
}

interface DshEventsArgs {
  request: DshEventsRequest;
}

interface DshCancelRequest {
  sessionId: string;
}

interface DshCancelArgs {
  request: DshCancelRequest;
}

interface DshGetHeaders {
}

interface DshJsonHeaders {
  'Content-Type': string;
  'Cookie': string;
}

class DshRemoteFailure extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

export class DshClient {
  private baseUrl: string;
  private token: string;
  private cwd: string;
  private sessionId: string;
  private cookie: string = '';
  private activeRequest: http.HttpRequest | null = null;

  constructor(settings: Settings) {
    this.baseUrl = normalizeDshBaseUrl(settings.dshUrl);
    this.token = settings.dshToken.trim();
    this.cwd = settings.dshCwd.trim();
    this.sessionId = settings.dshSessionId.trim();
  }

  getSessionId(): string {
    return this.sessionId;
  }

  async runTask(task: string, scope: RunScope, events: AppEvents): Promise<RunResult> {
    if (!this.token) { throw new Error('请先在设置中填写 DSH launch token（仅保存在本次运行内存中）。'); }
    events.phase('连接 DSH');
    await this.connect(scope);
    scope.check();
    if (!this.sessionId) {
      events.phase('创建 DSH 会话');
      let createRequest: DshCreateRequest = {};
      if (this.cwd) { createRequest.cwd = this.cwd; }
      let createArgs: DshCreateArgs = { request: createRequest };
      let created = await this.call('session/create', createArgs, scope);
      if (!created.sessionId) { throw new Error('DSH session/create 没有返回 sessionId。'); }
      this.sessionId = created.sessionId;
      events.log('DSH 会话已创建。');
    }
    let stateRequest: DshStateRequest = { sessionId: this.sessionId };
    let stateArgs: DshStateArgs = { request: stateRequest };
    let state = await this.call('session/state', stateArgs, scope);
    let baseline = typeof state.cursor === 'number' ? state.cursor : -1;
    let requestId = util.generateRandomUUID(false);
    events.phase('提交任务到 DSH');
    let promptItem: DshPromptItem = { type: 'text', text: task };
    let promptItems: DshPromptItem[] = [promptItem];
    let promptRequest: DshPromptRequest = {
      requestId: requestId, sessionId: this.sessionId, mode: 'queue', content: promptItems
    };
    let promptArgs: DshPromptArgs = { request: promptRequest };
    let accepted = await this.call('session/prompt', promptArgs, scope);
    if (accepted.accepted !== true) { throw new Error('DSH 没有确认接受任务，不能当作已开始。'); }
    events.log('DSH 已接受任务，等待远端完成。');
    let cursor = baseline;
    let finalText = '';
    let terminal = false;
    let polls = 0;
    while (scope.remaining() > 0) {
      scope.check();
      polls++;
      events.phase('DSH 执行中 · 等待 ' + polls);
      let waitRequest: DshWaitRequest = {
        sessionId: this.sessionId, afterSeq: cursor, timeoutMs: 15000, maxMessages: 50
      };
      let waitArgs: DshWaitArgs = { request: waitRequest };
      let result = await this.rpcRaw('session/wait', waitArgs, scope);
      if (result.ok !== true) {
        let error = result.error;
        let code = error !== undefined && error.code !== undefined ? error.code : 'unknown';
        if (code === 'session/wait-timeout') { continue; }
        let message = error !== undefined && error.message !== undefined ? error.message : code;
        throw new Error('DSH session/wait 失败 [' + code + ']：' + message);
      }
      let value = result.value;
      if (value === undefined) { throw new Error('DSH session/wait 返回缺少 value。'); }
      if (value.state !== undefined && typeof value.state.cursor === 'number') { cursor = value.state.cursor; }
      if (value.output !== undefined) {
        let text = extractAssistantText(value.output.records || []);
        if (text) { finalText = text; }
      }
      if (value.reason === 'input-required') {
        return { status: 'suspended', message: 'DSH 正在等待电脑端人工确认或回答，App 不能代为批准；请在电脑端处理后重试。' };
      }
      if (value.reason === 'idle') { terminal = true; break; }
      if (value.reason === 'timeout') { continue; }
      if (value.reason !== undefined) { throw new Error('DSH session/wait 返回未知状态：' + value.reason); }
    }
    if (!terminal) { return { status: 'suspended', message: '等待 DSH 结果超时，任务可能仍在电脑端运行；请稍后重试或取消该会话。' }; }
    let address: DshSessionAddress = { kind: 'session', sessionId: this.sessionId };
    let eventsRequest: DshEventsRequest = { address: address, throughSeq: cursor, maxMessages: 100 };
    let eventsArgs: DshEventsArgs = { request: eventsRequest };
    let end = await this.rpcRaw('session/events', eventsArgs, scope);
    if (end.ok !== true || end.value === undefined) {
      let error = end.error;
      let message = error !== undefined && error.message !== undefined ? error.message : '未返回事件';
      throw new Error('无法读取 DSH 任务终态：' + message);
    }
    let records: DshRecord[] = end.value.records || [];
    let turnEnd = findLastTurnEnd(records, baseline);
    events.log('DSH 终态：' + (turnEnd.found ? turnEnd.kind : '未找到 turn/end'));
    if (turnEnd.kind === 'aborted') {
      return { status: 'cancelled', message: 'DSH 任务已取消。' };
    }
    if (!turnEnd.found || turnEnd.kind !== 'completed') {
      return { status: 'failed', message: describeTurnEnd(turnEnd) };
    }
    if (!finalText) {
      return { status: 'failed', message: 'DSH 标记完成，但没有返回可展示的最终文本结果。' };
    }
    return { status: 'success', message: finalText };
  }

  private async connect(scope: RunScope): Promise<void> {
    if (/^https:\/\//i.test(this.baseUrl)) {
      throw new Error('当前客户端仅支持 http:// 的 DSH Web Host；HTTPS 证书校验尚未实现。');
    }
    let endpoint = parseDshAuthority(this.baseUrl);
    let base = this.baseUrl.replace(/^https?:\/\//i, '');
    let slash = base.indexOf('/');
    let prefix = slash >= 0 ? base.substring(slash) : '';
    if (prefix.endsWith('/')) { prefix = prefix.substring(0, prefix.length - 1); }
    let path = prefix + '/connect?token=' + encodeURIComponent(this.token) + '&interactions=none';
    let headersText = await this.rawConnect(scope, endpoint.host, endpoint.port, endpoint.authority, path);
    let statusMatch = /^HTTP\/[0-9.]+\s+([0-9]+)/.exec(headersText);
    let status = statusMatch !== null ? Number(statusMatch[1]) : 0;
    if (status === 401) { throw new Error('DSH 认证失败（401）：launch token 无效或已过期，请从电脑端重新获取。'); }
    if (status !== 302) {
      throw new Error('DSH 认证接口返回 HTTP ' + status + '，预期 302 重定向与 Set-Cookie。');
    }
    try {
      this.cookie = extractDshCookie(headersText);
    } catch (e) {
      throw new Error('DSH 返回 302 但没有有效的 dsh-auth Cookie。');
    }
  }

  // /connect 必须手动处理 302 并读取 Set-Cookie；OH http 的自动重定向会在此处报错。
  // 因此只对这一次无请求体的认证 GET 使用 TCP，后续业务 RPC 仍走 @ohos.net.http。
  private async rawConnect(scope: RunScope, host: string, port: number, authority: string,
    path: string): Promise<string> {
    let tcp: socket.TCPSocket = socket.constructTCPSocketInstance();
    let chunks = new Uint8Array(0);
    let settled = false;
    let timer = -1;
    let resolveHeader: ((value: string) => void) | null = null;
    let rejectHeader: ((reason: Error) => void) | null = null;
    let headerPromise = new Promise<string>((resolve, reject): void => {
      resolveHeader = resolve;
      rejectHeader = reject;
    });
    // 在 await bind/connect 之前挂接，避免早期 socket error 形成未处理拒绝。
    headerPromise.catch((): void => {});
    let fail = (message: string): void => {
      if (settled) { return; }
      settled = true;
      if (rejectHeader !== null) { rejectHeader(new Error(message)); }
    };
    let onStop = (): void => {
      try { tcp.close().catch((): void => {}); } catch (e) { /* 已关闭。 */ }
      try { scope.check(); } catch (e) { fail((e as Error).message); }
    };
    scope.subscribe(onStop);
    timer = setTimeout((): void => { fail('DSH 认证请求超时。'); }, Math.min(8000, scope.remaining()));
    tcp.on('message', (info: socket.SocketMessageInfo): void => {
      if (settled) { return; }
      let incoming = new Uint8Array(info.message);
      let merged = new Uint8Array(chunks.length + incoming.length);
      merged.set(chunks, 0);
      merged.set(incoming, chunks.length);
      chunks = merged;
      let decoded = util.TextDecoder.create('utf-8').decodeToString(chunks);
      let end = decoded.indexOf('\r\n\r\n');
      if (end >= 0) {
        settled = true;
        clearTimeout(timer);
        if (resolveHeader !== null) { resolveHeader(decoded.substring(0, end)); }
      }
    });
    tcp.on('error', (err: Error): void => { fail('DSH 认证连接错误：' + err.message); });
    tcp.on('close', (): void => {
      if (!settled) { fail('DSH 在返回认证响应前关闭了连接。'); }
    });
    let requestText = 'GET ' + path + ' HTTP/1.1\r\nHost: ' + authority +
      '\r\nAccept: */*\r\nConnection: close\r\n\r\n';
    try {
      await tcp.bind({ address: '0.0.0.0', port: 0, family: 1 });
      await tcp.connect({ address: { address: host, port: port, family: 1 }, timeout: 5000 });
      let payload = new util.TextEncoder().encodeInto(requestText);
      let data = new ArrayBuffer(payload.length);
      new Uint8Array(data).set(payload);
      await tcp.send({ data: data });
      return await headerPromise;
    } catch (e) {
      scope.check();
      let err = e as Error;
      if (err.message.indexOf('DSH ') === 0) { throw err; }
      throw new Error('无法连接 DSH：' + err.message + '。请检查电脑端 Web Host、WiFi、地址与端口。');
    } finally {
      clearTimeout(timer);
      scope.unsubscribe(onStop);
      try { await tcp.close(); } catch (e) { /* 已关闭。 */ }
    }
  }

  private async call(method: string, args: Object, scope: RunScope): Promise<DshValue> {
    let result = await this.rpcRaw(method, args, scope);
    if (result.ok !== true) {
      let error = result.error;
      let code = error !== undefined && error.code !== undefined ? error.code : 'unknown';
      let message = error !== undefined && error.message !== undefined ? error.message : '没有错误详情';
      throw new DshRemoteFailure(code, 'DSH ' + method + ' 失败 [' + code + ']：' + message);
    }
    return result.value !== undefined ? result.value : {};
  }

  private async rpcRaw(method: string, args: Object, scope: RunScope): Promise<DshRpcResult> {
    let rpcId = util.generateRandomUUID(false);
    let envelope: DshRpcRequest = {
      type: 'client-request', rpcId: rpcId, method: method, payload: { args: args }
    };
    let headers: DshJsonHeaders = {
      'Content-Type': 'application/json', 'Cookie': this.cookie
    };
    let response = await this.httpCall(scope, this.baseUrl + '/api/' + method,
      http.RequestMethod.POST, JSON.stringify(envelope), headers, 40000);
    let status = response.responseCode as number;
    if (status === 401) { throw new Error('DSH 认证已失效（401），请重新填写最新 launch token。'); }
    if (status === 403) { throw new Error('DSH 拒绝来源（403）：请确认地址、端口和 Host 与监听地址一致。'); }
    if (status === 404) { throw new Error('DSH 不提供接口 /api/' + method + '（404），请核对 DSH 版本。'); }
    if (status !== 200) { throw new Error('DSH ' + method + ' 返回 HTTP ' + status + '。'); }
    let parsed: DshRpcResponse;
    try {
      parsed = JSON.parse(response.result as string) as DshRpcResponse;
    } catch (e) {
      throw new Error('DSH ' + method + ' 返回了非 JSON 内容。');
    }
    if (parsed.type !== 'server-response' || parsed.rpcId !== rpcId || parsed.result === undefined) {
      throw new Error('DSH RPC 响应格式不匹配，无法确认调用结果。');
    }
    return parsed.result;
  }

  private async httpCall(scope: RunScope, url: string, method: http.RequestMethod, body: string,
    header: Object, readTimeout: number): Promise<http.HttpResponse> {
    scope.check();
    let request = http.createHttp();
    let rejectPending: ((reason: Error) => void) | null = null;
    let release = (): void => {
      if (this.activeRequest === request) { this.activeRequest = null; }
      try { request.destroy(); } catch (e) { /* 已销毁。 */ }
    };
    let onStop = (): void => {
      if (rejectPending !== null) {
        try { scope.check(); } catch (e) { rejectPending(e as Error); }
      }
      release();
    };
    try {
      this.activeRequest = request;
      let milliseconds = Math.min(readTimeout, scope.remaining());
      if (milliseconds <= 0) { throw new Error('DSH 请求时间已用尽。'); }
      let options: http.HttpRequestOptions = {
        method: method, header: header,
        connectTimeout: Math.min(10000, milliseconds), readTimeout: milliseconds,
        expectDataType: http.HttpDataType.STRING, maxLimit: 8 * 1024 * 1024,
        usingCache: false
      };
      if (body) { options.extraData = body; }
      let response = await new Promise<http.HttpResponse>((resolve, reject): void => {
        rejectPending = reject;
        scope.subscribe(onStop);
        request.request(url, options).then(resolve).catch(reject);
      });
      scope.check();
      return response;
    } catch (e) {
      scope.check();
      let err = e as Error;
      if (err.message.indexOf('DSH ') === 0) { throw err; }
      throw new Error('无法连接 DSH：' + err.message + '。请检查电脑端 Web Host、WiFi、地址与端口。');
    } finally {
      scope.unsubscribe(onStop);
      rejectPending = null;
      release();
    }
  }

  // 停止按钮调用：独立短请求取消远端当前轮次，不依赖已被 stop 的 RunScope。
  async cancel(): Promise<void> {
    if (!this.sessionId || !this.cookie) { return; }
    let rpcId = util.generateRandomUUID(false);
    let cancelRequest: DshCancelRequest = { sessionId: this.sessionId };
    let cancelArgs: DshCancelArgs = { request: cancelRequest };
    let envelope: DshRpcRequest = {
      type: 'client-request', rpcId: rpcId, method: 'session/cancel',
      payload: { args: cancelArgs }
    };
    let request = http.createHttp();
    try {
      await request.request(this.baseUrl + '/api/session/cancel', {
        method: http.RequestMethod.POST,
        header: { 'Content-Type': 'application/json', 'Cookie': this.cookie },
        extraData: JSON.stringify(envelope), expectDataType: http.HttpDataType.STRING,
        connectTimeout: 3000, readTimeout: 5000, maxLimit: 1024 * 1024, usingCache: false
      });
    } catch (e) {
      // 主请求已由 scope.stop 取消，远端取消是尽力而为；UI 仍显示用户主动取消。
    } finally {
      try { request.destroy(); } catch (e) { /* 已销毁。 */ }
    }
  }
}
