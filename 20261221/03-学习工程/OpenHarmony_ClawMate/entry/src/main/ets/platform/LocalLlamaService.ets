// On-device inference through the board's own hdcd (Self-HDC, 127.0.0.1:8710).
// No network service and no native library: the App writes the Qwen3 prompt to a
// temporary board file, runs the tested llama-completion binary, and parses the
// completion that is printed to stdout. llama.cpp logs stay on stderr (/dev/null).
import { util } from '@kit.ArkTS';
import { Attachment, Settings } from '../core/Types';
import { RunScope } from '../core/RunScope';
import {
  LOCAL_BATCH_THREADS, LOCAL_BINARY, LOCAL_CONTEXT_SIZE, LOCAL_MAX_TOKENS,
  LOCAL_MODEL_DIR, LOCAL_MODEL_FILE, LOCAL_THREADS, LOCAL_TIMEOUT_MS, buildLocalPrompt,
  buildLocalTempPath, makeLocalQuestion, parseLocalOutput, validateBase64, validateLocalInput
} from '../core/LocalInference';
import { createHdcSelfHdcClient, HdcShellClient, ShellResult } from './hdc';
import { parseSelfHdcEndpoint } from './SelfHdcEndpoint';
import { shellCommand, shellQuote } from './ShellQuote';

function localErrorText(exitCode: number): string {
  return '本地推理失败（退出码 ' + exitCode.toString() + '）。请确认板端 ' + LOCAL_MODEL_DIR +
    ' 下有 llama-completion 和 ' + LOCAL_MODEL_FILE + '，并确认 Self-HDC 地址可用。';
}

// Cancelling the HDC shell only closes the TCP channel; hdcd keeps the child
// process alive. A second short Self-HDC command reads the PID file written by
// the inference command and terminates that exact process, then cleans the files.
async function terminateLocalProcess(host: string, port: number, promptPath: string, pidPath: string): Promise<void> {
  let killer: HdcShellClient = createHdcSelfHdcClient({
    host: host, port: port, connectTimeoutMs: 3000, handshakeTimeoutMs: 4000, commandTimeoutMs: 14000
  });
  let qPrompt: string = shellQuote(promptPath);
  let qPid: string = shellQuote(pidPath);
  let script: string = 'i=0\nwhile [ "$i" -lt 8 ]; do\n' +
    '  if [ -f ' + qPid + ' ]; then\n' +
    '    pid=$(cat ' + qPid + ' 2>/dev/null)\n' +
    '    if [ -n "$pid" ]; then kill "$pid" 2>/dev/null; fi\n' +
    '    sleep 1\n' +
    '    if [ ! -f ' + qPid + ' ]; then break; fi\n' +
    '  else\n' +
    '    sleep 1\n' +
    '  fi\n' +
    '  i=$((i+1))\n' +
    'done\n' +
    'rm -f ' + qPrompt + ' ' + qPid + '\nexit 0';
  try {
    await killer.shell(script, { timeoutMs: 14000 });
  } catch (e) {
    /* best-effort cleanup after the user already cancelled/timed out */
  } finally {
    try { await killer.close(); } catch (e) { /* ignore cleanup close failure */ }
  }
}

