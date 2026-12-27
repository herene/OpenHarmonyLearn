import Global from '../common/Global';
import Logger from '../common/Logger';
import { Song, PlayerState } from '../common/Types';
import { MusicStyle } from '../common/MusicStyle';

const TAG: string = '[SongList]';

@Component
export struct SongList {
  @StorageLink("playList") playList: Array<Song> = [];
  @Link selectedIndex: number;
  @Link favorites: Array<string>;
  @Prop playerState: PlayerState = PlayerState.IDLE;
  onToggleFavorite: (key: string) => void = () => {};

  private isFavorite(song: Song): boolean {
    return this.favorites.includes(song.filePath);
  }

  private currentTrackLabel(): string {
    if (this.playerState === PlayerState.PLAYING) {
      return '播放中';
    }
    if (this.playerState === PlayerState.PAUSED) {
      return '已暂停';
    }
    return '当前';
  }

  build() {
    Column({ space: 8 }) {
      Row() {
        Text('播放队列')
          .fontSize(20)
          .fontWeight(700)
          .fontColor(MusicStyle.TEXT_PRIMARY)
        Blank()
        Text(`已收藏 ${this.favorites.length}`)
          .fontSize(13)
          .fontColor(MusicStyle.TEXT_SECONDARY)
      }
      .width('100%')
      .padding({ left: 4, right: 4 })

      Column() {
        if (this.playList.length === 0) {
          Text('歌单准备中…')
            .fontSize(14)
            .fontColor(MusicStyle.TEXT_SECONDARY)
            .width('100%')
            .padding({ top: 28, bottom: 28 })
            .textAlign(TextAlign.Center)
        } else {
          ForEach(this.playList, (item: Song, index: number) => {
            Column() {
              Row() {
                Row({ space: 12 }) {
                  Image($r('app.media.fake_cover'))
                    .width(44)
                    .height(44)
                    .borderRadius(8)
                    .objectFit(ImageFit.Cover)

                  Column({ space: 2 }) {
                    Text(item.name)
                      .fontSize(16)
                      .fontWeight(index === this.selectedIndex ? 600 : 500)
                      .fontColor(index === this.selectedIndex ? MusicStyle.ACCENT : MusicStyle.TEXT_PRIMARY)
                      .maxLines(1)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                    Row({ space: 6 }) {
                      Text(item.artist)
                        .fontSize(12)
                        .fontColor(MusicStyle.TEXT_SECONDARY)
                        .maxLines(1)
                        .textOverflow({ overflow: TextOverflow.Ellipsis })
                        .layoutWeight(1)
                      if (index === this.selectedIndex) {
                        Text(this.currentTrackLabel())
                          .fontSize(11)
                          .fontColor(MusicStyle.ACCENT)
                          .maxLines(1)
                      }
                    }
                    .width('100%')
                    .alignItems(VerticalAlign.Center)
                  }
                  .layoutWeight(1)
                  .alignItems(HorizontalAlign.Start)
                }
                .layoutWeight(1)
                .height(64)
                .alignItems(VerticalAlign.Center)
                .onClick(() => this.onSelectedChange(index))

                Button() {
                  Text(this.isFavorite(item) ? '♥' : '♡')
                    .fontSize(22)
                    .fontColor(this.isFavorite(item) ? MusicStyle.ACCENT : MusicStyle.TEXT_SECONDARY)
                }
                .type(ButtonType.Circle)
                .width(44)
                .height(44)
                .backgroundColor(Color.Transparent)
                .padding(0)
                .margin({ left: 4 })
                .accessibilityText(this.isFavorite(item) ? `取消收藏 ${item.name}` : `收藏 ${item.name}`)
                .onClick(() => this.onToggleFavorite(item.filePath))
              }
              .width('100%')
              .padding({ left: 12, right: 8 })
              .alignItems(VerticalAlign.Center)

              if (index < this.playList.length - 1) {
                Divider()
                  .strokeWidth(0.5)
                  .color(MusicStyle.HAIRLINE)
                  .margin({ left: 68, right: 12 })
              }
            }
            .width('100%')
          }, (item: Song) => item.filePath)
        }
      }
      .width('100%')
      .backgroundColor(MusicStyle.CARD)
      .borderRadius(MusicStyle.CARD_RADIUS)
      .border({ width: 0.5, color: MusicStyle.CARD_BORDER })
    }
    .width('100%')
  }

  private onSelectedChange(newIndex: number): void {
    if (this.selectedIndex !== newIndex) {
      this.selectedIndex = newIndex;
      Logger.info(TAG, `Selected index changed to ${newIndex}`);
      Global.PlayerManager.playIndex(newIndex);
    }
  }
}
