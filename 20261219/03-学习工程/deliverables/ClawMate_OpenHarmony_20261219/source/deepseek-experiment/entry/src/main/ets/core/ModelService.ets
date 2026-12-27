import { ModelBody, ModelResponse, Settings } from './Types';
import { chatEndpoint } from './Domain';
import { RunScope } from './RunScope';
import { requestJson } from '../platform/HttpJson';
import { DEFAULT_MODEL_NAME } from './TeacherDefaults';

// 只有 DeepSeek 官方端点 + deepseek-* 模型才使用 DeepSeek 的关闭思考/JSON 输出参数。
export function isDeepSeekOfficial(settings: Settings): boolean {
  let url = settings.modelUrl.trim().toLowerCase().replace(/\/+$/, '');
  let officialHost = url === 'https://api.deepseek.com' || url.indexOf('https://api.deepseek.com/') === 0;
  return officialHost && settings.model.trim().toLowerCase().indexOf('deepseek-') === 0;
}

// structured=true 时调用方要求模型只返回 JSON 对象；普通资料问答保持自然语言回答。
export async function complete(settings: Settings, body: ModelBody, scope: RunScope,
  onDiagnostic?: (line: string) => void, structured: boolean = false): Promise<string> {
  if (!settings.model.trim()) { throw new Error('请先在设置中填写模型名称。'); }
  // 每次请求重新组装 payload，避免把某一家模型的专有参数带给另一家。
  let payload: ModelBody = {
    model: body.model, messages: body.messages, temperature: body.temperature, max_tokens: body.max_tokens
  };
  if (isDeepSeekOfficial(settings)) {
    // 不能把 Qwen/vLLM 专有的 chat_template_kwargs 发给 DeepSeek 官方 API。
    payload.thinking = { type: 'disabled' };
    if (structured) {
      payload.response_format = { type: 'json_object' };
    }
  } else if (settings.model === DEFAULT_MODEL_NAME) {
    payload.chat_template_kwargs = { enable_thinking: false };
  }
  let response = await requestJson<ModelResponse>(
    chatEndpoint(settings.modelUrl), JSON.stringify(payload), scope, settings.modelKey, 2, onDiagnostic);
  let choices = response.choices || [];
  let answer = choices.length > 0 && choices[0].message !== undefined ? choices[0].message!.content || '' : '';
  if (typeof answer !== 'string' || !answer.trim()) { throw new Error('模型返回了空回复或不支持的内容格式。'); }
  return answer;
}