export async function completeLocal(question: string, attachments: Attachment[], settings: Settings,
  scope: RunScope, report: (line: string) => void): Promise<string> {
  if (attachments.some((a: Attachment): boolean => a.kind === 'image')) {
    throw new Error('板载 Qwen3-0.6B 是纯文本模型，不能读取图片。请移除图片，或在设置中关闭「优先使用板载本地模型」。');
  }
  let text: string = makeLocalQuestion(question, attachments);
  validateLocalInput(text);
  let prompt: string = buildLocalPrompt(text);
  let nonce: string = Date.now().toString() + '_' + Math.floor(Math.random() * 1000000000).toString();
  let promptPath: string = buildLocalTempPath(nonce);
  let pidPath: string = promptPath + '.pid';
  let bytes: Uint8Array = new util.TextEncoder().encodeInto(prompt);
  let encoded: string = validateBase64(new util.Base64Helper().encodeToStringSync(bytes));

  let endpoint = parseSelfHdcEndpoint(settings.bridgeUrl);
  let timeoutMs: number = Math.max(1000, Math.min(LOCAL_TIMEOUT_MS, scope.remaining()));
  let client: HdcShellClient = createHdcSelfHdcClient({
    host: endpoint.host, port: endpoint.port,
    connectTimeoutMs: 4000, handshakeTimeoutMs: 6000, commandTimeoutMs: timeoutMs
  });
  let onStop = (): void => {
    client.cancel().catch((): void => { /* scope.check() reports the real terminal state. */ });
  };
  let completed: boolean = false;
  let started: number = Date.now();
  report('本地模型：通过 Self-HDC 启动 llama-completion（' + text.length.toString() + ' 字符，上下文 ' +
    LOCAL_CONTEXT_SIZE.toString() + '，最多 ' + LOCAL_MAX_TOKENS.toString() + ' token，线程 ' +
    LOCAL_THREADS.toString() + '/' + LOCAL_BATCH_THREADS.toString() + '）');
  scope.subscribe(onStop);
  try {
    let args: string[] = [
      LOCAL_BINARY, '-m', LOCAL_MODEL_FILE, '-no-cnv', '--no-display-prompt', '--no-escape',
      '-f', promptPath, '-c', LOCAL_CONTEXT_SIZE.toString(), '-n', LOCAL_MAX_TOKENS.toString(),
      '-t', LOCAL_THREADS.toString(), '-tb', LOCAL_BATCH_THREADS.toString(), '-ngl', '0', '--temp', '0'
    ];
    // The base64 alphabet is shell-safe (also validated above). Prompt text itself
    // is never placed on a shell command line; it is decoded to a temporary file.
    let decodePrompt: string = 'printf %s ' + encoded + ' | base64 -d > ' + shellQuote(promptPath);
    // Run llama-completion in the background so the shell can record its PID,
    // wait for it, then remove the temporary prompt + PID files. The App-side
    // stop path uses that PID to really terminate board-side inference.
    let command: string = decodePrompt + '\ncd ' + shellQuote(LOCAL_MODEL_DIR) + ' || exit 1\n' +
      shellCommand(args) + ' 2>/dev/null &\nchild=$!\nprintf %s "$child" > ' + shellQuote(pidPath) +
      '\nwait "$child"\nrc=$?\nrm -f ' + shellQuote(promptPath) + ' ' + shellQuote(pidPath) + '\nexit $rc';

    let result: ShellResult;
    try {
      result = await client.shell(command, { timeoutMs: timeoutMs });
    } catch (e) {
      scope.check();
      let message: string = (e as Error).message;
      if (message.indexOf('timed out') >= 0) {
        throw new Error('本地推理超时（' + Math.round(timeoutMs / 1000).toString() + ' 秒）。请缩短问题后重试。');
      }
      if (message.indexOf('ECONNREFUSED') >= 0 || message.indexOf('connect') >= 0) {
        throw new Error('无法连接本机 hdcd（Self-HDC ' + settings.bridgeUrl + '）：' + message);
      }
      throw e as Error;
    }
    if (!result.exitCodeKnown) {
      throw new Error('本地推理没有返回退出码，Self-HDC 连接可能已中断。请重试。');
    }
    if (!result.ok) {
      throw new Error(localErrorText(result.exitCode));
    }
    let reply: string = parseLocalOutput(result.output);
    completed = true;
    report('本地推理完成：' + (Date.now() - started).toString() + ' ms，输出 ' + reply.length.toString() + ' 字符');
    return reply;
  } finally {
    scope.unsubscribe(onStop);
    try { await client.close(); } catch (e) { /* closing a finished request must not hide its result. */ }
    if (!completed) {
      terminateLocalProcess(endpoint.host, endpoint.port, promptPath, pidPath).catch((): void => { /* best effort */ });
    }
  }
}
