import { distributedDeviceManager } from '@kit.DistributedServiceKit';
import { abilityAccessCtrl, common, Permissions } from '@kit.AbilityKit';
import Global from '../common/Global';
import Logger from '../common/Logger';
import GameBus from '../common/GameBus';
import { GameMessage, WinResult } from '../common/Types';
import { DeviceDialog } from '../view/DeviceDialog';

const TAG: string = '[GameHome]';
const EMPTY_BOARD: string = '---------';

@Entry
@Component
struct GameHome {
  @State board: string = EMPTY_BOARD;
  @State phase: string = 'idle';
  @State myRole: string = '';
  @State turn: string = 'X';
  @State winner: string = '';
  @State winningLine: string = '';
  @State round: number = 1;
  @State peerName: string = '';
  @State peerNetworkId: string = '';
  @State gameId: string = '';
  @State localName: string = '';
  @State discoveredCount: number = 0;
  @State boundCount: number = 0;
  @State hasIncomingInvite: boolean = false;
  @State inviteName: string = '';
  @State inviteNetworkId: string = '';
  @State inviteGameId: string = '';
  @State sendingInvite: boolean = false;

  private cells: Array<number> = [0, 1, 2, 3, 4, 5, 6, 7, 8];
  private dialogController?: CustomDialogController = undefined;
  private requestingPermission: boolean = false;
  private sendingMessage: boolean = false;
  private gameBusListener: (message: GameMessage) => void = (message: GameMessage) => this.handleGameMessage(message);
  private deviceListListener: () => void = () => this.refreshDeviceCounts();
  private discoveryNoticeListener: (message: string) => void = (message: string) => this.showMessage(message);

  aboutToAppear(): void {
    Global.RemoteDeviceManager.addDeviceListListener(this.deviceListListener);
    Global.RemoteDeviceManager.addDiscoveryNoticeListener(this.discoveryNoticeListener);
    GameBus.subscribe(this.gameBusListener);
    this.refreshDeviceCounts();
    this.discoverDevices(false);
  }

  aboutToDisappear(): void {
    Global.RemoteDeviceManager.removeDeviceListListener(this.deviceListListener);
    Global.RemoteDeviceManager.removeDiscoveryNoticeListener(this.discoveryNoticeListener);
    GameBus.unsubscribe(this.gameBusListener);
  }

  private showMessage(message: string): void {
    this.getUIContext().getPromptAction().showToast({ message: message });
  }

  private refreshDeviceCounts(): void {
    if (!Global.RemoteDeviceManager.isReady()) {
      this.discoveredCount = 0;
      this.boundCount = 0;
      return;
    }
    try {
      this.discoveredCount = Global.RemoteDeviceManager.exportDeviceList().length;
      this.boundCount = Global.RemoteDeviceManager.exportBoundList().length;
    } catch (err) {
      Logger.error(TAG, `Refresh counts failed: ${err}`);
    }
  }

  private async requestPermission(context: common.UIAbilityContext): Promise<boolean> {
    const atManager = abilityAccessCtrl.createAtManager();
    const permissions: Array<Permissions> = ['ohos.permission.DISTRIBUTED_DATASYNC'];
    const result = await atManager.requestPermissionsFromUser(context, permissions);
    return result.authResults.length === permissions.length &&
      result.authResults.every((status: number) => status === abilityAccessCtrl.GrantStatus.PERMISSION_GRANTED);
  }

  private async ensureDeviceManager(): Promise<boolean> {
    if (Global.RemoteDeviceManager.isReady()) {
      this.localName = Global.RemoteDeviceManager.getLocalDeviceName();
      return true;
    }
    if (this.requestingPermission) {
      return false;
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showMessage('应用尚未就绪，请稍后再试');
      return false;
    }
    this.requestingPermission = true;
    try {
      const granted = await this.requestPermission(context);
      if (!granted) {
        this.showMessage('需要允许“多设备协同”权限才能发现和连接同伴');
        return false;
      }
      Global.RemoteDeviceManager.initialize();
      this.localName = Global.RemoteDeviceManager.getLocalDeviceName();
      this.refreshDeviceCounts();
      return true;
    } catch (err) {
      const error = err as Error;
      Logger.error(TAG, `Initialize DeviceManager failed: ${error.message}`);
      this.showMessage(`初始化设备服务失败：${error.message}`);
      return false;
    } finally {
      this.requestingPermission = false;
    }
  }

