import Global from '../common/Global';
import { PlayerState, PlayMode } from '../common/Types';
import { MusicStyle } from '../common/MusicStyle';

@Component
export struct ControlBar {
  @Link playerState: PlayerState;
  @Link selectedIndex: number;
  @Link playMode: PlayMode;
  @Prop currentFavorite: boolean = false;
  onToggleFavorite: () => void = () => {};

  private modeLabel(): string {
    if (this.playMode === PlayMode.RANDOM) {
      return '随机播放';
    }
    if (this.playMode === PlayMode.SINGLE_LOOP) {
      return '单曲循环';
    }
    return '顺序播放';
  }

  private isPlaying(): boolean {
    return this.playerState === PlayerState.PLAYING;
  }

  private cyclePlayMode(): void {
    if (this.playMode === PlayMode.SEQUENTIAL) {
      this.playMode = PlayMode.SINGLE_LOOP;
    } else if (this.playMode === PlayMode.SINGLE_LOOP) {
      this.playMode = PlayMode.RANDOM;
    } else {
      this.playMode = PlayMode.SEQUENTIAL;
    }
    this.getUIContext().getPromptAction().showToast({ message: `播放模式：${this.modeLabel()}` });
  }

  private switchPlayState(): void {
    const currentState = Global.PlayerManager.state;
    if (currentState === PlayerState.PLAYING) {
      Global.PlayerManager.pause();
    } else if (currentState === PlayerState.PAUSED) {
      Global.PlayerManager.resume();
    } else if (currentState === PlayerState.IDLE || currentState === PlayerState.COMPLETED) {
      Global.PlayerManager.playIndex(this.selectedIndex);
    }
  }

  private playNextSong(): void {
    Global.PlayerManager.playNext(true);
  }

  @Builder
  modeButton() {
    Button(this.modeLabel())
      .type(ButtonType.Capsule)
      .width(84)
      .height(44)
      .fontSize(12)
      .fontWeight(500)
      .fontColor(MusicStyle.TEXT_PRIMARY)
      .backgroundColor('rgba(255,255,255,0.10)')
      .padding({ left: 8, right: 8 })
      .accessibilityText(`播放模式：${this.modeLabel()}`)
      .onClick(() => this.cyclePlayMode())
  }

  @Builder
  backButton() {
    Button() {
      Row({ space: 2 }) {
        Rect()
          .width(3)
          .height(18)
          .radius(1.5)
          .fill(MusicStyle.TEXT_PRIMARY)
        Polygon({ width: 15, height: 20 })
          .points([[14, 2], [14, 18], [2, 10]])
          .fill(MusicStyle.TEXT_PRIMARY)
      }
    }
    .type(ButtonType.Circle)
    .width(44)
    .height(44)
    .backgroundColor(Color.Transparent)
    .padding(0)
    .accessibilityText('回到开头')
    .onClick(() => Global.PlayerManager.seek(0))
  }

  @Builder
  playButton() {
    Button() {
      Stack() {
        if (this.isPlaying()) {
          Row({ space: 6 }) {
            Rect()
              .width(6)
              .height(20)
              .radius(2)
              .fill('#000000')
            Rect()
              .width(6)
              .height(20)
              .radius(2)
              .fill('#000000')
          }
        } else {
          Polygon({ width: 22, height: 24 })
            .points([[5, 2], [5, 22], [20, 12]])
            .fill('#000000')
            .margin({ left: 3 })
        }
      }
      .width(56)
      .height(56)
    }
    .type(ButtonType.Circle)
    .width(56)
    .height(56)
    .backgroundColor(MusicStyle.TEXT_PRIMARY)
    .padding(0)
    .shadow({ radius: 16, color: 0x4D000000, offsetY: 6 })
    .accessibilityText(this.isPlaying() ? '暂停' : '播放')
    .onClick(() => this.switchPlayState())
  }

  @Builder
  nextButton() {
    Button() {
      Row({ space: 2 }) {
        Polygon({ width: 15, height: 20 })
          .points([[1, 2], [1, 18], [13, 10]])
          .fill(MusicStyle.TEXT_PRIMARY)
        Rect()
          .width(3)
          .height(18)
          .radius(1.5)
          .fill(MusicStyle.TEXT_PRIMARY)
      }
    }
    .type(ButtonType.Circle)
    .width(44)
    .height(44)
    .backgroundColor(Color.Transparent)
    .padding(0)
    .accessibilityText('下一首')
    .onClick(() => this.playNextSong())
  }

  @Builder
  favoriteButton() {
    Button() {
      Text(this.currentFavorite ? '♥' : '♡')
        .fontSize(22)
        .fontColor(this.currentFavorite ? MusicStyle.ACCENT : MusicStyle.TEXT_PRIMARY)
    }
    .type(ButtonType.Circle)
    .width(44)
    .height(44)
    .backgroundColor(Color.Transparent)
    .padding(0)
    .accessibilityText(this.currentFavorite ? '取消收藏' : '收藏')
    .onClick(() => this.onToggleFavorite())
  }

  build() {
    Row() {
      Row({ space: 4 }) {
        this.modeButton()
        this.backButton()
      }
      .width(136)
      .alignItems(VerticalAlign.Center)

      this.playButton()

      Row({ space: 4 }) {
        this.nextButton()
        this.favoriteButton()
      }
      .width(136)
      .justifyContent(FlexAlign.End)
      .alignItems(VerticalAlign.Center)
    }
    .width('100%')
    .justifyContent(FlexAlign.SpaceBetween)
    .alignItems(VerticalAlign.Center)
  }
}
