import { Attachment, defaultSettings, Note, RunResult, Settings } from '../core/Types';
import { fileUri } from '@kit.CoreFileKit';
import { makeQuestion } from '../core/Domain';
import { RunScope, RunStopped } from '../core/RunScope';
import { complete } from '../core/ModelService';
import { AgentRunner } from '../core/AgentRunner';
import { Files } from '../platform/Files';
import { Repository } from '../platform/Repository';
import { Runtime } from '../platform/Runtime';
import { DeviceExecutor } from '../platform/DeviceExecutor';
import { OpenHarmonySelfHdcExecutor } from '../platform/OpenHarmonySelfHdcExecutor';
import { DshClient } from '../platform/DshClient';
import { completeLocal } from '../platform/LocalLlamaService';
import {
  LOCAL_CONTEXT_SIZE, LOCAL_MAX_INPUT_CHARS, LOCAL_MAX_TOKENS, LOCAL_MODEL_DIR, LOCAL_MODEL_FILE
} from '../core/LocalInference';

interface Message {
  id: number;
  role: string;
  text: string;
  status: string;
  attachments: Attachment[];
}

@Entry
@Component
struct Index {
  @State tab: number = 0;
  @State mode: number = 0;
  @State input: string = '';
  @State messages: Message[] = [];
  @State attachments: Attachment[] = [];
  @State notes: Note[] = [];
  @State notice: string = '';
  @State phase: string = '就绪';
  @State logs: string[] = [];
  @State showLogs: boolean = false;
  @State running: boolean = false;
  @State ioBusy: boolean = false;
  @State pendingUri: string = '';
  @State pendingKind: string = '';
  @State modelUrl: string = '';
  @State modelName: string = '';
  @State modelKey: string = '';
  @State vision: boolean = false;
  @State localModel: boolean = true;
  @State bridgeUrl: string = '';
  @State bridgeToken: string = '';
  @State targetBundle: string = '';
  @State targetAbility: string = '';
  @State dshUrl: string = '';
  @State dshToken: string = '';
  @State dshSessionId: string = '';
  @State dshCwd: string = '';

  private files: Files | null = null;
  private repo: Repository | null = null;
  private scope: RunScope | null = null;
  private executor: DeviceExecutor | null = null;
  private dshClient: DshClient | null = null;
  private alive: boolean = true;
  private counter: number = 1;
  private scroller: Scroller = new Scroller();

  aboutToAppear(): void {
    this.alive = true;
    this.files = new Files(Runtime.context);
    this.repo = new Repository(Runtime.context);
    this.initialize();
  }
  aboutToDisappear(): void { this.alive = false; this.stop(); }