  private async discoverDevices(showHint: boolean): Promise<void> {
    if (!(await this.ensureDeviceManager())) {
      return;
    }
    try {
      Global.RemoteDeviceManager.refreshBoundList();
      Global.RemoteDeviceManager.restartDiscover();
      this.refreshDeviceCounts();
      if (showHint) {
        this.showMessage('正在搜索附近设备');
      }
    } catch (err) {
      const error = err as Error;
      Logger.error(TAG, `Discover failed: ${error.message}`);
      this.showMessage(`搜索失败：${error.message}`);
    }
  }

  private stopDiscovering(): void {
    try {
      Global.RemoteDeviceManager.stopDiscover();
      this.showMessage('已停止搜索');
    } catch (err) {
      const error = err as Error;
      this.showMessage(`停止搜索失败：${error.message}`);
    }
  }

  showDeviceDialog(): void {
    if (!Global.RemoteDeviceManager.isReady()) {
      this.showMessage('请先允许权限并搜索附近设备');
      return;
    }
    if (this.dialogController !== undefined) {
      this.dialogController.close();
    }
    this.dialogController = new CustomDialogController({
      builder: DeviceDialog({
        onInvite: (device: distributedDeviceManager.DeviceBasicInfo) => {
          this.inviteDevice(device);
        }
      }),
      autoCancel: true
    });
    this.dialogController.open();
  }

  private makeMessage(kind: string): GameMessage {
    return {
      kind: kind,
      gameId: this.gameId,
      senderNetworkId: Global.RemoteDeviceManager.getLocalNetworkId(),
      senderName: Global.RemoteDeviceManager.getLocalDeviceName(),
      board: this.board,
      round: this.round,
      turn: this.turn,
      winner: this.winner,
      winningLine: this.winningLine
    };
  }

  private newGameId(): string {
    return `${Date.now()}-${Math.floor(Math.random() * 100000)}`;
  }

