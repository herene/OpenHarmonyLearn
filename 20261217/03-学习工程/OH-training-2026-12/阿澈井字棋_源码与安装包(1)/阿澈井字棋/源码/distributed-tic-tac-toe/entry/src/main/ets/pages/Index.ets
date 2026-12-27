import { abilityAccessCtrl, common, Permissions } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { NearbyDeviceManager } from '../model/NearbyDeviceManager';
import { GameBridge } from '../model/GameBridge';
import { GameState, PeerDevice, WireMessage } from '../common/GameTypes';
import {
  COLOR_BG,
  COLOR_CARD,
  COLOR_CELL,
  COLOR_CELL_BORDER,
  COLOR_DANGER,
  COLOR_INK,
  COLOR_MUTED,
  COLOR_O,
  COLOR_O_SOFT,
  COLOR_PINK,
  COLOR_PINK_SOFT,
  COLOR_SURFACE,
  COLOR_TEAL,
  COLOR_TEAL_DARK,
  COLOR_TEAL_LINE,
  COLOR_TEAL_SOFT,
  COLOR_WIN,
  COLOR_X,
  MSG_ACCEPT,
  MSG_DECLINE,
  MSG_INVITE,
  MSG_LEAVE,
  MSG_MOVE,
  MSG_REMATCH,
  MSG_SYNC,
  PHASE_INCOMING,
  PHASE_INVITING,
  PHASE_LOBBY,
  PHASE_PLAYING,
  PROTOCOL,
  STATUS_FINISHED,
  STATUS_PLAYING,
  SYMBOL_O,
  SYMBOL_X,
  WINNER_DRAW
} from '../common/Constants';
import {
  applyMove,
  cloneState,
  compareStates,
  createInitialState,
  createRematch,
  emptyGame,
  otherSymbol,
  validState
} from '../model/GameEngine';
import { chooseComputerMove } from '../model/SoloEngine';
import Logger from '../common/Logger';

const TAG: string = '[TicTacToe]';

@Entry
@Component
struct Index {
  @State phase: string = PHASE_LOBBY;
  @State localName: string = '';
  @State peerName: string = '';
  @State localRole: string = '';
  @State localNetworkId: string = '';
  @State peerNetworkId: string = '';
  @State game: GameState = emptyGame();
  @State soloMode: boolean = false;
  @State aiThinking: boolean = false;

  @State discovered: Array<PeerDevice> = [];
  @State bound: Array<PeerDevice> = [];
  @State deviceStatus: string = 'idle';
  @State deviceNotice: string = '';
  @State bindingDeviceId: string = '';
  @State lobbyNote: string = '';

  private deviceManager: NearbyDeviceManager = new NearbyDeviceManager();
  private requestingPermission: boolean = false;
  private actionBusy: boolean = false;
  private sendingMove: boolean = false;
  private pendingInviteGameId: string = '';
  private closedGameId: string = '';
  private aiTimer: number = -1;

  private deviceListListener: () => void = () => {
    this.syncDeviceLists();
  };

  private noticeListener: (message: string) => void = (message: string) => {
    this.onDeviceNotice(message);
  };

  aboutToAppear(): void {
    this.deviceManager.addDeviceListListener(this.deviceListListener);
    this.deviceManager.addDiscoveryNoticeListener(this.noticeListener);
    GameBridge.subscribe((raw: string) => {
      this.handleRawMessage(raw);
    });
    this.syncDeviceLists();
    Logger.info(TAG, '页面已就绪');
  }

  aboutToDisappear(): void {
    this.clearSoloTimer();
    this.deviceManager.removeDeviceListListener(this.deviceListListener);
    this.deviceManager.removeDiscoveryNoticeListener(this.noticeListener);
    GameBridge.unsubscribe();
  }

  private clearSoloTimer(): void {
    if (this.aiTimer >= 0) {
      clearTimeout(this.aiTimer);
      this.aiTimer = -1;
    }
  }

  private showToast(message: string): void {
    try {
      this.getUIContext().getPromptAction().showToast({ message: message, duration: 2200 });
    } catch (err) {
      Logger.warn(TAG, `Toast failed: ${err}`);
    }
  }

  private syncDeviceLists(): void {
    const nextDiscovered: Array<PeerDevice> = [];
    this.deviceManager.exportDeviceList().forEach((item) => {
      nextDiscovered.push({
        deviceId: item.deviceId,
        deviceName: item.deviceName.length > 0 ? item.deviceName : '附近设备',
        networkId: item.networkId !== undefined ? item.networkId : ''
      });
    });
    const nextBound: Array<PeerDevice> = [];
    this.deviceManager.exportBoundList().forEach((item) => {
      nextBound.push({
        deviceId: item.deviceId,
        deviceName: item.deviceName.length > 0 ? item.deviceName : '同伴设备',
        networkId: item.networkId !== undefined ? item.networkId : ''
      });
    });
    this.discovered = nextDiscovered;
    this.bound = nextBound;
  }

  private onDeviceNotice(message: string): void {
    Logger.info(TAG, `设备提示: ${message}`);
    this.deviceNotice = message;
    if (message.includes('失败') || message.includes('断开') || message.includes('问题')) {
      this.deviceStatus = 'error';
    } else if (message.includes('结束')) {
      this.deviceStatus = 'ready';
    }
  }

  private async requestPermissions(context: common.UIAbilityContext,
    permissions: Array<Permissions>): Promise<boolean> {
    const atManager = abilityAccessCtrl.createAtManager();
    const result = await atManager.requestPermissionsFromUser(context, permissions);
    return result.authResults.length === permissions.length &&
      result.authResults.every((status: number) => status === abilityAccessCtrl.GrantStatus.PERMISSION_GRANTED);
  }