  private async initialize(): Promise<void> {
    this.ioBusy = true;
    try {
      let settings = await this.repo!.loadSettings();
      let notes = await this.repo!.loadNotes();
      if (!this.alive) { return; }
      this.modelUrl = settings.modelUrl;
      this.modelName = settings.model;
      this.modelKey = settings.modelKey;
      this.vision = settings.vision;
      this.localModel = settings.localModel;
      this.bridgeUrl = settings.bridgeUrl;
      this.dshUrl = settings.dshUrl;
      this.dshToken = settings.dshToken;
      this.dshSessionId = settings.dshSessionId;
      this.dshCwd = settings.dshCwd;
      this.notes = notes;
      this.notice = settings.localModel ? '板载本地模型已就绪：直接输入问题即可，不经过网络。' : '远程模型模式：请确认已配置模型服务。';
    } catch (e) { this.notice = '初始化失败：' + (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private settings(): Settings {
    let value = defaultSettings();
    value.modelUrl = this.modelUrl.trim(); value.model = this.modelName.trim(); value.modelKey = this.modelKey;
    value.vision = this.vision; value.localModel = this.localModel;
    value.bridgeUrl = this.bridgeUrl.trim(); value.bridgeToken = this.bridgeToken;
    value.dshUrl = this.dshUrl.trim(); value.dshToken = this.dshToken;
    value.dshSessionId = this.dshSessionId.trim(); value.dshCwd = this.dshCwd.trim();
    return value;
  }

  private async saveSettings(): Promise<void> {
    let settings = this.settings();
    if (!settings.modelUrl || !settings.model) { this.notice = '服务地址和模型名称不能为空。'; return; }
    this.ioBusy = true;
    try {
      await this.repo!.saveSettings(settings);
      this.notice = settings.localModel ? '设置已保存。当前优先使用板载本地模型。' :
        '设置已保存。重启后使用教师预置密钥；手动密钥仅本次运行有效。';
    }
    catch (e) { this.notice = (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private async select(kind: string): Promise<void> {
    this.ioBusy = true;
    this.notice = '';
    try {
      let uri = kind === 'image' ? await this.files!.selectPhoto() : await this.files!.selectDocument();
      if (!this.alive) { return; }
      this.pendingUri = uri;
      this.pendingKind = uri ? kind : '';
      this.notice = uri ? '已选择，返回后点击“确认导入”。此时尚未读取或发送资料。' : '未选择资料。';
    } catch (e) { this.notice = '选择未完成：' + (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private async importPending(): Promise<void> {
    this.ioBusy = true;
    try {
      let item = await this.files!.importSelected(this.pendingUri, this.pendingKind);
      if (!this.alive) { await this.files!.remove(item); return; }
      let removed = this.attachments.filter((a: Attachment): boolean => a.kind === item.kind);
      this.attachments = this.attachments.filter((a: Attachment): boolean => a.kind !== item.kind).concat([item]);
      await this.repo!.removeUnused(removed, this.notes, this.allActive());
      this.pendingUri = ''; this.pendingKind = '';
      this.notice = '已导入 ' + item.name + (item.size === 0 ? '（空文件）' : '') + '，点击发送后才会提交给模型。';
    } catch (e) { this.notice = '导入失败：' + (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private allActive(): Attachment[] {
    let items = this.attachments.slice();
    for (let message of this.messages) { items = items.concat(message.attachments); }
    return items;
  }

  private async removeAttachment(item: Attachment): Promise<void> {
    this.ioBusy = true;
    try {
      this.attachments = this.attachments.filter((a: Attachment): boolean => a.id !== item.id);
      await this.repo!.removeUnused([item], this.notes, this.allActive());
    } catch (e) { this.notice = (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private log(line: string): void { if (this.alive) { this.logs = this.logs.concat([line]).slice(-100); } }

  private showLatest(): void {
    this.getUIContext().getFocusController().clearFocus();
    this.getUIContext().getPromptAction().showToast({ message: this.running ? '任务已开始' : '任务已结束，请查看回复' });
    setTimeout((): void => {
      if (this.alive && this.tab === 0) { this.scroller.scrollEdge(Edge.Bottom); }
    }, 100);
  }

  private async send(): Promise<void> {
    let question = this.input.trim();
    if (!question || this.running || this.ioBusy) { return; }
    if (this.pendingUri) { this.notice = '请先确认导入，或放弃待导入资料。'; return; }
    if (this.mode !== 0 && this.attachments.length > 0) { this.notice = '该模式不发送资料附件。请先移除附件或切换到资料问答。'; return; }
    if (this.mode === 1 && !this.vision) { this.notice = '设备任务需要视觉模型，请在设置中确认支持图片。'; return; }
    let settings = this.settings();
    if (this.mode === 2 && (!settings.dshUrl || !settings.dshToken)) {
      this.notice = '请先在设置中填写 DSH 地址和本次运行的 launch token。'; return;
    }
    let selected = this.attachments.slice();
    if (this.mode === 0 && settings.localModel &&
      selected.some((a: Attachment): boolean => a.kind === 'image')) {
      this.notice = '板载 Qwen3-0.6B 是纯文本模型，不能读取图片。请移除图片，或在设置中关闭「优先使用板载本地模型」。'; return;
    }
    let scope = new RunScope(this.mode === 1 ? 600000 : this.mode === 2 ? 300000 : settings.localModel ? 180000 : 90000);
    let id = this.counter++;
    this.scope = scope; this.running = true; this.input = ''; this.notice = ''; this.logs = [];
    this.messages = this.messages.concat([{ id: this.counter++, role: 'user', text: question, status: '', attachments: selected },
      { id: id, role: 'assistant', text: '', status: 'running', attachments: selected }]);
    this.showLatest();
    Runtime.begin(scope, (line: string): void => { this.log(line); });
    let result: RunResult = { status: 'failed', message: '尚未完成。' };
    try {
      if (this.mode === 0) {
        if (settings.localModel) {
          this.phase = '本地推理';
          let reply = await completeLocal(question, selected, settings, scope, (line: string): void => { this.log(line); });
          scope.check();
          result = { status: 'success', message: reply };
        } else {
          this.phase = '准备资料';
          let images: string[] = [];
          for (let item of selected) {
            scope.check();
            if (item.kind === 'image') { images.push(await this.files!.imageData(item)); }
          }
          scope.check();
          let body = makeQuestion(settings.model, question, selected, images, settings.vision);
          this.phase = '等待模型';
          let reply = await complete(settings, body, scope);
          scope.check();
          result = { status: 'success', message: reply };
        }
      } else if (this.mode === 1) {
        let executor = new OpenHarmonySelfHdcExecutor(settings);
        this.executor = executor;
        result = await new AgentRunner(settings, executor).run(question, scope, {
          log: (line: string): void => { this.log(line); },
          phase: (value: string): void => { if (this.alive) { this.phase = value; } }
        });
        scope.check();
      } else {
        let client = new DshClient(settings);
        this.dshClient = client;
        result = await client.runTask(question, scope, {
          log: (line: string): void => { this.log(line); },
          phase: (value: string): void => { if (this.alive) { this.phase = value; } }
        });
        this.dshSessionId = client.getSessionId();
        scope.check();
      }
    } catch (e) {
      let error = e as Error;
      result = { status: error instanceof RunStopped ? error.status : 'failed', message: error.message };
    } finally {
      Runtime.finish(scope);
      this.scope = null; this.executor = null; this.dshClient = null;
      if (this.alive) {
        this.messages = this.messages.map((m: Message): Message => m.id === id ?
          { id: m.id, role: m.role, text: result.message, status: result.status, attachments: m.attachments } : m);
        this.phase = '就绪'; this.running = false;
        this.tab = 0;
        this.showLatest();
      }
    }
  }

  private stop(): void {
    if (this.scope !== null) { this.scope.stop(); }
    if (this.executor !== null) {
      this.executor.cancel().catch((): void => { this.log('取消尚未得到桥接端确认。'); });
    }
    if (this.dshClient !== null) {
      this.dshClient.cancel().catch((): void => { this.log('DSH 远端取消失败；本地已停止等待。'); });
    }
  }

  private async saveNote(message: Message): Promise<void> {
    this.ioBusy = true;
    try {
      let note: Note = { id: Date.now().toString(), text: message.text, createdAt: Date.now(), attachments: message.attachments.slice() };
      let next = [note].concat(this.notes);
      await this.repo!.saveNotes(next); this.notes = next; this.notice = '笔记已保存，正常退出并重启后可查看。';
    } catch (e) { this.notice = '保存失败：' + (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private async deleteNote(note: Note): Promise<void> {
    this.ioBusy = true;
    try {
      let next = this.notes.filter((n: Note): boolean => n.id !== note.id);
      await this.repo!.saveNotes(next); this.notes = next;
      await this.repo!.removeUnused(note.attachments, next, this.allActive());
    } catch (e) { this.notice = (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private async restoreNote(note: Note): Promise<void> {
    this.ioBusy = true;
    try {
      let old = this.attachments.slice();
      this.attachments = note.attachments.slice(); this.mode = 0; this.tab = 0;
      await this.repo!.removeUnused(old, this.notes, this.allActive());
      this.notice = '笔记资料已附加，可以继续提问。';
    } catch (e) { this.notice = (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  private async launchApp(): Promise<void> {
    this.ioBusy = true;
    try {
      if (!this.targetBundle.trim() || !this.targetAbility.trim()) { throw new Error('请填写教师已验证的目标包名和 Ability 名称。'); }
      await Runtime.context.startAbility({ bundleName: this.targetBundle.trim(), abilityName: this.targetAbility.trim() });
      this.notice = '启动请求已被接受；请实际检查目标应用是否出现在前台。';
    } catch (e) { this.notice = '启动失败：' + (e as Error).message; }
    finally { this.ioBusy = false; }
  }

  @Builder
  private statusBadge(status: string) {
    Row({ space: 5 }) {
      Row()
        .width(6).height(6).borderRadius(3)
        .backgroundColor(status === 'success' ? '#1F9D63' : status === 'failed' ? '#D9533F' : status === 'running' ? '#0E8A7C' : status === 'suspended' ? '#D08A1F' : '#8192A0')
      Text(status === 'success' ? '已完成' : status === 'failed' ? '失败' : status === 'running' ? '运行中' : status === 'suspended' ? '已暂停' : status === 'cancelled' ? '已取消' : status)
        .fontSize(11).fontWeight(FontWeight.Medium)
        .fontColor(status === 'success' ? '#187247' : status === 'failed' ? '#AE3B25' : status === 'running' ? '#0C6C63' : status === 'suspended' ? '#8A5A0C' : '#5A6976')
    }
    .padding({ left: 8, right: 9, top: 4, bottom: 4 })
    .borderRadius(12)
    .backgroundColor(status === 'success' ? '#E4F4EA' : status === 'failed' ? '#FCE7E1' : status === 'running' ? '#E0F2EE' : status === 'suspended' ? '#FBF0D9' : '#EEF2F4')
  }

  @Builder
  private appHeader() {
    Row({ space: 10 }) {
      Image($r('app.media.startIcon'))
        .width(40).height(40).borderRadius(12)
        .shadow({ radius: 10, color: '#260E5F58', offsetX: 0, offsetY: 4 })
      Column({ space: 1 }) {
        Row({ space: 5 }) {
          Text('ClawMate').fontSize(21).fontWeight(FontWeight.Bold).fontColor('#13293D')
          Text('LAB').fontSize(10).fontWeight(FontWeight.Bold).fontColor('#0B6E66').letterSpacing(1.5)
            .padding({ left: 6, right: 6, top: 2, bottom: 2 }).backgroundColor('#DFF1EC').borderRadius(7).margin({ top: 5 })
        }.alignItems(VerticalAlign.Center)
        Text(this.mode === 0 && this.localModel ? '板载 Qwen3-0.6B' : '智能设备助手').fontSize(10.5).fontColor('#788693').letterSpacing(1.2)
      }.alignItems(HorizontalAlign.Start).layoutWeight(1)
      Row({ space: 5 }) {
        Row().width(6).height(6).borderRadius(3).backgroundColor(this.running ? '#E86347' : this.ioBusy ? '#D9911F' : '#19A38F')
        Text(this.ioBusy ? '处理中' : this.phase).fontSize(11).fontWeight(FontWeight.Medium)
          .fontColor(this.running ? '#A33D28' : '#3A5466').maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis }).constraintSize({ maxWidth: 108 })
      }
      .padding({ left: 9, right: 11, top: 7, bottom: 7 }).borderRadius(16)
      .backgroundColor(this.running ? '#FDEEE8' : '#FFFFFF')
      .border({ width: 1, color: this.running ? '#F5D1C5' : '#E9E0D2' })
    }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 10 })
  }

  @Builder
  private noticeBanner() {
    Row({ space: 8 }) {
      Row().width(3).height(16).borderRadius(2).backgroundColor('#D9911F')
      Text(this.notice).fontSize(11.5).lineHeight(17).fontColor('#6F4E0A').layoutWeight(1).maxLines(3)
        .textOverflow({ overflow: TextOverflow.Ellipsis })
    }.width('100%').padding({ left: 10, right: 12, top: 8, bottom: 8 })
      .backgroundColor('#FFF5E1').borderRadius(14).border({ width: 1, color: '#F1DDB7' }).margin({ bottom: 8 })
  }

  @Builder
  private modeChip(label: string, index: number) {
    Row() {
      Text(label).fontSize(13).fontWeight(this.mode === index ? FontWeight.Bold : FontWeight.Medium)
        .fontColor(this.mode === index ? '#FFFFFF' : '#526474')
    }
    .layoutWeight(1).height(44).justifyContent(FlexAlign.Center).borderRadius(14)
    .backgroundColor(this.mode === index ? '#0E8177' : '#00000000')
    .shadow({ radius: this.mode === index ? 8 : 0, color: '#330E8177', offsetX: 0, offsetY: 3 })
    .opacity(!this.running && !this.ioBusy ? 1 : 0.6)
    .onClick((): void => { this.mode = index; })
    .enabled(!this.running && !this.ioBusy)
  }

  @Builder
  private emptyState() {
    Column({ space: 10 }) {
      Image($r('app.media.startIcon')).width(72).height(72).borderRadius(22)
        .shadow({ radius: 18, color: '#260E5F58', offsetX: 0, offsetY: 8 })
      Text(this.mode === 0 ? (this.localModel ? '和板载 Qwen3-0.6B 对话' : '把资料交给 ClawMate') : this.mode === 1 ? '一句话，交给它操作设备' : '把任务交给电脑上的 DSH')
        .fontSize(19).fontWeight(FontWeight.Bold).fontColor('#13293D').textAlign(TextAlign.Center).width('100%')
      Text(this.mode === 0 ? (this.localModel ? '回答在本机由 llama.cpp 生成，不经过网络。\n支持文字提问和文本资料，图片请关闭本地模式。' : '上传图片或文档，像问助教一样提问。\n回答来自你配置的模型服务。') :
        this.mode === 1 ? '用一句话描述要完成的事，它会观察屏幕、执行操作并汇报结果。' :
          'App 直接连接电脑上的 DSH Web Host，与本机模型和设备操作相互独立。')
        .fontSize(12.5).lineHeight(20).fontColor('#5F7080').textAlign(TextAlign.Center).width('100%')
      Column({ space: 4 }) {
        Text('试试这样说').fontSize(10.5).fontWeight(FontWeight.Bold).fontColor('#0E8277').letterSpacing(1.5)
        Text(this.mode === 0 ? (this.localModel ? '“用三句话解释什么是 KV cache。”' : '“帮我总结这份资料的重点，并列出 3 个复习问题。”') :
          this.mode === 1 ? '“打开计算器，计算 12 × 34，然后告诉我结果。”' : '“把这份资料整理成提纲，保存到电脑的工作目录。”')
          .fontSize(12.5).lineHeight(20).fontColor('#294457').textAlign(TextAlign.Center).width('100%')
      }
      .width('100%').padding({ left: 12, right: 12, top: 10, bottom: 10 })
      .backgroundColor('#F7FBF9').borderRadius(14).border({ width: 1, color: '#D6EAE4' })
    }
    .width('100%').padding({ left: 16, right: 16, top: 22, bottom: 18 })
    .borderRadius(24).border({ width: 1, color: '#FFFFFF' })
    .linearGradient({ angle: 150, colors: [['#DEF1EB', 0], ['#FBF4E8', 1]] })
  }

  @Builder
  private chatPage() {
    Column() {
      Row() {
        this.modeChip(this.localModel ? '本地问答' : '资料问答', 0)
        this.modeChip('设备任务', 1)
        this.modeChip('DSH', 2)
      }.width('100%').padding(4).backgroundColor('#ECE5D8').borderRadius(18)

      Scroll(this.scroller) {
        Column({ space: 12 }) {
          if (this.messages.length === 0) {
            this.emptyState()
          }
          ForEach(this.messages, (m: Message) => {
            if (m.role === 'user') {
              Column({ space: 5 }) {
                Text('你').fontSize(10.5).fontColor('#7A8895').margin({ right: 6 })
                Column({ space: 8 }) {
                  Text(m.text).fontSize(15.5).fontColor('#F8FCFA').lineHeight(24).copyOption(CopyOptions.LocalDevice)
                  if (m.attachments.length > 0) {
                    Text('资料：' + m.attachments.map((a: Attachment): string => a.name).join('、'))
                      .fontSize(11.5).fontColor('#B9E0D9').maxLines(2)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                  }
                }
                .alignItems(HorizontalAlign.Start).padding({ left: 15, right: 15, top: 11, bottom: 11 })
                .constraintSize({ maxWidth: '86%' })
                .borderRadius({ topLeft: 20, topRight: 20, bottomLeft: 20, bottomRight: 6 })
                .linearGradient({ angle: 135, colors: [['#193C56', 0], ['#0E6F6C', 1]] })
                .shadow({ radius: 14, color: '#2613293D', offsetX: 0, offsetY: 5 })
              }.width('100%').alignItems(HorizontalAlign.End)
            } else {
              Column({ space: 8 }) {
                Row({ space: 7 }) {
                  Image($r('app.media.startIcon')).width(24).height(24).borderRadius(8)
                  Text('ClawMate').fontSize(12.5).fontWeight(FontWeight.Bold).fontColor('#173247')
                  Blank()
                  this.statusBadge(m.status)
                }.width('100%').alignItems(VerticalAlign.Center)
                Text(m.text || this.phase).fontSize(15.5).lineHeight(25)
                  .fontColor(m.status === 'failed' ? '#7A2A1C' : '#1C3144')
                  .width('100%').copyOption(CopyOptions.LocalDevice)
                if (m.status === 'running') {
                  Row({ space: 8 }) {
                    LoadingProgress().width(18).height(18).color('#0E8A7C')
                    Text('正在处理中，可展开日志查看实时进度').fontSize(11.5).fontColor('#0C6C63').layoutWeight(1)
                  }.width('100%').padding({ left: 10, right: 10, top: 9, bottom: 9 })
                    .backgroundColor('#E6F4F0').borderRadius(12)
                }
                if (m.attachments.length > 0) {
                  Text('资料：' + m.attachments.map((a: Attachment): string => a.name).join('、'))
                    .fontSize(11.5).fontColor('#748594').width('100%').maxLines(2)
                    .textOverflow({ overflow: TextOverflow.Ellipsis })
                }
                if (m.role === 'assistant' && m.status === 'success') {
                  Button('保存笔记').fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#0B6E66')
                    .backgroundColor('#E3F2EE').height(44).borderRadius(22).padding({ left: 18, right: 18 })
                    .onClick((): void => { this.saveNote(m); }).enabled(!this.running && !this.ioBusy)
                }
              }
              .alignItems(HorizontalAlign.Start).padding(14).width('100%')
              .backgroundColor(m.status === 'failed' ? '#FFF7F4' : m.status === 'suspended' ? '#FFFBF2' : m.status === 'cancelled' ? '#F8FAFA' : '#FFFFFF')
              .border({ width: 1, color: m.status === 'failed' ? '#F3C9BE' : m.status === 'suspended' ? '#EEDBB8' : m.status === 'cancelled' ? '#DFE7EA' : m.status === 'running' ? '#B5DCD4' : '#EBE2D2' })
              .borderRadius({ topLeft: 6, topRight: 20, bottomLeft: 20, bottomRight: 20 })
              .shadow({ radius: 16, color: '#120E2233', offsetX: 0, offsetY: 6 })
            }
          }, (m: Message): string => m.id.toString() + '-' + m.status)
        }.width('100%').padding({ top: 10, bottom: 8 })
      }.layoutWeight(1).width('100%').scrollBar(BarState.Off).edgeEffect(EdgeEffect.Spring)

      if (this.attachments.length > 0) {
        Scroll() {
          Column({ space: 6 }) {
            ForEach(this.attachments, (a: Attachment) => {
              Row({ space: 10 }) {
                if (a.kind === 'image') {
                  Image(fileUri.getUriFromPath(a.preview)).width(48).height(48).borderRadius(10).objectFit(ImageFit.Cover)
                } else {
                  Row() {
                    Text('文').fontSize(14).fontWeight(FontWeight.Bold).fontColor('#0B6E66')
                  }.width(48).height(48).justifyContent(FlexAlign.Center).backgroundColor('#E3F2EE').borderRadius(12)
                }
                Column({ space: 2 }) {
                  Text(a.name + ' · ' + a.size + ' B').fontSize(12).fontWeight(FontWeight.Medium).fontColor('#21384B')
                    .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%')
                  if (a.kind === 'text') {
                    Text(a.text.substring(0, 120) || '空文件').fontSize(11).fontColor('#788794')
                      .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%')
                  }
                }.layoutWeight(1).alignItems(HorizontalAlign.Start)
                Button('移除').fontSize(11.5).fontColor('#A24833').backgroundColor('#FFF3EF').height(44).borderRadius(14)
                  .padding({ left: 12, right: 12 })
                  .onClick((): void => { this.removeAttachment(a); }).enabled(!this.running && !this.ioBusy)
              }.width('100%').padding({ left: 10, right: 6, top: 6, bottom: 6 })
                .backgroundColor('#FFFFFF').borderRadius(16).border({ width: 1, color: '#EBE2D3' })
            }, (a: Attachment): string => a.id)
          }
        }.constraintSize({ maxHeight: 150 }).width('100%').scrollBar(BarState.Off).margin({ top: 8 })
      }

      if (this.pendingUri) {
        Row({ space: 8 }) {
          Row().width(7).height(7).borderRadius(4).backgroundColor('#D9911F')
          Text('资料待导入').fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#6F4E0A').layoutWeight(1)
          Button('确认导入').fontSize(12).fontColor('#FFFFFF').backgroundColor('#0E8A7C').height(44).borderRadius(14)
            .padding({ left: 12, right: 12 })
            .onClick((): void => { this.importPending(); }).enabled(!this.ioBusy && !this.running)
          Button('放弃').fontSize(12).fontColor('#5C6D7C').backgroundColor('#FFFFFF').height(44).borderRadius(14)
            .padding({ left: 12, right: 12 }).border({ width: 1, color: '#E3D9CA' })
            .onClick((): void => { this.pendingUri = ''; this.pendingKind = ''; }).enabled(!this.ioBusy && !this.running)
        }.width('100%').padding({ left: 12, right: 6, top: 4, bottom: 4 })
          .backgroundColor('#FFF5E0').borderRadius(16).margin({ top: 8 })
      }

      Row({ space: 8 }) {
        Row({ space: 5 }) {
          Image($r('app.media.ic_image')).width(18).height(18)
          Text('图片').fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#2D4A5E')
        }.height(44).padding({ left: 12, right: 12 }).backgroundColor('#FFFFFF').borderRadius(14)
          .border({ width: 1, color: '#E8DFD1' })
          .opacity(!this.running && !this.ioBusy && this.mode === 0 ? 1 : 0.4)
          .onClick((): void => { this.select('image'); }).enabled(!this.running && !this.ioBusy && this.mode === 0)
        Row({ space: 5 }) {
          Image($r('app.media.ic_file')).width(18).height(18)
          Text('文件').fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#2D4A5E')
        }.height(44).padding({ left: 12, right: 12 }).backgroundColor('#FFFFFF').borderRadius(14)
          .border({ width: 1, color: '#E8DFD1' })
          .opacity(!this.running && !this.ioBusy && this.mode === 0 ? 1 : 0.4)
          .onClick((): void => { this.select('text'); }).enabled(!this.running && !this.ioBusy && this.mode === 0)
        Blank()
        Row({ space: 5 }) {
          Image(this.showLogs ? $r('app.media.ic_log_white') : $r('app.media.ic_log')).width(18).height(18)
          Text(this.showLogs ? '收起日志' : '日志').fontSize(12.5).fontWeight(FontWeight.Medium)
            .fontColor(this.showLogs ? '#FFFFFF' : '#2D4A5E')
        }.height(44).padding({ left: 12, right: 12 }).borderRadius(14)
          .backgroundColor(this.showLogs ? '#14384B' : '#FFFFFF')
          .border({ width: 1, color: this.showLogs ? '#14384B' : '#E8DFD1' })
          .onClick((): void => { this.showLogs = !this.showLogs; })
      }.width('100%').margin({ top: 8 })

      if (this.showLogs) {
        Column({ space: 6 }) {
          Row({ space: 6 }) {
            Row().width(6).height(6).borderRadius(3).backgroundColor('#39C2A8')
            Text('运行日志').fontSize(10.5).fontWeight(FontWeight.Bold).fontColor('#9FD9CF').letterSpacing(1)
            Blank()
            Text(this.logs.length + ' 条').fontSize(10).fontColor('#6F97A0')
          }.width('100%').alignItems(VerticalAlign.Center)
          Scroll() {
            Text(this.logs.join('\n') || '尚无任务日志').fontSize(10.5).lineHeight(16).fontColor('#C7E6DF')
              .copyOption(CopyOptions.LocalDevice).width('100%')
          }.height(64).width('100%').scrollBar(BarState.Off)
        }
        .width('100%').padding({ left: 12, right: 12, top: 9, bottom: 8 })
          .backgroundColor('#0F2233').borderRadius(16).margin({ top: 8 })
      }

      Row({ space: 8 }) {
        TextInput({ text: this.input, placeholder: this.running ? '任务执行中，请稍候…' : this.mode === 0 ? (this.localModel ? '输入问题，板载 Qwen3-0.6B 回答' : '输入资料问题') : this.mode === 1 ? '例如：打开计算器，计算 12 × 34' : '输入要交给电脑 DSH 的任务' })
          .enterKeyType(EnterKeyType.Send).onSubmit((): void => { this.send(); })
          .onChange((value: string): void => { this.input = value; })
          .fontSize(14.5).fontColor('#162C3E').placeholderColor('#93A0AC').placeholderFont({ size: 13.5 })
          .caretColor('#0E8A7C').backgroundColor('#FFFFFF').borderRadius(16).height(50)
          .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E4DACC' })
          .layoutWeight(1).enabled(!this.running && !this.ioBusy)
        if (this.running) {
          Button('停止').fontSize(14.5).fontWeight(FontWeight.Bold).fontColor('#FFFFFF').backgroundColor('#D9533F')
            .height(50).borderRadius(16).padding({ left: 18, right: 18 })
            .shadow({ radius: 12, color: '#33D9533F', offsetX: 0, offsetY: 5 })
            .onClick((): void => { this.stop(); })
        } else {
          Button('发送').fontSize(14.5).fontWeight(FontWeight.Bold).fontColor('#FFFFFF')
            .backgroundColor(this.input.trim().length > 0 && !this.ioBusy ? '#0E8A7C' : '#A7C9C2')
            .height(50).borderRadius(16).padding({ left: 20, right: 20 })
            .shadow({ radius: this.input.trim().length > 0 && !this.ioBusy ? 12 : 0, color: '#330E8A7C', offsetX: 0, offsetY: 5 })
            .onClick((): void => { this.send(); }).enabled(!this.ioBusy && this.input.trim().length > 0)
        }
      }.width('100%').margin({ top: 8 })
    }.layoutWeight(1).width('100%')
  }

  @Builder
  private notesPage() {
    Scroll() {
      Column({ space: 10 }) {
        Row({ space: 10 }) {
          Column({ space: 3 }) {
            Text('本地笔记').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#13293D')
            Text('保存在本机 · 最多 50 条').fontSize(11.5).fontColor('#788693')
          }.alignItems(HorizontalAlign.Start).layoutWeight(1)
          Row() {
            Text(this.notes.length.toString()).fontSize(17).fontWeight(FontWeight.Bold).fontColor('#0B6E66')
            Text(' / 50').fontSize(11).fontColor('#75929A')
          }.padding({ left: 12, right: 12, top: 8, bottom: 8 }).backgroundColor('#E0F1EC').borderRadius(16)
        }.width('100%').alignItems(VerticalAlign.Center).margin({ bottom: 2 })
        if (this.notes.length === 0) {
          Column({ space: 8 }) {
            Row() {
              Image($r('app.media.ic_tab_note_on')).width(26).height(26)
            }.width(56).height(56).justifyContent(FlexAlign.Center).backgroundColor('#E0F1EC').borderRadius(18)
            Text('还没有笔记').fontSize(15).fontWeight(FontWeight.Bold).fontColor('#183348')
            Text('在回复下方点击“保存笔记”。\n笔记与资料副本保存在本机。')
              .fontSize(12.5).lineHeight(20).fontColor('#6C7C8A').textAlign(TextAlign.Center)
          }.width('100%').padding({ left: 16, right: 16, top: 28, bottom: 28 })
            .backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#ECE3D5' })
        }
        ForEach(this.notes, (note: Note) => {
          Column({ space: 10 }) {
            Row({ space: 6 }) {
              Row().width(6).height(6).borderRadius(3).backgroundColor('#19A38F')
              Text(new Date(note.createdAt).toLocaleString()).fontSize(11.5).fontColor('#788794').layoutWeight(1)
              Text('本地').fontSize(10).fontWeight(FontWeight.Medium).fontColor('#0B6E66')
                .padding({ left: 7, right: 7, top: 3, bottom: 3 }).backgroundColor('#E3F2EE').borderRadius(8)
            }.width('100%').alignItems(VerticalAlign.Center)
            Text(note.text).fontSize(15).lineHeight(24).fontColor('#1C3144').width('100%').copyOption(CopyOptions.LocalDevice)
            Row({ space: 6 }) {
              Text('关联资料').fontSize(10.5).fontWeight(FontWeight.Bold).fontColor('#7A8A97')
              Text(note.attachments.map((a: Attachment): string => a.name).join('、') || '无')
                .fontSize(11.5).fontColor('#42586A').layoutWeight(1).maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis })
            }.width('100%').padding({ left: 10, right: 10, top: 8, bottom: 8 }).backgroundColor('#F8F5EE').borderRadius(12)
            Row({ space: 8 }) {
              Button('继续问资料').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#0B6E66')
                .backgroundColor('#E3F2EE').height(44).borderRadius(14).layoutWeight(1)
                .onClick((): void => { this.restoreNote(note); }).enabled(!this.running && !this.ioBusy)
              Button('删除').fontSize(13).fontWeight(FontWeight.Medium).fontColor('#B04A33')
                .backgroundColor('#FFF7F4').height(44).borderRadius(14).border({ width: 1, color: '#F3D3C9' }).layoutWeight(1)
                .onClick((): void => { this.deleteNote(note); }).enabled(!this.running && !this.ioBusy)
            }.width('100%')
          }.alignItems(HorizontalAlign.Start).padding(14).width('100%')
            .backgroundColor('#FFFFFF').borderRadius(20).border({ width: 1, color: '#ECE3D5' })
        }, (note: Note): string => note.id)
      }.width('100%').padding({ top: 2, bottom: 22 })
    }.layoutWeight(1).width('100%').scrollBar(BarState.Off).edgeEffect(EdgeEffect.Spring)
  }

  @Builder
  private sectionHead(no: string, title: string, desc: string) {
    Row({ space: 8 }) {
      Row() {
        Text(no).fontSize(10.5).fontWeight(FontWeight.Bold).fontColor('#0B6E66')
      }.width(26).height(26).justifyContent(FlexAlign.Center).backgroundColor('#DFF1EC').borderRadius(9)
      Text(title).fontSize(16).fontWeight(FontWeight.Bold).fontColor('#13293D').layoutWeight(1)
    }.width('100%').alignItems(VerticalAlign.Center)
    Text(desc).fontSize(11.5).lineHeight(18).fontColor('#6A7B89').width('100%')
  }

  @Builder
  private field(label: string) {
    Text(label).fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#3E5669').width('100%').margin({ top: 2 })
  }

  @Builder
  private settingsPage() {
    Scroll() {
      Column({ space: 12 }) {
        Column({ space: 3 }) {
          Text('设置').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#13293D')
          Text('板载 Qwen3-0.6B、可选云端服务、本机设备与电脑端 DSH').fontSize(11.5).fontColor('#788693')
        }.alignItems(HorizontalAlign.Start).width('100%').margin({ bottom: 2 })

        Column({ space: 8 }) {
          this.sectionHead('01', '板载本地模型', '资料问答默认由 App 通过本机 Self-HDC 调用 llama-completion，在本机 CPU 上运行 Qwen3-0.6B，不经过网络。')
          Row({ space: 10 }) {
            Column({ space: 2 }) {
              Text('优先使用板载本地模型').fontSize(13.5).fontWeight(FontWeight.Medium).fontColor('#1B3346')
              Text('关闭后，“资料问答”改用下方远程 HTTP 模型服务。').fontSize(11).lineHeight(16).fontColor('#788794')
            }.layoutWeight(1).alignItems(HorizontalAlign.Start)
            Toggle({ type: ToggleType.Switch, isOn: this.localModel }).onChange((v: boolean): void => { this.localModel = v; })
              .enabled(!this.running && !this.ioBusy).selectedColor('#0E8A7C').width(56).height(44)
          }.width('100%').padding({ left: 12, right: 8, top: 4, bottom: 4 })
            .backgroundColor('#F8F5EE').borderRadius(14).margin({ top: 4 }).alignItems(VerticalAlign.Center)
          Text('模型目录：' + LOCAL_MODEL_DIR + ' / ' + LOCAL_MODEL_FILE).fontSize(11).lineHeight(16).fontColor('#5F7080').width('100%')
          Text('上下文 ' + LOCAL_CONTEXT_SIZE.toString() + '，每次最多 ' + LOCAL_MAX_TOKENS.toString() +
            ' token，双线程贪心解码；输入最多 ' + LOCAL_MAX_INPUT_CHARS.toString() + ' 字符。仅支持文字提问和文本资料，不支持图片。')
            .fontSize(11).lineHeight(16).fontColor('#788794').width('100%')
        }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#EDE4D6' })

        Column({ space: 8 }) {
          this.sectionHead('02', '远程模型服务（本地开关关闭时使用）', '用于资料问答与设备任务的远程视觉模型；也可以在关闭“优先使用本地模型”后使用。')
          this.field('服务地址')
          TextInput({ text: this.modelUrl, placeholder: '服务地址，如 https://服务地址/v1' })
            .onChange((v: string): void => { this.modelUrl = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('模型名称')
          TextInput({ text: this.modelName, placeholder: '模型名称' })
            .onChange((v: string): void => { this.modelName = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('API Key（预置课堂默认）')
          TextInput({ text: this.modelKey, placeholder: 'API Key（仅内存）' }).type(InputType.Password)
            .onChange((v: string): void => { this.modelKey = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          Row({ space: 10 }) {
            Column({ space: 2 }) {
              Text('此模型支持图片').fontSize(13.5).fontWeight(FontWeight.Medium).fontColor('#1B3346')
              Text('开启后可发送图片，设备任务需要视觉模型。').fontSize(11).lineHeight(16).fontColor('#788794')
            }.layoutWeight(1).alignItems(HorizontalAlign.Start)
            Toggle({ type: ToggleType.Switch, isOn: this.vision }).onChange((v: boolean): void => { this.vision = v; })
              .enabled(!this.running && !this.ioBusy).selectedColor('#0E8A7C').width(56).height(44)
          }.width('100%').padding({ left: 12, right: 8, top: 4, bottom: 4 })
            .backgroundColor('#F8F5EE').borderRadius(14).margin({ top: 4 }).alignItems(VerticalAlign.Center)
        }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#EDE4D6' })

        Column({ space: 8 }) {
          this.sectionHead('03', '本机 Self-HDC', '资料问答的本地推理与设备任务都由 App 直接连接板端 hdcd，无需电脑调试桥。默认 127.0.0.1:8710（表示开发板自身）。设备任务需要视觉模型；后台额度到期会暂停，不承诺持续保活。')
          this.field('Self-HDC 地址')
          TextInput({ text: this.bridgeUrl, placeholder: '127.0.0.1:8710' })
            .onChange((v: string): void => { this.bridgeUrl = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
        }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#EDE4D6' })

        Button('保存设置').fontSize(15).fontWeight(FontWeight.Bold).fontColor('#FFFFFF').backgroundColor('#0E8A7C')
          .height(50).borderRadius(16).width('100%')
          .shadow({ radius: 12, color: '#330E8A7C', offsetX: 0, offsetY: 5 })
          .onClick((): void => { this.saveSettings(); }).enabled(!this.running && !this.ioBusy)

        Column({ space: 8 }) {
          this.sectionHead('04', 'DSH 接入', '电脑端 DeepSeek Harness Web Host · App 直接连接，与板载本地模型和设备操作相互独立。launch token 仅保存在本次运行内存中，不写入偏好、日志或报告。')
          this.field('DSH 地址')
          TextInput({ text: this.dshUrl, placeholder: 'http://电脑局域网IP:3080' })
            .onChange((v: string): void => { this.dshUrl = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('DSH launch token（仅内存）')
          TextInput({ text: this.dshToken, placeholder: '本轮 DSH Host 启动 URL 中的 token' }).type(InputType.Password)
            .onChange((v: string): void => { this.dshToken = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('DSH 会话 ID（留空则新建）')
          TextInput({ text: this.dshSessionId, placeholder: '可留空，成功后自动回填' })
            .onChange((v: string): void => { this.dshSessionId = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('DSH 工作目录（可选，电脑绝对路径）')
          TextInput({ text: this.dshCwd, placeholder: '例如 F:\\work\\...\\dsh-workspace' })
            .onChange((v: string): void => { this.dshCwd = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
        }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#EDE4D6' })

        Column({ space: 8 }) {
          this.sectionHead('05', '公开接口启动检查', '填写已确认的目标入口。此检查只发起启动，不证明目标业务已完成。')
          this.field('目标 bundleName')
          TextInput({ text: this.targetBundle, placeholder: '目标 bundleName' })
            .onChange((v: string): void => { this.targetBundle = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          this.field('目标 abilityName')
          TextInput({ text: this.targetAbility, placeholder: '目标 abilityName' })
            .onChange((v: string): void => { this.targetAbility = v; }).enabled(!this.running && !this.ioBusy)
            .fontSize(15).fontColor('#162C3E').placeholderColor('#9AA6B1').placeholderFont({ size: 14 })
            .caretColor('#0E8A7C').backgroundColor('#FAF7F1').borderRadius(14).height(48)
            .padding({ left: 14, right: 14 }).border({ width: 1, color: '#E7DED0' }).width('100%')
          Button('发起启动').fontSize(14).fontWeight(FontWeight.Medium).fontColor('#0B6E66').backgroundColor('#E3F2EE')
            .height(46).borderRadius(15).width('100%').border({ width: 1, color: '#C4E1DA' })
            .onClick((): void => { this.launchApp(); }).enabled(!this.running && !this.ioBusy)
        }.width('100%').padding(14).backgroundColor('#FFFFFF').borderRadius(22).border({ width: 1, color: '#EDE4D6' })
      }.width('100%').padding({ top: 2, bottom: 22 })
    }.layoutWeight(1).width('100%').scrollBar(BarState.Off).edgeEffect(EdgeEffect.Spring)
  }

  @Builder
  private navItem(label: string, index: number, iconOn: Resource, iconOff: Resource) {
    Row({ space: 6 }) {
      Image(this.tab === index ? iconOn : iconOff).width(20).height(20).objectFit(ImageFit.Contain)
      Text(label).fontSize(13).fontWeight(this.tab === index ? FontWeight.Bold : FontWeight.Medium)
        .fontColor(this.tab === index ? '#0B6E66' : '#6C7B88')
    }
    .layoutWeight(1).height(48).justifyContent(FlexAlign.Center).borderRadius(18)
    .backgroundColor(this.tab === index ? '#E3F2EE' : '#00000000')
    .onClick((): void => { this.tab = index; })
  }

  @Builder
  private bottomNav() {
    Row() {
      this.navItem('对话', 0, $r('app.media.ic_tab_chat_on'), $r('app.media.ic_tab_chat_off'))
      this.navItem('笔记', 1, $r('app.media.ic_tab_note_on'), $r('app.media.ic_tab_note_off'))
      this.navItem('设置', 2, $r('app.media.ic_tab_set_on'), $r('app.media.ic_tab_set_off'))
    }
    .width('100%').height(56).padding(4).backgroundColor('#FFFFFF').borderRadius(22)
    .border({ width: 1, color: '#ECE4D7' })
    .shadow({ radius: 16, color: '#140E2233', offsetX: 0, offsetY: 6 })
    .margin({ top: 8 })
  }

  build() {
    Column() {
      this.appHeader()
      if (this.notice) { this.noticeBanner() }
      if (this.tab === 0) { this.chatPage() }
      else if (this.tab === 1) { this.notesPage() }
      else { this.settingsPage() }
      if (this.tab !== 0 && this.running) {
        Row({ space: 10 }) {
          Row().width(8).height(8).borderRadius(4).backgroundColor('#FFFFFF')
          Text('有任务正在后台运行').fontSize(12.5).fontWeight(FontWeight.Medium).fontColor('#FFFFFF').layoutWeight(1)
          Button('停止当前任务').fontSize(12.5).fontWeight(FontWeight.Bold).fontColor('#A93A25').backgroundColor('#FFFFFF')
            .height(44).borderRadius(22).padding({ left: 14, right: 14 })
            .onClick((): void => { this.stop(); })
        }.width('100%').padding({ left: 14, right: 6, top: 4, bottom: 4 }).backgroundColor('#D9533F').borderRadius(16).margin({ top: 8 })
      }
      this.bottomNav()
    }.padding({ left: 18, right: 18, top: 12, bottom: 8 }).width('100%').height('100%').backgroundColor('#F5F1E8')
  }
}
