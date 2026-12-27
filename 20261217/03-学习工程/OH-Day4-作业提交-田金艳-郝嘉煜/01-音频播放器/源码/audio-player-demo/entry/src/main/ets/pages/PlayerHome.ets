import { ProgressBar } from '../view/ProgressBar';
import { SongList } from '../view/SongList';
import { ControlBar } from '../view/ControlBar';
import { DeviceDialog } from '../view/DeviceDialog';
import { MUSIC_DATA } from '../common/MockSongs';
import { Song, PlayerState, PlayMode, RemoteRestoreInfo } from '../common/Types';
import Global from '../common/Global';
import Logger from '../common/Logger';
import Util from '../common/Util';
import FavoriteStore from '../common/FavoriteStore';
import { MusicStyle } from '../common/MusicStyle';
import { abilityAccessCtrl, common, Permissions } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { media } from '@kit.MediaKit';
import { window } from '@kit.ArkUI';

const TAG: string = '[PlayerHome]';
const SLEEP_TIMER_INTERVAL_MS: number = 1000;

@Entry
@Component
struct PlayerHome {
  @StorageLink("playList") playList: Array<Song> = [];

  @State playerState: PlayerState = PlayerState.NOT_INITIALIZED;
  @State playMode: PlayMode = PlayMode.SEQUENTIAL;

  // For the song list
  @State songIndex: number = 0;

  // For the progress bar
  @State current: number = 0;
  @State total: number = 0;

  // Optional extensions from page 61
  @State favoriteKeys: Array<string> = [];
  @State sleepRemainingSeconds: number = 0;
  @State sleepPresetMinutes: number = 0;
  @State discoveredCount: number = 0;
  @State boundCount: number = 0;

  private dialogController?: CustomDialogController = undefined;
  private requestingDevicePermission: boolean = false;
  private startingRemoteAbility: boolean = false;
  private favoriteStore: FavoriteStore = new FavoriteStore();
  private sleepTimerId: number = -1;
  private sleepDeadline: number = 0;
  private discoveryNoticeListener: (message: string) => void = (message: string) => this.showMessage(message);
  private deviceListListener: () => void = () => this.refreshDeviceCounts();
  private restoreInfoHandler: (info: RemoteRestoreInfo) => void =
    (info: RemoteRestoreInfo) => this.continueFromRestore(info);

  private currentSong(): Song | undefined {
    if (this.songIndex >= 0 && this.songIndex < this.playList.length) {
      return this.playList[this.songIndex];
    }
    return undefined;
  }

  private playerStateText(): string {
    if (this.playerState === PlayerState.PLAYING) {
      return '播放中';
    }
    if (this.playerState === PlayerState.PAUSED) {
      return '已暂停';
    }
    if (this.playerState === PlayerState.COMPLETED) {
      return '播放结束';
    }
    if (this.playerState === PlayerState.PREPARED) {
      return '已就绪';
    }
    if (this.playerState === PlayerState.IDLE) {
      return '待播放';
    }
    return '加载中';
  }

  private deviceStatusText(): string {
    // 先读取计数状态，确保状态变化后该文案会重新计算，而不是停留在首次渲染结果。
    const bound = this.boundCount;
    const discovered = this.discoveredCount;
    if (!Global.RemoteDeviceManager.isReady()) {
      return '尚未授权跨设备协同';
    }
    if (bound > 0) {
      return `已绑定可用 ${bound} 台 · 待绑定 ${discovered} 台`;
    }
    return `未绑定设备 · 待绑定 ${discovered} 台`;
  }

  private isCurrentFavorite(): boolean {
    const song = this.currentSong();
    return song !== undefined && this.favoriteKeys.includes(song.filePath);
  }

