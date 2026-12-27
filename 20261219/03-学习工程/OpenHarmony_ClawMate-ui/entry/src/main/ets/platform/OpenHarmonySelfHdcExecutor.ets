import { pasteboard } from '@kit.BasicServicesKit';
import { util } from '@kit.ArkTS';
import { image } from '@kit.ImageKit';
import { Action, BridgeApp, Capabilities, Screenshot, ScreenTarget, Settings } from '../core/Types';
import { RunScope } from '../core/RunScope';
import { DeviceExecutor } from './DeviceExecutor';
import { createHdcSelfHdcClient, HdcShellClient, ShellResult } from './hdc';
import { LayoutNode, normalizedToPixel, readImageDimensions, screenTargets, screenText } from './DeviceView';
import { parseSelfHdcEndpoint, SelfHdcEndpoint } from './SelfHdcEndpoint';
import { shellCommand } from './ShellQuote';

interface AppCandidate {
  name: string;
  bundle: string;
}

const HOST_BUNDLE: string = 'com.clawmate.ohstarter';
const HOST_ABILITY: string = 'EntryAbility';

export class OpenHarmonySelfHdcExecutor implements DeviceExecutor {
  private configured: string;
  private endpoint: SelfHdcEndpoint;
  private client: HdcShellClient | null = null;
  private apps: BridgeApp[] = [];
  private width: number = 0;
  private height: number = 0;
  private targets: ScreenTarget[] = [];
  private sequence: number = 0;
  private token: string = Date.now().toString() + '-' + Math.floor(Math.random() * 1000000000).toString();

  constructor(settings: Settings) {
    this.configured = settings.bridgeUrl;
    this.endpoint = parseSelfHdcEndpoint(settings.bridgeUrl);
  }

