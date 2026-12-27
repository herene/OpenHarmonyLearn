import { DEFAULT_MODEL_URL, DEFAULT_MODEL_NAME, DEFAULT_MODEL_KEY } from './TeacherDefaults';

export interface Attachment {
  id: string;
  name: string;
  kind: string;
  path: string;
  preview: string;
  mime: string;
  size: number;
  text: string;
}

export interface Note {
  id: string;
  text: string;
  createdAt: number;
  attachments: Attachment[];
}

export interface Settings {
  modelUrl: string;
  model: string;
  modelKey: string;
  vision: boolean;
  bridgeUrl: string;
  bridgeToken: string;
  dshUrl: string;
  dshToken: string;
  dshSessionId: string;
  dshCwd: string;
}

export function defaultSettings(): Settings {
  return { modelUrl: DEFAULT_MODEL_URL, model: DEFAULT_MODEL_NAME, modelKey: DEFAULT_MODEL_KEY,
    vision: true, bridgeUrl: '127.0.0.1:8710', bridgeToken: '',
    dshUrl: '', dshToken: '', dshSessionId: '', dshCwd: '' };
}

export interface ContentPart {
  type: string;
  text?: string;
  image_url?: ImageUrl;
}
export interface ImageUrl { url: string; }
export interface ModelMessage { role: string; content: string | ContentPart[]; }
export interface ModelTemplate { enable_thinking: boolean; }
export interface ModelThinking { type: string; }
export interface ModelResponseFormat { type: string; }
export interface ModelBody {
  model: string; messages: ModelMessage[]; temperature: number; max_tokens: number;
  // Qwen / vLLM 专用（仅非 DeepSeek 路径设置）。
  chat_template_kwargs?: ModelTemplate;
  // DeepSeek 官方 API：显式关闭思考；结构化任务可要求 JSON object。
  thinking?: ModelThinking;
  response_format?: ModelResponseFormat;
}
export interface ModelChoice { message?: ModelAnswer; }
export interface ModelAnswer { content?: string; }
export interface ModelResponse { choices?: ModelChoice[]; }
export interface BridgeApp { name: string; bundle: string; ability: string; startUri?: string; searchUriTemplate?: string; }
export interface Capabilities { screenshot: boolean; actions: boolean; apps: BridgeApp[]; reason: string; }
export interface Session { id: string; }
export interface ScreenTarget { id: string; label: string; x: number; y: number; }
export interface Screenshot { base64: string; mime: string; width: number; height: number; targets?: ScreenTarget[]; text?: string; }
export interface Plan { bundle: string; task: string; query?: string; }
export interface Action {
  action: string;
  target?: string;
  bundle?: string;
  x?: number;
  y?: number;
  x2?: number;
  y2?: number;
  text?: string;
  replace?: boolean;
  submit?: boolean;
  status?: string;
  summary?: string;
}
export interface Receipt { message: string; }
export interface RunResult { status: string; message: string; }
export interface AppEvents {
  log: (line: string) => void;
  phase: (phase: string) => void;
  // 实验用可选计时/重试诊断；普通日志仍由 log 输出。
  report?: (line: string) => void;
}