  private continueFromRestore(info: RemoteRestoreInfo): void {
    if (!info.shouldContinue) {
      return;
    }
    info.shouldContinue = false;
    const requestedIndex = info.playIndex;
    const requestedTime = info.currentTime;
    if (typeof requestedIndex !== 'number' || requestedIndex < 0 || requestedIndex >= this.playList.length) {
      Logger.error(TAG, `Cannot continue: song index ${requestedIndex} is not in the local playlist`);
      return;
    }
    const seekTo = typeof requestedTime === 'number' && requestedTime > 0 ? requestedTime : 0;
    Logger.info(TAG, `Continue from remote: index=${requestedIndex}, time=${seekTo}`);
    Global.PlayerManager.playIndex(requestedIndex, seekTo);
  }

  private consumePendingRestore(): void {
    if (Global.RestoreInfo.shouldContinue) {
      this.continueFromRestore(Global.RestoreInfo);
    }
  }

  private loadFavorites(context: common.UIAbilityContext): void {
    this.favoriteStore.load(context).then((keys: Array<string>) => {
      this.favoriteKeys = keys;
    });
  }

  private toggleFavorite(key: string): void {
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      return;
    }
    const wasFavorite = this.favoriteKeys.includes(key);
    if (wasFavorite) {
      this.favoriteKeys = this.favoriteKeys.filter((item: string) => item !== key);
    } else {
      this.favoriteKeys = this.favoriteKeys.concat(key);
    }
    this.favoriteStore.save(context, this.favoriteKeys);
    this.showMessage(wasFavorite ? '已取消收藏' : '已收藏');
  }

  private seekTo(value: number): void {
    if (this.total <= 0 || value < 0) {
      return;
    }
    const target = Math.min(value, this.total);
    this.current = target;
    Global.PlayerManager.seek(target);
  }

  private clearSleepTimer(): void {
    if (this.sleepTimerId !== -1) {
      clearInterval(this.sleepTimerId);
      this.sleepTimerId = -1;
    }
  }

  private updateSleepTimer(): void {
    const remaining = Math.ceil((this.sleepDeadline - Date.now()) / 1000);
    if (remaining > 0) {
      this.sleepRemainingSeconds = remaining;
      return;
    }
    this.clearSleepTimer();
    this.sleepRemainingSeconds = 0;
    this.sleepPresetMinutes = 0;
    if (Global.PlayerManager.state === PlayerState.PLAYING) {
      Global.PlayerManager.pause();
    }
    this.showMessage('睡眠定时结束，已暂停播放');
  }

  private startSleepTimer(minutes: number): void {
    this.clearSleepTimer();
    this.sleepPresetMinutes = minutes;
    this.sleepRemainingSeconds = minutes * 60;
    this.sleepDeadline = Date.now() + minutes * 60 * 1000;
    this.sleepTimerId = setInterval(() => this.updateSleepTimer(), SLEEP_TIMER_INTERVAL_MS);
    this.showMessage(`睡眠定时已设为 ${minutes} 分钟`);
  }

  private cancelSleepTimer(): void {
    this.clearSleepTimer();
    this.sleepRemainingSeconds = 0;
    this.sleepPresetMinutes = 0;
    this.showMessage('睡眠定时已关闭');
  }

  private refreshDeviceCounts(): void {
    try {
      if (!Global.RemoteDeviceManager.isReady()) {
        this.discoveredCount = 0;
        this.boundCount = 0;
        return;
      }
      this.discoveredCount = Global.RemoteDeviceManager.exportDeviceList().length;
      this.boundCount = Global.RemoteDeviceManager.exportBoundList().length;
    } catch (err) {
      this.discoveredCount = 0;
      this.boundCount = 0;
    }
  }

  @Builder
  header() {
    Row() {
      Text('正在播放')
        .fontSize(34)
        .fontWeight(700)
        .fontColor(MusicStyle.TEXT_PRIMARY)
        .maxLines(1)

      Blank()

      Row({ space: 6 }) {
        Circle()
          .width(7)
          .height(7)
          .fill(this.playerState === PlayerState.PLAYING ? MusicStyle.ACCENT : '#636366')
        Text(this.playerStateText())
          .fontSize(12)
          .fontColor(MusicStyle.TEXT_SECONDARY)
          .maxLines(1)
      }
      .alignItems(VerticalAlign.Center)
    }
    .width('100%')
    .alignItems(VerticalAlign.Center)
    .padding({ top: 6 })
  }

  @Builder
  heroCard() {
    Row() {
      Column() {
        Image($r('app.media.fake_cover'))
          .width('100%')
          .aspectRatio(1)
          .borderRadius(MusicStyle.COVER_RADIUS)
          .objectFit(ImageFit.Cover)
          .border({ width: 0.5, color: 'rgba(255,255,255,0.18)' })
          .shadow({ radius: 30, color: 0xA6000000, offsetY: 18 })

        Row() {
          Column({ space: 3 }) {
            Text(this.currentSong()?.name ?? '暂无歌曲')
              .fontSize(24)
              .fontWeight(700)
              .fontColor(MusicStyle.TEXT_PRIMARY)
              .maxLines(1)
              .textOverflow({ overflow: TextOverflow.Ellipsis })
            Text(this.currentSong()?.artist ?? '等待歌单加载')
              .fontSize(16)
              .fontColor(MusicStyle.TEXT_SECONDARY)
              .maxLines(1)
              .textOverflow({ overflow: TextOverflow.Ellipsis })
          }
          .layoutWeight(1)
          .alignItems(HorizontalAlign.Start)

          Button() {
            Text(this.isCurrentFavorite() ? '♥' : '♡')
              .fontSize(24)
              .fontColor(this.isCurrentFavorite() ? MusicStyle.ACCENT : MusicStyle.TEXT_PRIMARY)
          }
          .type(ButtonType.Circle)
          .width(44)
          .height(44)
          .backgroundColor(Color.Transparent)
          .padding(0)
          .accessibilityText(this.isCurrentFavorite() ? '取消收藏' : '收藏')
          .onClick(() => {
            const song = this.currentSong();
            if (song !== undefined) {
              this.toggleFavorite(song.filePath);
            }
          })
        }
        .width('100%')
        .margin({ top: 16 })
        .alignItems(VerticalAlign.Center)

        Text(`本地音乐 · 第 ${this.songIndex + 1} 首，共 ${this.playList.length} 首`)
          .fontSize(12)
          .fontColor(MusicStyle.TEXT_TERTIARY)
          .maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis })
          .width('100%')
          .margin({ top: 6 })
      }
      .width('68%')
      .constraintSize({ maxWidth: 340 })
      .alignItems(HorizontalAlign.Start)
    }
    .width('100%')
    .justifyContent(FlexAlign.Center)
  }

  @Builder
  deviceCard() {
    Column({ space: 8 }) {
      Row() {
        Text('跨设备接续')
          .fontSize(20)
          .fontWeight(700)
          .fontColor(MusicStyle.TEXT_PRIMARY)
      }
      .width('100%')
      .padding({ left: 4, right: 4 })

      Column() {
        Row() {
          Column({ space: 3 }) {
            Text('附近设备')
              .fontSize(16)
              .fontWeight(500)
              .fontColor(MusicStyle.TEXT_PRIMARY)
            Text(this.deviceStatusText())
              .fontSize(12)
              .fontColor(MusicStyle.TEXT_SECONDARY)
              .maxLines(2)
              .textOverflow({ overflow: TextOverflow.Ellipsis })
          }
          .layoutWeight(1)
          .alignItems(HorizontalAlign.Start)
        }
        .width('100%')
        .padding({ left: 16, right: 16, top: 14, bottom: 14 })

        Divider()
          .strokeWidth(0.5)
          .color(MusicStyle.HAIRLINE)
          .margin({ left: 16 })

        Column({ space: 8 }) {
          Row({ space: 8 }) {
            Button('发现设备')
              .layoutWeight(1)
              .height(44)
              .fontSize(14)
              .fontWeight(500)
              .fontColor(MusicStyle.TEXT_PRIMARY)
              .backgroundColor(MusicStyle.CONTROL_FILL)
              .borderRadius(12)
              .onClick(() => {
                this.discoverDevices();
              })
            Button('停止发现')
              .layoutWeight(1)
              .height(44)
              .fontSize(14)
              .fontWeight(500)
              .fontColor(MusicStyle.TEXT_PRIMARY)
              .backgroundColor(MusicStyle.CONTROL_FILL)
              .borderRadius(12)
              .onClick(() => {
                this.stopDiscovering();
              })
          }
          .width('100%')

          Row({ space: 8 }) {
            Button(`设备列表${this.boundCount > 0 ? ` · ${this.boundCount}` : ''}`)
              .layoutWeight(1)
              .height(44)
              .fontSize(14)
              .fontWeight(500)
              .fontColor(MusicStyle.TEXT_PRIMARY)
              .backgroundColor(MusicStyle.CONTROL_FILL)
              .borderRadius(12)
              .onClick(() => {
                this.showDeviceDialog();
              })
            Button('快速接续')
              .layoutWeight(1)
              .height(44)
              .fontSize(14)
              .fontWeight(500)
              .fontColor(MusicStyle.TEXT_PRIMARY)
              .backgroundColor(MusicStyle.CONTROL_FILL)
              .borderRadius(12)
              .opacity(this.boundCount > 0 ? 1 : 0.35)
              .enabled(this.boundCount > 0)
              .onClick(() => {
                this.startRemoteAbility();
              })
          }
          .width('100%')
        }
        .width('100%')
        .padding({ left: 12, right: 12, top: 12, bottom: 12 })
      }
      .width('100%')
      .backgroundColor(MusicStyle.CARD)
      .borderRadius(MusicStyle.CARD_RADIUS)
      .border({ width: 0.5, color: MusicStyle.CARD_BORDER })
    }
    .width('100%')
  }

  @Builder
  sleepPresetButton(minutes: number) {
    Button(`${minutes} 分钟`)
      .layoutWeight(1)
      .height(44)
      .fontSize(14)
      .fontWeight(this.sleepPresetMinutes === minutes ? 600 : 400)
      .fontColor(this.sleepPresetMinutes === minutes ? MusicStyle.TEXT_PRIMARY : MusicStyle.TEXT_SECONDARY)
      .backgroundColor(this.sleepPresetMinutes === minutes ? MusicStyle.SEGMENT_SELECTED : Color.Transparent)
      .borderRadius(10)
      .onClick(() => this.startSleepTimer(minutes))
  }

  @Builder
  sleepCard() {
    Column({ space: 8 }) {
      Row() {
        Text('睡眠定时')
          .fontSize(20)
          .fontWeight(700)
          .fontColor(MusicStyle.TEXT_PRIMARY)
        Blank()
        if (this.sleepRemainingSeconds > 0) {
          Text(`剩余 ${Util.formatDuration(this.sleepRemainingSeconds * 1000)}`)
            .fontSize(13)
            .fontWeight(500)
            .fontColor(MusicStyle.TEXT_PRIMARY)
        }
      }
      .width('100%')
      .padding({ left: 4, right: 4 })

      Column() {
        Row() {
          Text('到点自动暂停')
            .fontSize(16)
            .fontWeight(500)
            .fontColor(MusicStyle.TEXT_PRIMARY)
        }
        .width('100%')
        .padding({ left: 16, right: 16, top: 14, bottom: 12 })

        Column() {
          Row({ space: 4 }) {
            this.sleepPresetButton(15)
            this.sleepPresetButton(30)
            this.sleepPresetButton(60)
          }
          .width('100%')
          .padding(3)
          .backgroundColor(MusicStyle.SEGMENT_BG)
          .borderRadius(12)
        }
        .width('100%')
        .padding({ left: 12, right: 12, bottom: 12 })

        if (this.sleepRemainingSeconds > 0) {
          Divider()
            .strokeWidth(0.5)
            .color(MusicStyle.HAIRLINE)
            .margin({ left: 16 })

          Button('关闭定时')
            .width('100%')
            .height(44)
            .fontSize(15)
            .fontColor(MusicStyle.ACCENT)
            .backgroundColor(Color.Transparent)
            .borderRadius(0)
            .onClick(() => this.cancelSleepTimer())
        }
      }
      .width('100%')
      .backgroundColor(MusicStyle.CARD)
      .borderRadius(MusicStyle.CARD_RADIUS)
      .border({ width: 0.5, color: MusicStyle.CARD_BORDER })
    }
    .width('100%')
  }

  @Builder
  bottomDock() {
    Column({ space: 2 }) {
      Divider()
        .strokeWidth(0.5)
        .color(MusicStyle.DOCK_HAIRLINE)

      ProgressBar({
        current: $current,
        total: $total,
        onSeek: (value: number) => {
          this.seekTo(value);
        }
      })
      ControlBar({
        playerState: $playerState,
        selectedIndex: $songIndex,
        playMode: $playMode,
        currentFavorite: this.isCurrentFavorite(),
        onToggleFavorite: () => {
          const song = this.currentSong();
          if (song !== undefined) {
            this.toggleFavorite(song.filePath);
          }
        }
      })
    }
    .width('100%')
    .padding({ left: 20, right: 20, top: 8, bottom: 14 })
    .backgroundColor(MusicStyle.DOCK_BG)
    .backdropBlur(28)
    .borderRadius({ topLeft: 22, topRight: 22 })
  }

  build() {
    Stack({ alignContent: Alignment.TopStart }) {
      Column()
        .width('100%')
        .height('100%')
        .backgroundColor(MusicStyle.BACKGROUND)

      Column()
        .width('100%')
        .height('100%')
        .radialGradient({
          center: ['50%', '16%'],
          radius: 680,
          colors: [
            [0x26A8D8A0, 0.0],
            [0x1CB39DDB, 0.36],
            [0x0AF5C16C, 0.62],
            [0x00000000, 1.0]
          ]
        })

      Column() {
        Scroll() {
          Column({ space: 18 }) {
            this.header()
            this.heroCard()

            SongList({
              selectedIndex: $songIndex,
              favorites: $favoriteKeys,
              playerState: this.playerState,
              onToggleFavorite: (key: string) => {
                this.toggleFavorite(key);
              }
            })

            this.deviceCard()
            this.sleepCard()
          }
          .width('100%')
          .padding({ left: 20, right: 20, top: 8, bottom: 24 })
        }
        .layoutWeight(1)
        .width('100%')
        .scrollBar(BarState.Off)
        .edgeEffect(EdgeEffect.None)

        this.bottomDock()
      }
      .width('100%')
      .height('100%')
    }
    .width('100%')
    .height('100%')
    .backgroundColor(MusicStyle.BACKGROUND)
  }

  async fillPlayList(ctx: common.UIAbilityContext) {
    MUSIC_DATA.forEach((musicProp) => {
      let avFd = ctx.resourceManager.getRawFdSync(musicProp.filePath) as media.AVFileDescriptor;
      this.playList.push(new Song(musicProp, avFd));
    })
  }

  aboutToAppear() {
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      Logger.error(TAG, 'UIAbility context is unavailable');
      return;
    }
    this.applyDarkSystemBars(context);
    this.loadFavorites(context);
    this.fillPlayList(context).then(() => {
      Logger.info(TAG, 'PlayList is ready');
    });
    Global.InitializeManagers(context);
    Global.RemoteDeviceManager.addDiscoveryNoticeListener(this.discoveryNoticeListener);
    Global.RemoteDeviceManager.addDeviceListListener(this.deviceListListener);

    Global.PlayerManager.setPlayList(this.playList);
    Global.PlayerManager.setParent(this);
    Global.setRestoreInfoHandler(this.restoreInfoHandler);
    this.consumePendingRestore();
    this.refreshDeviceCounts();
    this.discoverDevices(false);
  }

  aboutToDisappear(): void {
    this.clearSleepTimer();
    Global.RemoteDeviceManager.removeDiscoveryNoticeListener(this.discoveryNoticeListener);
    Global.RemoteDeviceManager.removeDeviceListListener(this.deviceListListener);
    Global.clearRestoreInfoHandler(this.restoreInfoHandler);
  }

  onPageShow() {
    this.consumePendingRestore();
  }

  async requestPermissions(context: common.UIAbilityContext, permissions: Array<Permissions>): Promise<boolean> {
    const atManager = abilityAccessCtrl.createAtManager();
    const result = await atManager.requestPermissionsFromUser(context, permissions);
    Logger.info(TAG, `Permission result: ${JSON.stringify(result)}`);
    return result.authResults.length === permissions.length &&
      result.authResults.every((status) => status === abilityAccessCtrl.GrantStatus.PERMISSION_GRANTED);
  }

  private showMessage(message: string): void {
    this.getUIContext().getPromptAction().showToast({ message: message });
  }

  private applyDarkSystemBars(context: common.UIAbilityContext): void {
    window.getLastWindow(context).then((win: window.Window) => {
      win.setWindowSystemBarProperties({
        statusBarColor: MusicStyle.BACKGROUND,
        statusBarContentColor: MusicStyle.TEXT_PRIMARY,
        navigationBarColor: MusicStyle.BACKGROUND,
        navigationBarContentColor: MusicStyle.TEXT_PRIMARY
      }).catch((err: BusinessError) => {
        Logger.warn(TAG, `Set system bar style failed: ${err.message}`);
      });
    }).catch((err: BusinessError) => {
      Logger.warn(TAG, `Get window failed: ${err.message}`);
    });
  }

  private async discoverDevices(showStatus: boolean = true): Promise<void> {
    if (this.requestingDevicePermission) {
      return;
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showMessage('应用尚未就绪，请稍后重试。');
      return;
    }
    this.requestingDevicePermission = true;
    try {
      const manager = Global.RemoteDeviceManager;
      if (!manager.isReady()) {
        const granted = await this.requestPermissions(context, ['ohos.permission.DISTRIBUTED_DATASYNC']);
        if (!granted) {
          Logger.warn(TAG, 'Distributed data permission was not granted');
          this.showMessage('发现设备需要跨设备协同权限，请允许后再次点击“发现设备”。');
          return;
        }
        manager.initialize();
      }
      manager.restartDiscover();
      if (showStatus) {
        this.showMessage('正在发现设备...');
      }
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `Discover devices failed: [${error.code}] ${error.message}`);
      this.showMessage(`发现设备失败：${error.message}`);
    } finally {
      this.requestingDevicePermission = false;
      this.refreshDeviceCounts();
    }
  }

  private stopDiscovering(): void {
    try {
      Global.RemoteDeviceManager.stopDiscover();
      this.showMessage('设备发现已停止。');
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `Stop discovery failed: [${error.code}] ${error.message}`);
      this.showMessage(`无法停止发现：${error.message}`);
    }
  }

  private async startRemoteAbility(): Promise<void> {
    if (this.startingRemoteAbility) {
      return;
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showMessage('应用尚未就绪，请稍后重试。');
      return;
    }
    this.startingRemoteAbility = true;
    try {
      await Global.RemoteDeviceManager.startRemoteAbility(context, Global.PlayerManager.exportRestoreInfo());
      this.showMessage('已在远端设备启动应用。');
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `Remote startup failed: [${error.code}] ${error.message}`);
      this.showMessage(`无法启动远端应用：${error.message}`);
    } finally {
      this.startingRemoteAbility = false;
    }
  }

  showDeviceDialog() {
    if (!Global.RemoteDeviceManager.isReady()) {
      this.showMessage('请先点击“发现设备”并授予跨设备协同权限。');
      return;
    }
    if (this.dialogController !== undefined) {
      this.dialogController.close();
    }
    this.dialogController = new CustomDialogController({
      builder: DeviceDialog({}),
      autoCancel: true,
      backgroundColor: MusicStyle.CARD,
      cornerRadius: 24
    })
    this.dialogController.open();
    Logger.info(TAG, 'Device dialog open done')
  }
}