  private async discoverDevices(showStatus: boolean = true): Promise<void> {
    if (this.requestingPermission) {
      return;
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showToast('应用还没准备好，请稍后再试。');
      return;
    }
    this.requestingPermission = true;
    try {
      if (!this.deviceManager.isReady()) {
        const granted: boolean = await this.requestPermissions(context, ['ohos.permission.DISTRIBUTED_DATASYNC']);
        if (!granted) {
          this.deviceStatus = 'error';
          this.deviceNotice = '需要允许“多设备协同”，才能搜索并连接附近的板子。';
          this.showToast('未获得多设备协同权限。');
          return;
        }
        this.deviceManager.initialize();
      }
      this.syncDeviceLists();
      this.localName = this.deviceManager.exportLocalName();
      this.localNetworkId = this.deviceManager.exportLocalNetworkId();
      this.deviceManager.restartDiscover();
      this.deviceStatus = 'searching';
      this.deviceNotice = '正在寻找附近的同伴，请确认两块板子连接同一 Wi-Fi 并开启蓝牙。';
      if (showStatus) {
        this.showToast('正在搜索附近设备…');
      }
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `搜索失败: ${JSON.stringify(error)}`);
      this.deviceStatus = 'error';
      this.deviceNotice = `搜索没能启动：${error.message}`;
      this.showToast('搜索没有启动成功，请再试一次。');
    } finally {
      this.requestingPermission = false;
    }
  }

  private refreshDevices(): void {
    if (!this.deviceManager.isReady()) {
      this.discoverDevices(false);
      return;
    }
    try {
      this.deviceManager.refreshBoundList();
      this.syncDeviceLists();
      this.localName = this.deviceManager.exportLocalName();
      this.localNetworkId = this.deviceManager.exportLocalNetworkId();
      this.showToast('设备列表已刷新。');
    } catch (err) {
      Logger.error(TAG, `刷新设备失败: ${err}`);
      this.showToast('刷新没有成功，请重新搜索。');
    }
  }

  private async bindPeer(device: PeerDevice): Promise<void> {
    if (this.bindingDeviceId.length > 0 || this.actionBusy) {
      return;
    }
    this.bindingDeviceId = device.deviceId;
    this.deviceNotice = `正在与 ${device.deviceName} 建立信任连接…`;
    try {
      await this.deviceManager.bindDevice(device.deviceId);
      this.syncDeviceLists();
      this.deviceNotice = `已连接 ${device.deviceName}，现在可以邀请对方了。`;
      this.showToast('设备已连接。');
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `绑定失败: ${JSON.stringify(error)}`);
      this.deviceNotice = `连接没有完成：${error.message}`;
      this.showToast('连接没有完成，请重试。');
    } finally {
      this.bindingDeviceId = '';
    }
  }

  private stopDiscoveryQuietly(): void {
    try {
      if (this.deviceManager.isReady()) {
        this.deviceManager.stopDiscover();
      }
    } catch (err) {
      Logger.warn(TAG, `停止搜索时忽略错误: ${err}`);
    }
  }

  private resetToLobby(note: string): void {
    this.clearSoloTimer();
    this.phase = PHASE_LOBBY;
    this.soloMode = false;
    this.aiThinking = false;
    this.localRole = '';
    this.game = emptyGame();
    this.pendingInviteGameId = '';
    this.lobbyNote = note;
    this.deviceNotice = '';
    this.deviceStatus = this.deviceManager.isReady() ? 'ready' : 'idle';
    this.syncDeviceLists();
  }

  private createGameId(): string {
    const randomPart: number = Math.floor(Math.random() * 100000);
    return `ttt-${Date.now().toString(36)}-${randomPart.toString(36)}`;
  }

  private makeMessage(kind: string, fromRole: string, gameId: string,
    state: GameState | null, note: string): WireMessage {
    return {
      protocol: PROTOCOL,
      kind: kind,
      fromName: this.localName,
      fromRole: fromRole,
      fromNetworkId: this.localNetworkId,
      toName: this.peerName,
      targetNetworkId: this.peerNetworkId,
      gameId: gameId,
      state: state,
      note: note
    };
  }

  private async sendWire(kind: string, gameId: string, state: GameState | null, note: string = ''): Promise<boolean> {
    const message: WireMessage = this.makeMessage(kind, this.localRole, gameId, state, note);
    try {
      await GameBridge.send(this.peerNetworkId, message);
      Logger.info(TAG, `已发送 ${kind}, gameId=${gameId}`);
      return true;
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `发送 ${kind} 失败: ${JSON.stringify(error)}`);
      this.showToast('消息没有送到同伴那里，请检查连接后再试。');
      return false;
    }
  }

  private async invitePeer(device: PeerDevice): Promise<void> {
    if (this.phase !== PHASE_LOBBY || this.actionBusy) {
      return;
    }
    if (device.networkId.length === 0) {
      this.showToast('这台设备还没准备好，请刷新后再邀请。');
      return;
    }
    const ownName: string = this.deviceManager.exportLocalName();
    const ownNetworkId: string = this.deviceManager.exportLocalNetworkId();
    if (ownName.length === 0 || ownNetworkId.length === 0) {
      this.showToast('设备服务还没就绪，请先点“搜索附近设备”。');
      return;
    }
    this.actionBusy = true;
    this.localName = ownName;
    this.localNetworkId = ownNetworkId;
    this.localRole = SYMBOL_X;
    this.peerName = device.deviceName;
    this.peerNetworkId = device.networkId;
    this.pendingInviteGameId = this.createGameId();
    try {
      const ok: boolean = await this.sendWire(MSG_INVITE, this.pendingInviteGameId, null);
      if (ok) {
        this.closedGameId = '';
        this.game = emptyGame();
        this.phase = PHASE_INVITING;
        this.lobbyNote = '';
        this.deviceNotice = '';
        this.deviceStatus = 'ready';
        this.stopDiscoveryQuietly();
        this.syncDeviceLists();
      }
    } finally {
      this.actionBusy = false;
    }
  }

  private async cancelInvite(): Promise<void> {
    if (this.phase !== PHASE_INVITING || this.actionBusy) {
      return;
    }
    this.actionBusy = true;
    const id: string = this.pendingInviteGameId;
    try {
      await this.sendWire(MSG_LEAVE, id, null, 'cancel');
    } finally {
      this.actionBusy = false;
      this.closedGameId = id;
      this.resetToLobby('邀请已取消，可以重新选择同伴。');
    }
  }

  private async acceptInvite(): Promise<void> {
    if (this.phase !== PHASE_INCOMING || this.actionBusy) {
      return;
    }
    this.actionBusy = true;
    const state: GameState = createInitialState(this.pendingInviteGameId, this.peerName,
      this.peerNetworkId, this.localName, this.localNetworkId);
    try {
      const ok: boolean = await this.sendWire(MSG_ACCEPT, this.pendingInviteGameId, state);
      if (ok) {
        this.closedGameId = '';
        this.game = state;
        this.localRole = SYMBOL_O;
        this.phase = PHASE_PLAYING;
        this.showToast('已接受邀请，等待对方先手落子。');
      }
    } finally {
      this.actionBusy = false;
    }
  }

  private async declineInvite(): Promise<void> {
    if (this.phase !== PHASE_INCOMING || this.actionBusy) {
      return;
    }
    this.actionBusy = true;
    const id: string = this.pendingInviteGameId;
    try {
      await this.sendWire(MSG_DECLINE, id, null, 'declined');
    } finally {
      this.actionBusy = false;
      this.closedGameId = id;
      this.resetToLobby('已婉拒这次邀请，可以等待同伴再次邀请。');
    }
  }

  private startSoloGame(): void {
    if (this.phase !== PHASE_LOBBY || this.actionBusy) {
      return;
    }
    this.stopDiscoveryQuietly();
    this.clearSoloTimer();
    this.soloMode = true;
    this.aiThinking = false;
    this.localRole = SYMBOL_X;
    this.localName = '你';
    this.peerName = '电脑';
    this.localNetworkId = '';
    this.peerNetworkId = '';
    this.pendingInviteGameId = '';
    this.closedGameId = '';
    this.lobbyNote = '';
    this.deviceNotice = '';
    this.game = createInitialState('solo-local', '你', '', '电脑', '');
    this.phase = PHASE_PLAYING;
    Logger.info(TAG, '开始单机对练，玩家执 X 先手');
  }

  private scheduleComputerMove(): void {
    this.clearSoloTimer();
    this.aiThinking = true;
    this.aiTimer = setTimeout(() => {
      this.runComputerMove();
    }, 680);
  }

  private runComputerMove(): void {
    this.aiTimer = -1;
    if (!this.soloMode || this.phase !== PHASE_PLAYING || this.game.status !== STATUS_PLAYING ||
      this.game.turn !== SYMBOL_O) {
      this.aiThinking = false;
      return;
    }
    const choice: number = chooseComputerMove(this.game.board, SYMBOL_O, SYMBOL_X);
    if (choice >= 0) {
      const next: GameState | null = applyMove(this.game, choice, SYMBOL_O);
      if (next !== null) {
        this.game = next;
      }
    }
    this.aiThinking = false;
  }

  private async onCellTap(index: number): Promise<void> {
    if (this.phase !== PHASE_PLAYING || this.sendingMove || this.actionBusy) {
      return;
    }
    if (this.game.status !== STATUS_PLAYING || this.game.turn !== this.localRole) {
      return;
    }
    if (this.soloMode) {
      if (this.aiThinking || this.localRole !== SYMBOL_X) {
        return;
      }
      const nextLocal: GameState | null = applyMove(this.game, index, SYMBOL_X);
      if (nextLocal === null) {
        return;
      }
      this.game = nextLocal;
      if (nextLocal.status === STATUS_PLAYING) {
        this.scheduleComputerMove();
      }
      return;
    }
    const next: GameState | null = applyMove(this.game, index, this.localRole);
    if (next === null) {
      return;
    }
    this.sendingMove = true;
    try {
      const ok: boolean = await this.sendWire(MSG_MOVE, this.game.gameId, next);
      if (ok) {
        this.game = next;
      }
    } finally {
      this.sendingMove = false;
    }
  }

  private async syncGame(): Promise<void> {
    if (this.phase !== PHASE_PLAYING || this.actionBusy || this.sendingMove || this.soloMode) {
      return;
    }
    this.actionBusy = true;
    try {
      const ok: boolean = await this.sendWire(MSG_SYNC, this.game.gameId, cloneState(this.game));
      if (ok) {
        this.showToast('已发送当前棋局，正在与同伴对齐。');
      }
    } finally {
      this.actionBusy = false;
    }
  }

  private async requestRematch(): Promise<void> {
    if (this.phase !== PHASE_PLAYING || this.actionBusy || this.localRole !== SYMBOL_X) {
      return;
    }
    const next: GameState | null = createRematch(this.game, SYMBOL_X);
    if (next === null) {
      return;
    }
    if (this.soloMode) {
      this.clearSoloTimer();
      this.aiThinking = false;
      this.game = next;
      this.showToast(`第 ${next.round} 局开始了，你先手。`);
      return;
    }
    this.actionBusy = true;
    try {
      const ok: boolean = await this.sendWire(MSG_REMATCH, this.game.gameId, next);
      if (ok) {
        this.game = next;
        this.showToast(`第 ${next.round} 局开始了，请你先手。`);
      }
    } finally {
      this.actionBusy = false;
    }
  }

  private async leaveGame(): Promise<void> {
    if (this.phase !== PHASE_PLAYING || this.actionBusy) {
      return;
    }
    if (this.soloMode) {
      this.resetToLobby('人机对练已结束，想下的时候随时再来一局。');
      this.showToast('已结束人机对练。');
      return;
    }
    this.actionBusy = true;
    const id: string = this.game.gameId;
    try {
      await this.sendWire(MSG_LEAVE, id, null, 'leave');
    } finally {
      this.actionBusy = false;
      this.closedGameId = id;
      this.resetToLobby('你已离开对局，可以重新邀请同伴。');
      this.showToast('已离开对局。');
    }
  }

  private handleRawMessage(raw: string): void {
    let message: WireMessage;
    try {
      message = JSON.parse(raw) as WireMessage;
    } catch (err) {
      Logger.error(TAG, `消息不是合法 JSON: ${err}`);
      return;
    }
    if (message === null || message === undefined || message.protocol !== PROTOCOL) {
      Logger.warn(TAG, '忽略未知协议的消息');
      return;
    }
    if (this.soloMode) {
      Logger.info(TAG, '人机对练中，忽略远端棋局消息');
      return;
    }
    if (message.state !== null) {
      if (message.state === undefined || !validState(message.state)) {
        Logger.warn(TAG, '忽略棋局内容无效的消息');
        return;
      }
    }
    this.handleMessage(message);
  }

  private adoptState(state: GameState): void {
    this.game = cloneState(state);
    this.phase = PHASE_PLAYING;
  }

  private adoptColdState(message: WireMessage, state: GameState): void {
    this.localName = message.toName.length > 0 ? message.toName : this.localName;
    this.localNetworkId = message.targetNetworkId.length > 0 ? message.targetNetworkId : this.localNetworkId;
    this.peerName = message.fromName;
    this.peerNetworkId = message.fromNetworkId;
    this.localRole = otherSymbol(message.fromRole);
    this.closedGameId = '';
    this.adoptState(state);
    this.syncGameToLobbyIfNeeded();
  }

  private syncGameToLobbyIfNeeded(): void {
    this.lobbyNote = '';
    this.deviceNotice = '';
    this.deviceStatus = this.deviceManager.isReady() ? 'ready' : 'idle';
  }

  private handleStateMessage(message: WireMessage): void {
    const state: GameState = message.state as GameState;
    if (message.fromRole === this.localRole) {
      return;
    }
    if (this.game.gameId.length === 0) {
      if (message.gameId === this.closedGameId) {
        return;
      }
      this.adoptColdState(message, state);
      return;
    }
    if (message.gameId !== this.game.gameId) {
      return;
    }
    const cmp: number = compareStates(state, this.game);
    if (cmp > 0) {
      this.localRole = otherSymbol(message.fromRole);
      this.peerName = message.fromName;
      this.peerNetworkId = message.fromNetworkId;
      this.adoptState(state);
      this.phase = PHASE_PLAYING;
    }
  }

  private replyWithLocalState(): void {
    const message: WireMessage = this.makeMessage(MSG_SYNC, this.localRole, this.game.gameId,
      cloneState(this.game), 'reply');
    GameBridge.send(this.peerNetworkId, message).catch((err: BusinessError) => {
      Logger.warn(TAG, `同步回执未发出: ${JSON.stringify(err)}`);
    });
  }

  private handleMessage(message: WireMessage): void {
    Logger.info(TAG, `收到 ${message.kind} from ${message.fromName}, gameId=${message.gameId}`);
    if (message.kind === MSG_INVITE) {
      if (this.phase !== PHASE_LOBBY || message.gameId === this.closedGameId) {
        return;
      }
      this.stopDiscoveryQuietly();
      this.localName = message.toName.length > 0 ? message.toName : '本机';
      this.localNetworkId = message.targetNetworkId;
      this.localRole = SYMBOL_O;
      this.peerName = message.fromName;
      this.peerNetworkId = message.fromNetworkId;
      this.pendingInviteGameId = message.gameId;
      this.game = emptyGame();
      this.lobbyNote = '';
      this.phase = PHASE_INCOMING;
      return;
    }

    if (message.kind === MSG_ACCEPT) {
      if (this.phase === PHASE_INVITING && message.gameId === this.pendingInviteGameId &&
        message.fromRole === SYMBOL_O && message.state !== null) {
        const accepted: GameState = cloneState(message.state);
        if (accepted.accepterNetworkId.length === 0) {
          accepted.accepterNetworkId = message.fromNetworkId;
        }
        this.localRole = SYMBOL_X;
        this.adoptState(accepted);
        this.showToast(`同伴接受了邀请，第 1 局你执 X 先手。`);
      }
      return;
    }

    if (message.kind === MSG_DECLINE) {
      if (this.phase === PHASE_INVITING && message.gameId === this.pendingInviteGameId) {
        this.closedGameId = message.gameId;
        this.resetToLobby(`${message.fromName} 暂不加入，可以稍后再邀请。`);
        this.showToast('同伴暂时没有接受邀请。');
      }
      return;
    }

    if (message.kind === MSG_LEAVE) {
      if (this.phase === PHASE_INCOMING && message.gameId === this.pendingInviteGameId) {
        this.closedGameId = message.gameId;
        this.resetToLobby(`${message.fromName} 收回了这次邀请。`);
        this.showToast('同伴收回了邀请。');
        return;
      }
      if (message.gameId === this.game.gameId && (this.phase === PHASE_PLAYING || this.phase === PHASE_INVITING)) {
        this.closedGameId = message.gameId;
        this.resetToLobby(`${message.fromName} 已离开对局，可以重新邀请。`);
        this.showToast('同伴已离开对局。');
      }
      return;
    }

    if (message.state === null) {
      return;
    }

    if (message.kind === MSG_SYNC) {
      const incoming: GameState = message.state;
      if (message.fromRole === this.localRole) {
        return;
      }
      if (this.game.gameId.length === 0) {
        if (message.gameId === this.closedGameId) {
          return;
        }
        this.adoptColdState(message, incoming);
        return;
      }
      if (message.gameId !== this.game.gameId) {
        return;
      }
      const cmp: number = compareStates(incoming, this.game);
      if (cmp > 0) {
        this.localRole = otherSymbol(message.fromRole);
        this.peerName = message.fromName;
        this.peerNetworkId = message.fromNetworkId;
        this.adoptState(incoming);
      } else if (cmp < 0) {
        this.replyWithLocalState();
      }
      return;
    }

    if (message.kind === MSG_MOVE || message.kind === MSG_REMATCH) {
      this.handleStateMessage(message);
    }
  }

  private currentStatusTitle(): string {
    if (this.game.status === STATUS_FINISHED) {
      if (this.game.winner === WINNER_DRAW) {
        return '这一局，平局';
      }
      if (this.game.winner === this.localRole) {
        return '这一局，你赢了！';
      }
      return this.soloMode ? '电脑赢下这一局' : '同伴赢下这一局';
    }
    if (this.game.turn === this.localRole) {
      return '轮到你了';
    }
    return this.soloMode ? '电脑正在思考…' : '同伴正在思考';
  }

  private currentStatusSubtitle(): string {
    if (this.game.status === STATUS_FINISHED) {
      if (this.game.winner === WINNER_DRAW) {
        return this.soloMode ? '势均力敌，再来一局分高下。' : '棋逢对手，本局握手言和。';
      }
      if (this.game.winner === this.localRole) {
        return this.soloMode ? '三子连成一线，赢得漂亮。' : '三子连成一线，你拿下了这一局。';
      }
      return this.soloMode ? '电脑连成了三子，再来一局赢回来。' : '同伴先连成三子，再来一局赢回来。';
    }
    if (this.game.turn === this.localRole) {
      return '选一个空格落子，想清楚再点。';
    }
    return this.soloMode ? '稍等片刻，它正在挑选落点。' : '等待同伴落子。';
  }

  private currentTitleColor(): string {
    if (this.game.status === STATUS_FINISHED) {
      if (this.game.winner === this.localRole) {
        return COLOR_TEAL_DARK;
      }
      if (this.game.winner !== WINNER_DRAW) {
        return COLOR_PINK;
      }
    }
    return COLOR_INK;
  }

  private cellSymbol(index: number): string {
    if (this.game.board.length !== 9) {
      return '';
    }
    const ch: string = this.game.board.charAt(index);
    return ch === '-' ? '' : ch;
  }

  private cellSymbolColor(symbol: string): string {
    return symbol === SYMBOL_X ? COLOR_X : COLOR_O;
  }

  private isWinningCell(index: number): boolean {
    if (this.game.winningLine.length === 0) {
      return false;
    }
    return this.game.winningLine.split(',').indexOf(index.toString()) >= 0;
  }

  private cellBackgroundColor(index: number): string {
    if (this.isWinningCell(index)) {
      return COLOR_WIN;
    }
    const symbol: string = this.cellSymbol(index);
    if (symbol === SYMBOL_X) {
      return '#B8D9EAFF';
    }
    if (symbol === SYMBOL_O) {
      return '#B8DFF2FF';
    }
    return COLOR_CELL;
  }

  private cellBorderColor(index: number): string {
    if (this.isWinningCell(index)) {
      return COLOR_TEAL;
    }
    const symbol: string = this.cellSymbol(index);
    if (symbol === SYMBOL_X) {
      return '#802B6FE0';
    }
    if (symbol === SYMBOL_O) {
      return '#803D95D8';
    }
    return COLOR_CELL_BORDER;
  }

  private cellBorderWidth(index: number): number {
    return this.isWinningCell(index) ? 2.5 : 1;
  }

  @Builder
  playerCard(symbol: string, name: string, subtitle: string, local: boolean, active: boolean) {
    Row({ space: 10 }) {
      Row() {
        Text(symbol)
          .fontSize(24)
          .fontWeight(FontWeight.Bold)
          .fontColor(this.cellSymbolColor(symbol))
      }
      .width(46)
      .height(46)
      .justifyContent(FlexAlign.Center)
      .alignItems(VerticalAlign.Center)
      .backgroundColor(symbol === SYMBOL_X ? COLOR_TEAL_SOFT : COLOR_O_SOFT)
      .borderRadius(23)

      Column({ space: 3 }) {
        Text(name)
          .fontSize(20)
          .fontWeight(FontWeight.Bold)
          .fontColor(COLOR_INK)
          .maxLines(1)
        Text(subtitle)
          .fontSize(12)
          .fontColor(active ? (local ? COLOR_TEAL_DARK : COLOR_PINK) : COLOR_MUTED)
          .maxLines(1)
      }
      .layoutWeight(1)
      .alignItems(HorizontalAlign.Start)
    }
    .width('48%')
    .height(80)
    .padding({ left: 12, right: 10 })
    .backgroundColor(local ? '#C7FFFFFF' : '#BFF4F9FF')
    .borderRadius(22)
    .border({
      width: active ? 2 : 1,
      color: local ? (active ? COLOR_TEAL : '#8099BCEB') : (active ? COLOR_PINK : '#8090B8E0')
    })
    .shadow({ radius: active ? 18 : 10, color: '#1A1E4491', offsetX: 0, offsetY: 6 })
  }

  @Builder
  playersRow() {
    Row() {
      if (this.soloMode) {
        this.playerCard(this.localRole, '你', '玩家 · 先手', true,
          this.game.status === STATUS_PLAYING && this.game.turn === this.localRole)
        Blank()
        this.playerCard(otherSymbol(this.localRole), '电脑', '电脑对手', false,
          this.game.status === STATUS_PLAYING && this.game.turn !== this.localRole)
      } else {
        this.playerCard(this.localRole, this.localName, '你', true,
          this.game.status === STATUS_PLAYING && this.game.turn === this.localRole)
        Blank()
        this.playerCard(otherSymbol(this.localRole), this.peerName, '另一块开发板', false,
          this.game.status === STATUS_PLAYING && this.game.turn !== this.localRole)
      }
    }
    .width('100%')
    .alignItems(VerticalAlign.Center)
  }

  @Builder
  boardCell(index: number) {
    Row() {
      Text(this.cellSymbol(index))
        .fontSize(50)
        .fontWeight(FontWeight.Bold)
        .fontColor(this.cellSymbolColor(this.cellSymbol(index)))
    }
    .width('31.5%')
    .aspectRatio(1)
    .justifyContent(FlexAlign.Center)
    .alignItems(VerticalAlign.Center)
    .backgroundColor(this.cellBackgroundColor(index))
    .borderRadius(17)
    .border({
      width: this.cellBorderWidth(index),
      color: this.cellBorderColor(index)
    })
    .onClick(() => {
      this.onCellTap(index);
    })
  }

  @Builder
  boardRow(start: number) {
    Row() {
      this.boardCell(start)
      this.boardCell(start + 1)
      this.boardCell(start + 2)
    }
    .width('100%')
    .justifyContent(FlexAlign.SpaceBetween)
  }

  @Builder
  boardView() {
    Column({ space: 10 }) {
      this.boardRow(0)
      this.boardRow(3)
      this.boardRow(6)
    }
    .width('72%')
    .padding(13)
    .backgroundColor('#59FFFFFF')
    .borderRadius(30)
    .border({ width: 1.2, color: '#BFFFFFFF' })
    .shadow({ radius: 30, color: '#1F1E4491', offsetX: 0, offsetY: 15 })
  }

  @Builder
  rulesFooter() {
    Text(this.soloMode ? '你执 X 先手，电脑执 O。横、竖或斜线先连三子者胜。' :
      '邀请方执 X 先手。横、竖或斜线连成三子即获胜。')
      .width('100%')
      .fontSize(13)
      .fontColor(COLOR_MUTED)
      .textAlign(TextAlign.Center)
      .margin({ top: 10 })
  }

  @Builder
  lobbyView() {
    Scroll() {
      Column() {
        Row() {
          Column({ space: 6 }) {
            Text('阿澈井字棋')
              .fontSize(38)
              .fontWeight(FontWeight.Bold)
              .fontColor(COLOR_INK)
            Text('一人与电脑过招，两人隔空对弈。')
              .fontSize(15)
              .fontColor(COLOR_MUTED)
          }
          .alignItems(HorizontalAlign.Start)

          Blank()

          Column({ space: 7 }) {
            Row() {
              Image($r('app.media.logo_hjy_glass_dark'))
                .width(56)
                .height(41)
                .objectFit(ImageFit.Contain)
            }
            .width(72)
            .height(50)
            .justifyContent(FlexAlign.Center)
            .alignItems(VerticalAlign.Center)
            .backgroundColor('#E6FFFFFF')
            .borderRadius(18)
            .border({ width: 1, color: '#F2FFFFFF' })
            .shadow({ radius: 16, color: '#242563EB', offsetX: 0, offsetY: 6 })

            Row({ space: 5 }) {
              Row()
                .width(7)
                .height(7)
                .borderRadius(4)
                .backgroundColor(COLOR_TEAL)
              Text('人机 · 附近')
                .fontSize(12)
                .fontWeight(FontWeight.Medium)
                .fontColor(COLOR_TEAL_DARK)
            }
            .padding({ left: 10, right: 10, top: 5, bottom: 5 })
            .backgroundColor('#CCFFFFFF')
            .borderRadius(15)
            .border({ width: 1, color: '#CCFFFFFF' })
          }
          .alignItems(HorizontalAlign.End)
        }
        .width('100%')
        .alignItems(VerticalAlign.Center)

        Text('想怎么下？')
          .width('100%')
          .fontSize(27)
          .fontWeight(FontWeight.Bold)
          .fontColor(COLOR_INK)
          .margin({ top: 26 })

        Text(this.lobbyNote.length > 0 ? this.lobbyNote :
          '先和电脑过过招，或者找身边的同伴来一场双人对弈。')
          .width('100%')
          .fontSize(15)
          .lineHeight(22)
          .fontColor(this.lobbyNote.length > 0 ? COLOR_PINK : COLOR_MUTED)
          .margin({ top: 6 })

        Column({ space: 14 }) {
          Row({ space: 14 }) {
            Row() {
              Text('AI')
                .fontSize(19)
                .fontWeight(FontWeight.Bold)
                .fontColor('#FFFFFF')
            }
            .width(52)
            .height(52)
            .justifyContent(FlexAlign.Center)
            .alignItems(VerticalAlign.Center)
            .backgroundColor(COLOR_TEAL)
            .borderRadius(18)
            .shadow({ radius: 16, color: '#332563EB', offsetX: 0, offsetY: 7 })

            Column({ space: 4 }) {
              Text('和电脑对一局')
                .fontSize(21)
                .fontWeight(FontWeight.Bold)
                .fontColor(COLOR_INK)
              Text('你执 X 先手，电脑执 O 应战。不用等同伴，随时开局。')
                .fontSize(13)
                .lineHeight(19)
                .fontColor(COLOR_MUTED)
                .width('100%')
            }
            .layoutWeight(1)
            .alignItems(HorizontalAlign.Start)
          }
          .width('100%')
          .alignItems(VerticalAlign.Center)

          Button('开始单机对练')
            .width('100%')
            .height(52)
            .fontSize(18)
            .fontWeight(FontWeight.Bold)
            .fontColor('#FFFFFF')
            .backgroundColor(COLOR_TEAL)
            .borderRadius(26)
            .shadow({ radius: 18, color: '#332563EB', offsetX: 0, offsetY: 8 })
            .enabled(!this.actionBusy)
            .onClick(() => {
              this.startSoloGame();
            })
        }
        .width('100%')
        .padding(20)
        .backgroundColor('#B8E3F1FF')
        .borderRadius(28)
        .border({ width: 1.2, color: '#D9FFFFFF' })
        .shadow({ radius: 26, color: '#1A1E4491', offsetX: 0, offsetY: 12 })
        .margin({ top: 18 })

        Column({ space: 14 }) {
          Row() {
            Column({ space: 5 }) {
              Text('连接附近的同伴')
                .fontSize(20)
                .fontWeight(FontWeight.Bold)
                .fontColor(COLOR_INK)
              Text('两块板子连接同一 Wi-Fi，开启蓝牙。两人各自打开本应用，再搜索、绑定和邀请。')
                .fontSize(13)
                .fontColor(COLOR_MUTED)
                .lineHeight(20)
                .width('100%')
            }
            .layoutWeight(1)
            .alignItems(HorizontalAlign.Start)

            Text(this.deviceStatus === 'searching' ? '搜索中' : (this.deviceManager.isReady() ? '已就绪' : '未连接'))
              .fontSize(12)
              .fontWeight(FontWeight.Medium)
              .fontColor(this.deviceManager.isReady() ? COLOR_TEAL_DARK : COLOR_MUTED)
              .padding({ left: 10, right: 10, top: 5, bottom: 5 })
              .backgroundColor(this.deviceManager.isReady() ? COLOR_TEAL_SOFT : COLOR_SURFACE)
              .borderRadius(12)
              .margin({ left: 10 })
          }
          .width('100%')
          .alignItems(VerticalAlign.Top)

          Row({ space: 12 }) {
            Button(this.deviceStatus === 'searching' ? '正在搜索附近设备…' : '搜索附近设备')
              .layoutWeight(1)
              .height(50)
              .fontSize(17)
              .fontWeight(FontWeight.Medium)
              .fontColor('#FFFFFF')
              .backgroundColor(COLOR_TEAL)
              .borderRadius(25)
              .enabled(!this.requestingPermission)
              .onClick(() => {
                this.discoverDevices();
              })

            Button('刷新')
              .width(88)
              .height(50)
              .fontSize(16)
              .fontColor(COLOR_INK)
              .backgroundColor(COLOR_SURFACE)
              .borderRadius(25)
              .onClick(() => {
                this.refreshDevices();
              })
          }
          .width('100%')

          if (this.deviceNotice.length > 0) {
            Text(this.deviceNotice)
              .width('100%')
              .fontSize(13)
              .lineHeight(19)
              .fontColor(this.deviceStatus === 'error' ? COLOR_DANGER : COLOR_MUTED)
          }
        }
        .width('100%')
        .padding(20)
        .backgroundColor(COLOR_CARD)
        .borderRadius(24)
        .border({ width: 1, color: '#D6E4F5' })
        .margin({ top: 18 })

        if (this.bound.length > 0) {
          Text('已连接的同伴')
            .width('100%')
            .fontSize(15)
            .fontWeight(FontWeight.Medium)
            .fontColor(COLOR_MUTED)
            .margin({ top: 20, bottom: 10 })

          Column({ space: 10 }) {
            ForEach(this.bound, (device: PeerDevice) => {
              Row({ space: 12 }) {
                Row()
                  .width(12)
                  .height(12)
                  .borderRadius(6)
                  .backgroundColor(COLOR_TEAL)
                Column({ space: 3 }) {
                  Text(device.deviceName)
                    .fontSize(20)
                    .fontWeight(FontWeight.Bold)
                    .fontColor(COLOR_INK)
                    .maxLines(1)
                  Text('已连接，可以邀请')
                    .fontSize(13)
                    .fontColor(COLOR_TEAL_DARK)
                }
                .layoutWeight(1)
                .alignItems(HorizontalAlign.Start)

                Button('邀请')
                  .width(92)
                  .height(42)
                  .fontSize(16)
                  .fontWeight(FontWeight.Medium)
                  .fontColor('#FFFFFF')
                  .backgroundColor(COLOR_TEAL)
                  .borderRadius(21)
                  .enabled(!this.actionBusy)
                  .onClick(() => {
                    this.invitePeer(device);
                  })
              }
              .width('100%')
              .padding({ left: 16, right: 14, top: 13, bottom: 13 })
              .backgroundColor(COLOR_CARD)
              .borderRadius(18)
              .border({ width: 1, color: '#D6E4F5' })
            }, (device: PeerDevice) => device.deviceId)
          }
          .width('100%')
        }

        if (this.discovered.length > 0) {
          Text('发现附近的设备')
            .width('100%')
            .fontSize(15)
            .fontWeight(FontWeight.Medium)
            .fontColor(COLOR_MUTED)
            .margin({ top: 20, bottom: 10 })

          Column({ space: 10 }) {
            ForEach(this.discovered, (device: PeerDevice) => {
              Row({ space: 12 }) {
                Row()
                  .width(12)
                  .height(12)
                  .borderRadius(6)
                  .backgroundColor(COLOR_O)
                Column({ space: 3 }) {
                  Text(device.deviceName)
                    .fontSize(20)
                    .fontWeight(FontWeight.Bold)
                    .fontColor(COLOR_INK)
                    .maxLines(1)
                  Text(this.bindingDeviceId === device.deviceId ? '正在建立信任连接…' : '发现附近设备，绑定后即可邀请')
                    .fontSize(13)
                    .fontColor(COLOR_MUTED)
                }
                .layoutWeight(1)
                .alignItems(HorizontalAlign.Start)

                Button(this.bindingDeviceId === device.deviceId ? '连接中' : '绑定')
                  .width(92)
                  .height(42)
                  .fontSize(16)
                  .fontWeight(FontWeight.Medium)
                  .fontColor(COLOR_TEAL_DARK)
                  .backgroundColor(COLOR_TEAL_SOFT)
                  .borderRadius(21)
                  .enabled(this.bindingDeviceId.length === 0 && !this.actionBusy)
                  .onClick(() => {
                    this.bindPeer(device);
                  })
              }
              .width('100%')
              .padding({ left: 16, right: 14, top: 13, bottom: 13 })
              .backgroundColor(COLOR_CARD)
              .borderRadius(18)
              .border({ width: 1, color: '#D6E4F5' })
            }, (device: PeerDevice) => device.deviceId)
          }
          .width('100%')
        }

        if (this.bound.length === 0 && this.discovered.length === 0) {
          Text(this.deviceStatus === 'searching' ? '正在寻找同伴，请稍等片刻…' :
            '还没有发现同伴设备。让同伴也打开本应用，再点上面的“搜索附近设备”。')
            .width('100%')
            .fontSize(14)
            .lineHeight(22)
            .fontColor(COLOR_MUTED)
            .textAlign(TextAlign.Center)
            .padding({ left: 20, right: 20, top: 24, bottom: 12 })
        }

        Row({ space: 10 }) {
          Text('3 × 3')
            .fontSize(13)
            .fontWeight(FontWeight.Bold)
            .fontColor(COLOR_TEAL_DARK)
            .padding({ left: 10, right: 10, top: 5, bottom: 5 })
            .backgroundColor(COLOR_TEAL_SOFT)
            .borderRadius(12)
          Text('轮流落子，横、竖或斜线先连成三子的一方获胜。')
            .fontSize(13)
            .fontColor(COLOR_MUTED)
            .layoutWeight(1)
        }
        .width('100%')
        .alignItems(VerticalAlign.Center)
        .margin({ top: 22 })
      }
      .width('100%')
      .padding({ left: 24, right: 24, top: 28, bottom: 110 })
      .alignItems(HorizontalAlign.Start)
    }
    .width('100%')
    .height('100%')
    .scrollBar(BarState.Off)
  }

  @Builder
  invitingView() {
    Column() {
      this.playersRow()

      Text('等待同伴加入…')
        .width('100%')
        .fontSize(30)
        .fontWeight(FontWeight.Bold)
        .fontColor(COLOR_INK)
        .textAlign(TextAlign.Center)
        .margin({ top: 18 })

      Text(`已向 ${this.peerName} 发出邀请，等待对方接受。`)
        .width('100%')
        .fontSize(16)
        .fontColor(COLOR_MUTED)
        .textAlign(TextAlign.Center)
        .margin({ top: 6 })

      Text('同伴接受后，本机执 X 先手。')
        .width('100%')
        .fontSize(14)
        .fontWeight(FontWeight.Medium)
        .fontColor(COLOR_TEAL_DARK)
        .textAlign(TextAlign.Center)
        .margin({ top: 8 })

      Column() {
        this.boardView()
      }
      .width('100%')
      .alignItems(HorizontalAlign.Center)
      .margin({ top: 14 })

      Blank()

      Button('取消邀请')
        .width('100%')
        .height(52)
        .fontSize(17)
        .fontWeight(FontWeight.Medium)
        .fontColor(COLOR_INK)
        .backgroundColor(COLOR_CARD)
        .borderRadius(26)
        .border({ width: 1, color: '#D6E4F5' })
        .enabled(!this.actionBusy)
        .onClick(() => {
          this.cancelInvite();
        })

      this.rulesFooter()
    }
    .width('100%')
    .height('100%')
    .padding({ left: 24, right: 24, top: 20, bottom: 68 })
  }

  @Builder
  incomingView() {
    Column() {
      this.playersRow()

      Text('收到一份对局邀请')
        .width('100%')
        .fontSize(30)
        .fontWeight(FontWeight.Bold)
        .fontColor(COLOR_INK)
        .textAlign(TextAlign.Center)
        .margin({ top: 18 })

      Text(`${this.peerName} 邀请你对局。`)
        .width('100%')
        .fontSize(16)
        .fontColor(COLOR_MUTED)
        .textAlign(TextAlign.Center)
        .margin({ top: 6 })

      Column() {
        this.boardView()
      }
      .width('100%')
      .alignItems(HorizontalAlign.Center)
      .margin({ top: 14 })

      Blank()

      Row({ space: 12 }) {
        Button('接受邀请 · 执 O')
          .layoutWeight(2)
          .height(54)
          .fontSize(18)
          .fontWeight(FontWeight.Bold)
          .fontColor('#FFFFFF')
          .backgroundColor(COLOR_TEAL)
          .borderRadius(27)
          .enabled(!this.actionBusy)
          .onClick(() => {
            this.acceptInvite();
          })

        Button('暂不加入')
          .layoutWeight(1)
          .height(54)
          .fontSize(16)
          .fontWeight(FontWeight.Medium)
          .fontColor(COLOR_INK)
          .backgroundColor(COLOR_CARD)
          .borderRadius(27)
          .border({ width: 1, color: '#D6E4F5' })
          .enabled(!this.actionBusy)
          .onClick(() => {
            this.declineInvite();
          })
      }
      .width('100%')

      this.rulesFooter()
    }
    .width('100%')
    .height('100%')
    .padding({ left: 24, right: 24, top: 20, bottom: 68 })
  }

  @Builder
  playingView() {
    Column() {
      this.playersRow()

      Text(this.currentStatusTitle())
        .width('100%')
        .fontSize(30)
        .fontWeight(FontWeight.Bold)
        .fontColor(this.currentTitleColor())
        .textAlign(TextAlign.Center)
        .margin({ top: 16 })

      Text(this.currentStatusSubtitle())
        .width('100%')
        .fontSize(16)
        .fontColor(COLOR_MUTED)
        .textAlign(TextAlign.Center)
        .margin({ top: 6 })

      Text(this.soloMode ? `人机对练 · 你执 ${this.localRole} · 已落 ${this.game.moveCount} 子` :
        `第 ${this.game.round} 局 · 你执 ${this.localRole} · 已落 ${this.game.moveCount} 子`)
        .width('100%')
        .fontSize(14)
        .fontColor(COLOR_MUTED)
        .textAlign(TextAlign.Center)
        .margin({ top: 6 })

      Column() {
        this.boardView()
      }
      .width('100%')
      .alignItems(HorizontalAlign.Center)
      .margin({ top: 14 })

      Blank()

      if (this.soloMode) {
        if (this.game.status === STATUS_FINISHED) {
          Button('再来一局')
            .width('100%')
            .height(52)
            .fontSize(18)
            .fontWeight(FontWeight.Bold)
            .fontColor('#FFFFFF')
            .backgroundColor(COLOR_TEAL)
            .borderRadius(26)
            .shadow({ radius: 16, color: '#332563EB', offsetX: 0, offsetY: 7 })
            .onClick(() => {
              this.requestRematch();
            })

          Button('返回大厅')
            .width('100%')
            .height(38)
            .fontSize(15)
            .fontWeight(FontWeight.Medium)
            .fontColor(COLOR_TEAL_DARK)
            .backgroundColor('#99FFFFFF')
            .borderRadius(19)
            .border({ width: 1, color: '#CCFFFFFF' })
            .margin({ top: 4 })
            .onClick(() => {
              this.leaveGame();
            })
        } else {
          Button('结束对练 · 返回大厅')
            .width('100%')
            .height(50)
            .fontSize(16)
            .fontWeight(FontWeight.Medium)
            .fontColor(COLOR_INK)
            .backgroundColor('#BFFFFFFF')
            .borderRadius(25)
            .border({ width: 1, color: '#D9FFFFFF' })
            .shadow({ radius: 12, color: '#14203A80', offsetX: 0, offsetY: 5 })
            .onClick(() => {
              this.leaveGame();
            })
        }
        this.rulesFooter()
      } else {
        if (this.game.status === STATUS_FINISHED && this.localRole === SYMBOL_X) {
          Button('再来一局')
            .width('100%')
            .height(52)
            .fontSize(18)
            .fontWeight(FontWeight.Bold)
            .fontColor('#FFFFFF')
            .backgroundColor(COLOR_TEAL)
            .borderRadius(26)
            .enabled(!this.actionBusy)
            .onClick(() => {
              this.requestRematch();
            })

          Button('离开对局')
            .width('100%')
            .height(36)
            .fontSize(14)
            .fontColor(COLOR_MUTED)
            .backgroundColor('#00000000')
            .borderRadius(18)
            .enabled(!this.actionBusy)
            .margin({ top: 2 })
            .onClick(() => {
              this.leaveGame();
            })
        } else {
          if (this.game.status === STATUS_FINISHED && this.localRole === SYMBOL_O) {
            Text('等待邀请方开始下一局，或离开后重新邀请。')
              .width('100%')
              .fontSize(13)
              .fontColor(COLOR_MUTED)
              .textAlign(TextAlign.Center)
              .margin({ bottom: 8 })
          }

          Row({ space: 12 }) {
            Button('同步 / 重试')
              .layoutWeight(1)
              .height(50)
              .fontSize(16)
              .fontWeight(FontWeight.Medium)
              .fontColor(COLOR_TEAL_DARK)
              .backgroundColor(COLOR_TEAL_SOFT)
              .borderRadius(25)
              .enabled(!this.actionBusy && !this.sendingMove)
              .onClick(() => {
                this.syncGame();
              })

            Button('离开对局')
              .layoutWeight(1)
              .height(50)
              .fontSize(16)
              .fontWeight(FontWeight.Medium)
              .fontColor(COLOR_INK)
              .backgroundColor(COLOR_CARD)
              .borderRadius(25)
              .border({ width: 1, color: '#D6E4F5' })
              .enabled(!this.actionBusy)
              .onClick(() => {
                this.leaveGame();
              })
          }
          .width('100%')

          if (this.game.status !== STATUS_FINISHED) {
            this.rulesFooter()
          }
        }
      }
    }
    .width('100%')
    .height('100%')
    .padding({ left: 24, right: 24, top: 20, bottom: 68 })
  }

  build() {
    Stack({ alignContent: Alignment.TopStart }) {
      Row()
        .width(380)
        .height(380)
        .borderRadius(190)
        .backgroundColor('#402563EB')
        .position({ x: -160, y: 80 })
        .blur(46)

      Row()
        .width(320)
        .height(320)
        .borderRadius(160)
        .backgroundColor('#6657B8FF')
        .position({ x: 540, y: -110 })
        .blur(52)

      Row()
        .width(360)
        .height(360)
        .borderRadius(180)
        .backgroundColor('#4D2F8FE0')
        .position({ x: 500, y: 920 })
        .blur(54)

      Row()
        .width(260)
        .height(260)
        .borderRadius(130)
        .backgroundColor('#669EC8FF')
        .position({ x: -80, y: 1000 })
        .blur(50)

      Column() {
        if (this.phase === PHASE_LOBBY) {
          this.lobbyView()
        } else if (this.phase === PHASE_INVITING) {
          this.invitingView()
        } else if (this.phase === PHASE_INCOMING) {
          this.incomingView()
        } else {
          this.playingView()
        }
      }
      .width('100%')
      .height('100%')
    }
    .width('100%')
    .height('100%')
    .backgroundColor('#EAF4FF')
    .linearGradient({
      angle: 155,
      colors: [['#D4E7FF', 0.0], ['#ECF5FF', 0.46], ['#F8FBFF', 1.0]]
    })
  }
}
