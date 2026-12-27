// Pure helpers for the on-device Qwen3-0.6B path (llama-completion via Self-HDC).
// No @kit imports here so the Node tests can load this file through tests/loader.cjs.
import { Attachment } from './Types';

export const LOCAL_MODEL_DIR: string = '/data/local/tmp/llama_model';
export const LOCAL_MODEL_FILE: string = 'Qwen3-0.6B-Q8_0.gguf';
export const LOCAL_BINARY: string = './llama-completion';
export const LOCAL_CONTEXT_SIZE: number = 2048;
export const LOCAL_MAX_TOKENS: number = 256;
export const LOCAL_THREADS: number = 2;
export const LOCAL_BATCH_THREADS: number = 2;
// Qwen3 tokenizes Chinese close to one token per character. 1400 characters
// plus the chat template and 256 output tokens stays below the 2048 context.
export const LOCAL_MAX_INPUT_CHARS: number = 1400;
export const LOCAL_TIMEOUT_MS: number = 180000;
export const LOCAL_END_MARKER: string = '[end of text]';
export const LOCAL_PROMPT_PREFIX: string = '/data/local/tmp/clawmate_prompt_';

/** The single Qwen3 chat-template user turn used by the lab (empty think block). */
export function buildLocalPrompt(question: string): string {
  return '<|im_start|>user\n' + question + '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n';
}

/** Text-only question: append imported UTF-8 text files like the remote path does. */
export function makeLocalQuestion(question: string, attachments: Attachment[]): string {
  let text: string = question.trim();
  for (let file of attachments) {
    if (file.kind === 'text') {
      text += '\n\n[资料 ' + file.name + ']\n' + file.text;
    }
  }
  return text;
}

export function validateLocalInput(text: string): void {
  if (!text.trim()) { throw new Error('问题不能为空。'); }
  if (text.indexOf('\0') >= 0) { throw new Error('本地模型输入包含非法空字符。'); }
  if (text.length > LOCAL_MAX_INPUT_CHARS) {
    throw new Error('本地模型输入过长（' + text.length + ' 字符，最多 ' + LOCAL_MAX_INPUT_CHARS +
      ' 字符）。请缩短问题或移除过长文本资料，或在设置中关闭「优先使用板载本地模型」。');
  }
}

export function buildLocalTempPath(nonce: string): string {
  if (!/^[A-Za-z0-9_-]+$/.test(nonce)) { throw new Error('本地推理临时文件名无效。'); }
  return LOCAL_PROMPT_PREFIX + nonce + '.txt';
}

export function validateBase64(text: string): string {
  let clean: string = text.replace(/\s+/g, '');
  if (!/^[A-Za-z0-9+/=]+$/.test(clean)) { throw new Error('本地提示词编码无效。'); }
  return clean;
}

/** llama-completion writes only the completion to stdout; stderr carries logs. */
export function parseLocalOutput(output: string): string {
  let text: string = output.replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim();
  if (text.endsWith(LOCAL_END_MARKER)) {
    text = text.substring(0, text.length - LOCAL_END_MARKER.length).trim();
  }
  if (!text) { throw new Error('本地模型没有返回内容。'); }
  return text;
}