  async open(scope: RunScope): Promise<Capabilities> {
    scope.check();
    this.client = createHdcSelfHdcClient({
      host: this.endpoint.host, port: this.endpoint.port,
      connectTimeoutMs: 4000, handshakeTimeoutMs: 6000, commandTimeoutMs: 30000
    });
    let identity = await this.checked('id', scope);
    if (identity.indexOf('uid=') < 0) { throw new Error('本机 hdcd 握手成功，但没有返回有效的 shell 身份。'); }
    await this.checked('command -v aa && command -v bm && command -v snapshot_display && command -v uitest && command -v base64', scope);
    let candidates: AppCandidate[] = [
      { name: '备忘录', bundle: 'com.ohos.note' },
      { name: '计算器', bundle: 'ohos.samples.distributedcalc' },
      { name: '浏览器', bundle: 'meow.liny.browser.cat.uwu' }
    ];
    let found: BridgeApp[] = [];
    for (let candidate of candidates) {
      scope.check();
      let result = await this.invoke(shellCommand(['bm', 'dump', '-n', candidate.bundle]), scope);
      if (!result.ok) { continue; }
      let match = /"mainAbility"\s*:\s*"([^"]+)"/.exec(result.output);
      if (match !== null && match[1]) {
        found.push({ name: candidate.name, bundle: candidate.bundle, ability: match[1] });
      }
    }
    this.apps = found;
    if (found.length === 0) {
      throw new Error('本机 hdcd 已连接，但目录内没有已安装且能解析入口的备忘录、计算器或浏览器。');
    }
    return { screenshot: true, actions: true, apps: found, reason: '' };
  }

  async startApp(bundle: string, scope: RunScope, query?: string): Promise<void> {
    let app = this.findApp(bundle);
    if (query !== undefined) { throw new Error('当前目录未核验可用的搜索 URI，不能提交浏览器搜索词。'); }
    let result = await this.invoke(shellCommand(['aa', 'start', '-b', app.bundle, '-a', app.ability]), scope);
    if (!result.ok || !/(?:start.*success|success.*start)/i.test(result.output)) {
      throw new Error('aa 未确认启动 ' + app.name + '：' + this.describe(result));
    }
    await this.pause(900, scope);
  }

  async screenshot(scope: RunScope): Promise<Screenshot> {
    scope.check();
    this.sequence++;
    let remote = '/data/local/tmp/clawmate_' + this.token + '_' + this.sequence;
    let imagePath = remote + '.jpeg';
    let layoutPath = remote + '.json';
    let imageBytes: Uint8Array | null = null;
    let layoutText = '';
    try {
      let capture = await this.invoke(shellCommand(['snapshot_display', '-f', imagePath]), scope);
      if (!capture.ok) { throw new Error('snapshot_display 未成功：' + this.describe(capture)); }
      let encoded = await this.checked(shellCommand(['base64', imagePath]), scope);
      let clean = encoded.replace(/\s+/g, '');
      if (!clean) { throw new Error('snapshot_display 没有返回截图字节。'); }
      imageBytes = new util.Base64Helper().decodeSync(clean);
      if (imageBytes.length < 24 || imageBytes.length > 12 * 1024 * 1024) {
        throw new Error('截图文件为空或超过 12 MiB。');
      }
      let dimensions = readImageDimensions(imageBytes);
      this.width = dimensions.width;
      this.height = dimensions.height;
      // 布局数据用于实测按钮和文字；个别页面不暴露树时仍保留截图坐标决策。
      try {
        let dumped = await this.invoke(shellCommand(['uitest', 'dumpLayout', '-p', layoutPath]), scope);
        if (dumped.ok) {
          let layoutEncoded = await this.checked(shellCommand(['base64', layoutPath]), scope);
          layoutText = util.TextDecoder.create('utf-8').decodeToString(
            new util.Base64Helper().decodeSync(layoutEncoded.replace(/\s+/g, '')));
        }
      } catch (e) {
        scope.check();
        layoutText = '';
      }
      this.targets = [];
      let visibleText = '';
      if (layoutText) {
        try {
          let tree = JSON.parse(layoutText) as LayoutNode;
          this.targets = screenTargets(tree, this.width, this.height);
          visibleText = screenText(tree, this.width, this.height);
        } catch (e) {
          this.targets = [];
          visibleText = '';
        }
      }
      let preview = await this.previewJpeg(imageBytes);
      let base64 = new util.Base64Helper().encodeToStringSync(preview);
      return {
        base64: base64, mime: 'image/jpeg', width: this.width, height: this.height,
        targets: this.targets, text: visibleText
      };
    } finally {
      try { await this.invoke(shellCommand(['rm', '-f', imagePath, layoutPath]), new RunScope(4000)); } catch (e) { /* 临时文件清理失败不覆盖截图结果。 */ }
    }
  }

  async execute(action: Action, scope: RunScope): Promise<string> {
    scope.check();
    let kind = action.action;
    let receipt = '';
    if (kind === 'click' || kind === 'swipe') {
      if (this.width < 2 || this.height < 2) { throw new Error('请先获取真实截图，再执行坐标动作。'); }
      let normalizedX = action.x;
      let normalizedY = action.y;
      if (action.target !== undefined) {
        if (kind !== 'click') { throw new Error('target 只能用于点击。'); }
        let target = this.findTarget(action.target);
        normalizedX = target.x;
        normalizedY = target.y;
      }
      if (normalizedX === undefined || normalizedY === undefined) { throw new Error('点击或滑动缺少坐标。'); }
      let pixelX = normalizedToPixel(normalizedX, this.width);
      let pixelY = normalizedToPixel(normalizedY, this.height);
      let parts = ['uitest', 'uiInput', kind, pixelX.toString(), pixelY.toString()];
      if (kind === 'swipe') {
        if (action.x2 === undefined || action.y2 === undefined) { throw new Error('滑动缺少终点坐标。'); }
        parts.push(normalizedToPixel(action.x2, this.width).toString());
        parts.push(normalizedToPixel(action.y2, this.height).toString());
        parts.push('600');
      }
      await this.checked(shellCommand(parts), scope);
      receipt = kind + ' 已提交：像素 (' + pixelX + ',' + pixelY + ')，屏幕 ' + this.width + 'x' + this.height;
    } else if (kind === 'input') {
      let text = action.text;
      if (typeof text !== 'string' || text.length > 2000 || text.indexOf('\0') >= 0) { throw new Error('输入文本无效或超过 2000 字符。'); }
      if (action.replace) {
        await this.checked('uitest uiInput keyEvent 2072 2017', scope);
        await this.pause(160, scope);
        await this.checked('uitest uiInput keyEvent 2055', scope);
        await this.pause(180, scope);
      }
      if (text.length > 0) {
        // uitest 的 text 对中文会被输入法/键码层破坏；剪贴板粘贴经本机真机验证能保留 Unicode。
        let board = pasteboard.getSystemPasteboard();
        let data = pasteboard.createData(pasteboard.MIMETYPE_TEXT_PLAIN, text);
        await board.setData(data);
        await this.checked('uitest uiInput keyEvent 2072 2038', scope);
        // 粘贴键事件由系统/输入法异步处理；在确认文本已落入目标字段前不能清空剪贴板。
        await this.pause(600, scope);
      }
      if (action.submit) {
        await this.checked('uitest uiInput keyEvent 2054', scope);
      }
      receipt = 'input 已提交（' + text.length + ' 字符' + (action.replace ? '，替换' : '，追加') +
        (action.submit ? '，已按回车' : '') + '）';
    } else if (kind === 'back') {
      await this.checked('uitest uiInput keyEvent 2', scope);
      receipt = 'back 已提交';
    } else if (kind === 'home') {
      await this.checked('uitest uiInput keyEvent 1', scope);
      receipt = 'home 已提交';
    } else if (kind === 'wait') {
      await this.pause(650, scope);
      receipt = 'wait 已完成';
    } else {
      throw new Error('不自机执行的动作：' + kind);
    }
    await this.pause(kind === 'wait' ? 50 : 650, scope);
    this.width = 0;
    this.height = 0;
    this.targets = [];
    return receipt + '；等待下一张截图核对。';
  }

  async returnHost(): Promise<void> {
    // AgentRunner 已先取消原任务；返回聊天页使用独立短连接，原任务终态不被覆盖。
    let client = createHdcSelfHdcClient({
      host: this.endpoint.host, port: this.endpoint.port,
      connectTimeoutMs: 3000, handshakeTimeoutMs: 4000, commandTimeoutMs: 8000
    });
    try {
      let result = await client.shell(shellCommand(['aa', 'start', '-b', HOST_BUNDLE, '-a', HOST_ABILITY]));
      if (!result.ok || !/(?:start.*success|success.*start)/i.test(result.output)) {
        throw new Error('aa 未确认返回 ClawMate：' + this.describe(result));
      }
    } finally {
      try { await client.close(); } catch (e) { /* 清理错误不覆盖返回结果。 */ }
    }
  }

  async cancel(): Promise<void> {
    if (this.client !== null) { await this.client.cancel(); }
  }

  async close(): Promise<void> {
    let value = this.client;
    this.client = null;
    this.width = 0;
    this.height = 0;
    this.targets = [];
    if (value !== null) { await value.close(); }
  }

  private findApp(bundle: string): BridgeApp {
    for (let app of this.apps) { if (app.bundle === bundle) { return app; } }
    throw new Error('只能启动本机 Self-HDC 已核实安装的应用：' + bundle);
  }

  // 截图给模型前只在 App 内缩小预览；this.width/height 始终保留真实物理像素用于点击换算。
  private async previewJpeg(bytes: Uint8Array): Promise<Uint8Array> {
    try {
      let source = image.createImageSource(bytes.buffer as ArrayBuffer);
      try {
        let info = await source.getImageInfo();
        let longest = Math.max(info.size.width, info.size.height);
        if (longest <= 720) { return bytes; }
        let scale = 720 / longest;
        let pixels = await source.createPixelMap({ desiredSize: {
          width: Math.max(1, Math.round(info.size.width * scale)),
          height: Math.max(1, Math.round(info.size.height * scale))
        } });
        try {
          let packer = image.createImagePacker();
          try {
            let packed = await packer.packToData(pixels, { format: 'image/jpeg', quality: 55 });
            let result = new Uint8Array(packed);
            if (result.length > 0) { return result; }
          } finally { await packer.release(); }
        } finally { await pixels.release(); }
      } finally { await source.release(); }
    } catch (e) { /* 图像缩放失败时退回原始 JPEG，不阻断截图。 */ }
    return bytes;
  }

  private findTarget(id: string): ScreenTarget {
    for (let target of this.targets) { if (target.id === id) { return target; } }
    throw new Error('点击目标不在当前截图的实测按钮列表中，请重新观察。');
  }

  private describe(result: ShellResult): string {
    let code = result.exitCodeKnown ? result.exitCode.toString() : '未知';
    let text = result.output.replace(/\s+/g, ' ').trim();
    if (text.length > 300) { text = text.substring(0, 300) + '…'; }
    return '退出码 ' + code + (text ? '：' + text : '');
  }

  private async invoke(command: string, scope: RunScope): Promise<ShellResult> {
    scope.check();
    let client = this.client;
    if (client === null) { throw new Error('本机 Self-HDC 尚未打开。'); }
    let onStop = (): void => { this.cancelActive(); };
    scope.subscribe(onStop);
    try {
      let result = await client.shell(command);
      scope.check();
      return result;
    } catch (e) {
      scope.check();
      throw e as Error;
    } finally {
      scope.unsubscribe(onStop);
    }
  }

  private async checked(command: string, scope: RunScope): Promise<string> {
    let result = await this.invoke(command, scope);
    if (!result.ok) { throw new Error('设备命令失败：' + this.describe(result)); }
    return result.output;
  }

  private cancelActive(): void {
    if (this.client !== null) {
      this.client.cancel().catch((): void => { /* scope.check 将给出真实终态。 */ });
    }
  }

  private async pause(milliseconds: number, scope: RunScope): Promise<void> {
    scope.check();
    await new Promise<void>((resolve, reject): void => {
      let timer = setTimeout((): void => {
        scope.unsubscribe(onStop);
        try { scope.check(); resolve(); } catch (e) { reject(e as Error); }
      }, milliseconds);
      let onStop = (): void => {
        clearTimeout(timer);
        try { scope.check(); } catch (e) { reject(e as Error); }
      };
      scope.subscribe(onStop);
    });
  }
}