  private async sendMessage(message: GameMessage, targetNetworkId: string): Promise<boolean> {
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showMessage('应用尚未就绪，请稍后再试');
      return false;
    }
    if (this.sendingMessage) {
      return false;
    }
    this.sendingMessage = true;
    try {
      await Global.RemoteDeviceManager.sendGameMessage(context, targetNetworkId, message);
      return true;
    } catch (err) {
      const error = err as Error;
      Logger.error(TAG, `Send ${message.kind} failed: ${error.message}`);
      this.showMessage(`发送失败：${error.message}`);
      return false;
    } finally {
      this.sendingMessage = false;
    }
  }

  private clearSession(): void {
    this.board = EMPTY_BOARD;
    this.phase = 'idle';
    this.myRole = '';
    this.turn = 'X';
    this.winner = '';
    this.winningLine = '';
    this.round = 1;
    this.peerName = '';
    this.peerNetworkId = '';
    this.gameId = '';
    this.hasIncomingInvite = false;
    this.inviteName = '';
    this.inviteNetworkId = '';
    this.inviteGameId = '';
    this.sendingInvite = false;
  }

  private canStartNewGame(): boolean {
    return this.phase === 'idle' && !this.hasIncomingInvite && !this.sendingInvite;
  }

  private async inviteDevice(device: distributedDeviceManager.DeviceBasicInfo): Promise<void> {
    if (!this.canStartNewGame()) {
      this.showMessage('当前已有对局或邀请，请先结束当前对局');
      return;
    }
    if (device.networkId === undefined || device.networkId.length === 0) {
      this.showMessage('目标设备当前不可用，请刷新设备列表');
      return;
    }
    if (!(await this.ensureDeviceManager())) {
      return;
    }
    const networkId = device.networkId;
    this.clearSession();
    this.gameId = this.newGameId();
    this.peerNetworkId = networkId;
    this.peerName = device.deviceName;
    this.phase = 'waiting';
    this.sendingInvite = true;
    const message = this.makeMessage('invite');
    const sent = await this.sendMessage(message, networkId);
    this.sendingInvite = false;
    if (!sent) {
      this.clearSession();
      return;
    }
    this.showMessage(`已向 ${this.peerName} 发送邀请`);
  }

  private async acceptInvite(): Promise<void> {
    if (!this.hasIncomingInvite) {
      return;
    }
    if (!(await this.ensureDeviceManager())) {
      return;
    }
    const networkId = this.inviteNetworkId;
    const name = this.inviteName;
    const id = this.inviteGameId;
    this.clearSession();
    this.gameId = id;
    this.peerNetworkId = networkId;
    this.peerName = name;
    this.phase = 'playing';
    this.myRole = 'O';
    this.turn = 'X';
    this.board = EMPTY_BOARD;
    this.round = 1;
    const sent = await this.sendMessage(this.makeMessage('accept'), networkId);
    if (!sent) {
      this.clearSession();
      this.showMessage('接受邀请失败，请重试');
      return;
    }
    this.showMessage('已接受邀请，你执 O，等待对方落子');
  }

  private async declineInvite(): Promise<void> {
    if (!this.hasIncomingInvite) {
      return;
    }
    const networkId = this.inviteNetworkId;
    const id = this.inviteGameId;
    const name = this.inviteName;
    this.clearSession();
    this.gameId = id;
    this.peerNetworkId = networkId;
    this.peerName = name;
    if (await this.ensureDeviceManager()) {
      await this.sendMessage(this.makeMessage('decline'), networkId);
    }
    this.clearSession();
  }

  private handleGameMessage(message: GameMessage): void {
    switch (message.kind) {
      case 'invite':
        this.onInviteReceived(message);
        break;
      case 'accept':
        this.onAcceptReceived(message);
        break;
      case 'state':
        this.onStateReceived(message);
        break;
      case 'decline':
        this.onDeclineReceived(message);
        break;
      case 'leave':
        this.onLeaveReceived(message);
        break;
      default:
        Logger.warn(TAG, `Unknown message kind: ${message.kind}`);
        break;
    }
  }

  private onInviteReceived(message: GameMessage): void {
    if (message.senderNetworkId.length === 0) {
      return;
    }
    if (this.phase !== 'idle' || this.hasIncomingInvite) {
      this.showMessage('当前已有对局或邀请，未接受新的邀请');
      return;
    }
    this.clearSession();
    this.hasIncomingInvite = true;
    this.inviteNetworkId = message.senderNetworkId;
    this.inviteName = message.senderName;
    this.inviteGameId = message.gameId;
    this.showMessage(`${message.senderName} 邀请你加入对局`);
  }

  private onAcceptReceived(message: GameMessage): void {
    if (this.phase !== 'waiting' || message.gameId !== this.gameId ||
      message.senderNetworkId !== this.peerNetworkId) {
      return;
    }
    this.phase = 'playing';
    this.myRole = 'X';
    this.board = EMPTY_BOARD;
    this.turn = 'X';
    this.winner = '';
    this.winningLine = '';
    this.round = 1;
    this.showMessage('对方已接受邀请，你执 X，请先落子');
  }

  private isValidBoard(board: string): boolean {
    if (board.length !== 9) {
      return false;
    }
    for (let i = 0; i < board.length; i++) {
      const cell = board.charAt(i);
      if (cell !== 'X' && cell !== 'O' && cell !== '-') {
        return false;
      }
    }
    return true;
  }

  private onStateReceived(message: GameMessage): void {
    if (this.phase !== 'playing' || message.gameId !== this.gameId ||
      message.senderNetworkId !== this.peerNetworkId) {
      return;
    }
    if (!this.isValidBoard(message.board)) {
      return;
    }
    if (message.turn !== 'X' && message.turn !== 'O') {
      return;
    }
    this.board = message.board;
    this.round = message.round;
    this.turn = message.turn;
    this.winner = message.winner;
    this.winningLine = message.winningLine;
  }

  private onDeclineReceived(message: GameMessage): void {
    if (this.phase !== 'waiting' || message.gameId !== this.gameId) {
      return;
    }
    this.clearSession();
    this.showMessage('对方暂未接受邀请');
  }

  private onLeaveReceived(message: GameMessage): void {
    if (this.phase === 'idle' || message.gameId !== this.gameId) {
      return;
    }
    this.clearSession();
    this.showMessage('对方已离开对局');
  }

  private isHost(): boolean {
    return this.myRole === 'X';
  }

  private isGameOver(): boolean {
    return this.winner.length > 0;
  }

  private async sendCurrentState(): Promise<void> {
    if (this.peerNetworkId.length === 0 || this.gameId.length === 0) {
      this.showMessage('当前没有可同步的对局');
      return;
    }
    const sent = await this.sendMessage(this.makeMessage('state'), this.peerNetworkId);
    if (sent) {
      this.showMessage('已同步当前棋盘');
    }
  }

  private async resendInvite(): Promise<void> {
    if (this.phase !== 'waiting' || this.sendingInvite) {
      return;
    }
    this.sendingInvite = true;
    const sent = await this.sendMessage(this.makeMessage('invite'), this.peerNetworkId);
    this.sendingInvite = false;
    if (sent) {
      this.showMessage('邀请已重新发送');
    }
  }

  private async cancelInvite(): Promise<void> {
    if (this.phase !== 'waiting') {
      return;
    }
    await this.sendMessage(this.makeMessage('decline'), this.peerNetworkId);
    this.clearSession();
  }

  private async leaveGame(): Promise<void> {
    if (this.phase === 'idle') {
      return;
    }
    if (this.peerNetworkId.length > 0) {
      await this.sendMessage(this.makeMessage('leave'), this.peerNetworkId);
    }
    this.clearSession();
    this.showMessage('已离开对局');
  }

  private restartGame(): void {
    if (!this.isHost() || !this.isGameOver()) {
      return;
    }
    this.board = EMPTY_BOARD;
    this.turn = 'X';
    this.winner = '';
    this.winningLine = '';
    this.round += 1;
    this.phase = 'playing';
    this.sendCurrentState();
  }

  private evaluateBoard(board: string): WinResult {
    const lines: Array<Array<number>> = [
      [0, 1, 2], [3, 4, 5], [6, 7, 8],
      [0, 3, 6], [1, 4, 7], [2, 5, 8],
      [0, 4, 8], [2, 4, 6]
    ];
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const a = board.charAt(line[0]);
      if (a !== '-' && a === board.charAt(line[1]) && a === board.charAt(line[2])) {
        return {
          winner: a,
          line: `${line[0]},${line[1]},${line[2]}`
        };
      }
    }
    if (board.indexOf('-') === -1) {
      return {
        winner: 'draw',
        line: ''
      };
    }
    return {
      winner: '',
      line: ''
    };
  }

  private moveCount(): number {
    let count = 0;
    for (let i = 0; i < this.board.length; i++) {
      if (this.board.charAt(i) !== '-') {
        count++;
      }
    }
    return count;
  }

  private isWinningCell(index: number): boolean {
    if (this.winningLine.length === 0) {
      return false;
    }
    return this.winningLine.split(',').indexOf(index.toString()) >= 0;
  }

  private cellText(index: number): string {
    const value = this.board.charAt(index);
    return value === '-' ? ' ' : value;
  }

  private cellColor(index: number): string {
    const value = this.board.charAt(index);
    if (value === 'X') {
      return '#2F6B4F';
    }
    if (value === 'O') {
      return '#C46A27';
    }
    return '#1F2937';
  }

  private cellBackground(index: number): string {
    return this.isWinningCell(index) ? '#D9F3E2' : '#FFFFFF';
  }

  private handleCellClick(index: number): void {
    if (this.phase !== 'playing' || this.isGameOver() || this.myRole.length === 0 ||
      this.turn !== this.myRole) {
      return;
    }
    if (this.board.charAt(index) !== '-') {
      return;
    }
    const chars = this.board.split('');
    chars[index] = this.myRole;
    this.board = chars.join('');
    const result = this.evaluateBoard(this.board);
    if (result.winner.length > 0) {
      this.winner = result.winner;
      this.winningLine = result.line;
    } else {
      this.turn = this.myRole === 'X' ? 'O' : 'X';
    }
    this.sendCurrentState();
  }

  private statusText(): string {
    if (this.hasIncomingInvite) {
      return '收到对局邀请';
    }
    if (this.phase === 'waiting') {
      return '等待对方接受邀请';
    }
    if (this.phase === 'playing') {
      if (this.winner === 'draw') {
        return '平局';
      }
      if (this.winner.length > 0) {
        return this.winner === this.myRole ? '这一局，你赢了！' : '同伴赢下这一局';
      }
      return this.turn === this.myRole ? '轮到你了' : '同伴正在思考';
    }
    return '准备好来一局？';
  }

  private statusHint(): string {
    if (this.hasIncomingInvite) {
      return `${this.inviteName} 邀请你加入对局，邀请方执 X 先手`;
    }
    if (this.phase === 'waiting') {
      return `已向 ${this.peerName} 发送邀请`;
    }
    if (this.phase === 'playing') {
      if (this.winner.length > 0) {
        return this.isHost() ? '点击“再来一局”开始下一局' : '等待邀请方再来一局';
      }
      return this.turn === this.myRole ? '选择一个空格落子' : '等待同伴落子';
    }
    return '先绑定附近同伴，再发起一局双人棋';
  }

  private roleTitle(): string {
    if (this.myRole === 'X') {
      return '你执 X';
    }
    if (this.myRole === 'O') {
      return '你执 O';
    }
    if (this.phase === 'waiting') {
      return '等待接受';
    }
    return '等待开局';
  }

  private opponentRole(): string {
    if (this.myRole === 'X') {
      return '对手 O';
    }
    if (this.myRole === 'O') {
      return '对手 X';
    }
    return '对手';
  }

  @Builder
  header() {
    Row() {
      Column({ space: 4 }) {
        Text('双人井字棋')
          .fontSize(30)
          .fontWeight(700)
          .fontColor('#173B2A')
        Text('两台设备 · 同局棋盘')
          .fontSize(13)
          .fontColor('#6B7F72')
      }
      .alignItems(HorizontalAlign.Start)

      Blank()

      Text('附近对局')
        .fontSize(12)
        .fontWeight(600)
        .fontColor('#2F6B4F')
        .padding({ left: 12, right: 12, top: 6, bottom: 6 })
        .backgroundColor('#DDF1E3')
        .borderRadius(16)
    }
    .width('100%')
    .alignItems(VerticalAlign.Top)
  }

  @Builder
  deviceCard() {
    Column({ space: 10 }) {
      Row() {
        Column({ space: 3 }) {
          Text('连接附近的同伴')
            .fontSize(17)
            .fontWeight(600)
            .fontColor('#1F2937')
          Text('同一 Wi-Fi、开启蓝牙，并让两台设备都打开本应用')
            .fontSize(11)
            .fontColor('#6B7280')
        }
        .alignItems(HorizontalAlign.Start)
        .layoutWeight(1)

        Text(this.boundCount > 0 ? '已绑定' : '待绑定')
          .fontSize(11)
          .fontColor(this.boundCount > 0 ? '#2F6B4F' : '#B45309')
          .padding({ left: 8, right: 8, top: 4, bottom: 4 })
          .backgroundColor(this.boundCount > 0 ? '#E4F4E8' : '#FEF3C7')
          .borderRadius(10)
      }
      .width('100%')

      Row({ space: 10 }) {
        Button('搜索附近设备')
          .layoutWeight(1)
          .height(42)
          .fontSize(14)
          .backgroundColor('#2F6B4F')
          .fontColor('#FFFFFF')
          .onClick(() => {
            this.discoverDevices(true);
          })

        Button('停止搜索')
          .height(42)
          .fontSize(14)
          .backgroundColor('#E8EFEA')
          .fontColor('#2F4F3C')
          .onClick(() => {
            this.stopDiscovering();
          })
      }
      .width('100%')

      Row({ space: 10 }) {
        Button(`设备列表 (${this.boundCount + this.discoveredCount})`)
          .layoutWeight(1)
          .height(40)
          .fontSize(14)
          .backgroundColor('#FFFFFF')
          .fontColor('#2F6B4F')
          .border({ width: 1, color: '#B9D4C3' })
          .onClick(() => {
            this.showDeviceDialog();
          })

        Button('重新搜索')
          .height(40)
          .fontSize(14)
          .backgroundColor('#F1F6F2')
          .fontColor('#486552')
          .onClick(() => {
            this.discoverDevices(true);
          })
      }
      .width('100%')

      if (this.localName.length > 0) {
        Text(`本机：${this.localName}`)
          .fontSize(12)
          .fontColor('#6B7280')
          .width('100%')
      }
    }
    .width('100%')
    .padding(16)
    .backgroundColor('#FFFFFF')
    .borderRadius(22)
    .border({ width: 1, color: '#E3ECE6' })
  }

  @Builder
  inviteCard() {
    Column({ space: 10 }) {
      Text(`${this.inviteName} 邀请你加入对局`)
        .fontSize(18)
        .fontWeight(700)
        .fontColor('#173B2A')
      Text('邀请方执 X，接受后你执 O；接受后请等待对方先落子。')
        .fontSize(12)
        .fontColor('#6B7280')
      Row({ space: 10 }) {
        Button('接受邀请 · 执 O')
          .layoutWeight(1)
          .height(42)
          .backgroundColor('#2F6B4F')
          .fontColor('#FFFFFF')
          .onClick(() => {
            this.acceptInvite();
          })
        Button('暂不加入')
          .height(42)
          .backgroundColor('#F1F4F2')
          .fontColor('#4B5F52')
          .onClick(() => {
            this.declineInvite();
          })
      }
      .width('100%')
    }
    .width('100%')
    .padding(16)
    .backgroundColor('#FFF7E8')
    .borderRadius(20)
    .border({ width: 1, color: '#F2D9A7' })
  }

  @Builder
  statusCard() {
    Column({ space: 8 }) {
      Row({ space: 10 }) {
        Column({ space: 3 }) {
          Text('对局状态')
            .fontSize(12)
            .fontColor('#7B8C80')
          Text(this.phase === 'idle' && this.myRole.length > 0 ? '对局进行中' :
            (this.phase === 'idle' ? '等待开局' : this.phase === 'waiting' ? '等待接受' : '对局进行中'))
            .fontSize(14)
            .fontWeight(600)
            .fontColor('#1F2937')
        }
        .alignItems(HorizontalAlign.Start)
        .layoutWeight(1)

        Text(this.roleTitle())
          .fontSize(12)
          .fontWeight(600)
          .fontColor('#FDE9CE')
          .backgroundColor('#A85B20')
          .padding({ left: 10, right: 10, top: 5, bottom: 5 })
          .borderRadius(12)
      }
      .width('100%')

      Text(this.statusText())
        .fontSize(23)
        .fontWeight(700)
        .fontColor('#173B2A')
        .width('100%')

      Text(this.statusHint())
        .fontSize(12)
        .fontColor('#6B7280')
        .width('100%')

      if (this.phase === 'playing' || this.myRole.length > 0) {
        Row({ space: 8 }) {
          Text(`第 ${this.round} 局 · 已落 ${this.moveCount()} 子`)
            .fontSize(12)
            .fontColor('#6B7280')
          Blank()
          Text(this.myRole.length > 0 ? `${this.opponentRole()} · ${this.peerName}` : '')
            .fontSize(12)
            .fontColor('#6B7280')
            .maxLines(1)
            .textOverflow({ overflow: TextOverflow.Ellipsis })
        }
        .width('100%')
      }
    }
    .width('100%')
    .padding({ left: 16, right: 16, top: 14, bottom: 14 })
    .backgroundColor('#F8FBF8')
    .borderRadius(20)
  }

  @Builder
  boardView() {
    Column({ space: 10 }) {
      Row() {
        Text('棋盘')
          .fontSize(14)
          .fontWeight(600)
          .fontColor('#1F2937')
        Blank()
        if (this.isGameOver() && this.myRole.length > 0) {
          Text(this.winner === 'draw' ? '本局平局' :
            (this.winner === this.myRole ? '本机获胜' : '同伴获胜'))
            .fontSize(12)
            .fontColor(this.winner === this.myRole ? '#2F6B4F' : '#A85B20')
        }
      }
      .width('100%')

      Grid() {
        ForEach(this.cells, (index: number) => {
          GridItem() {
            Stack() {
              Text(this.cellText(index))
                .fontSize(66)
                .fontWeight(700)
                .fontColor(this.cellColor(index))
            }
            .width('100%')
            .height('100%')
            .backgroundColor(this.cellBackground(index))
            .borderRadius(14)
            .border({ width: 1, color: this.isWinningCell(index) ? '#7FC69B' : '#DDE9E0' })
            .onClick(() => {
              this.handleCellClick(index);
            })
          }
        }, (index: number) => index.toString())
      }
      .columnsTemplate('1fr 1fr 1fr')
      .rowsTemplate('1fr 1fr 1fr')
      .columnsGap(10)
      .rowsGap(10)
      .width('100%')
      .aspectRatio(1)
    }
    .width('100%')
    .padding(16)
    .backgroundColor('#EEF5EF')
    .borderRadius(24)
    .border({ width: 1, color: '#DDE9E0' })
  }

  @Builder
  actionRow() {
    Row({ space: 10 }) {
      if (this.phase === 'waiting') {
        Button('重发邀请')
          .layoutWeight(1)
          .height(42)
          .fontSize(14)
          .backgroundColor('#2F6B4F')
          .fontColor('#FFFFFF')
          .enabled(!this.sendingInvite)
          .onClick(() => {
            this.resendInvite();
          })
        Button('取消邀请')
          .height(42)
          .fontSize(14)
          .backgroundColor('#F1F4F2')
          .fontColor('#4B5F52')
          .onClick(() => {
            this.cancelInvite();
          })
      } else if (this.phase === 'playing' || this.myRole.length > 0) {
        Button(this.isHost() && this.isGameOver() ? '再来一局' : '同步棋盘')
          .layoutWeight(1)
          .height(42)
          .fontSize(14)
          .backgroundColor('#2F6B4F')
          .fontColor('#FFFFFF')
          .onClick(() => {
            if (this.isHost() && this.isGameOver()) {
              this.restartGame();
            } else {
              this.sendCurrentState();
            }
          })
        Button('离开对局')
          .height(42)
          .fontSize(14)
          .backgroundColor('#F1F4F2')
          .fontColor('#4B5F52')
          .onClick(() => {
            this.leaveGame();
          })
      }
    }
    .width('100%')
  }

  build() {
    Scroll() {
      Column({ space: 14 }) {
        this.header()
        this.deviceCard()
        if (this.hasIncomingInvite) {
          this.inviteCard()
        }
        this.statusCard()
        this.boardView()
        this.actionRow()
        Text('邀请方执 X 先手，横、竖或斜线连成三子即获胜。')
          .fontSize(11)
          .fontColor('#83958A')
          .width('100%')
          .textAlign(TextAlign.Center)
      }
      .width('100%')
      .padding({ left: 18, right: 18, top: 16, bottom: 28 })
    }
    .width('100%')
    .height('100%')
    .scrollBar(BarState.Off)
    .backgroundColor('#F3F6F1')
  }
}
