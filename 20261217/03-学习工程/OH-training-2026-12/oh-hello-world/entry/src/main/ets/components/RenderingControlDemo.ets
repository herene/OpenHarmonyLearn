interface Song {
  id: number;
  name: string;
}

@Component
struct SongList {
  // 与父组件连接到同一个 AppStorage 属性，列表变化会同步到这里。
  @StorageLink('playList') playList: Song[] = [];

  build() {
    Column({ space: 4 }) {
      // 循环渲染：每首歌曲创建一个 Text，用稳定的 id 标识条目。
      ForEach(this.playList, (song: Song) => {
        Text(song.name)
          .fontSize(14)
          .maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis })
          .width('100%')
          .height(28)
      }, (song: Song) => song.id.toString())
    }
    .width('100%')
    .alignItems(HorizontalAlign.Start)
  }
}

@Component
export struct RenderingControlDemo {
  @State showPlaylist: boolean = true;
  @StorageLink('playList') playList: Song[] = [
    { id: 1, name: '示例歌曲 1' },
    { id: 2, name: '示例歌曲 2' },
    { id: 3, name: '示例歌曲 3' }
  ];

  private addSong(): void {
    const nextId = this.playList.reduce((maxId: number, song: Song) => {
      return Math.max(maxId, song.id);
    }, 0) + 1;
    // 给数组赋新值，更新父组件的数量和子组件中的歌曲列表。
    this.playList = [...this.playList, { id: nextId, name: `示例歌曲 ${nextId}` }];
  }

  build() {
    Column({ space: 8 }) {
      Row({ space: 8 }) {
        Text(`歌曲列表（${this.playList.length}）`)
          .fontSize(16)
          .fontWeight(FontWeight.Medium)
          .layoutWeight(1)

        Text('显示')
          .fontSize(14)

        Toggle({ type: ToggleType.Switch, isOn: this.showPlaylist })
          .onChange((isOn: boolean) => {
            this.showPlaylist = isOn;
          })
      }
      .width('100%')
      .height(40)

      Row({ space: 8 }) {
        Button('添加一首')
          .fontSize(14)
          .height(32)
          .layoutWeight(1)
          .onClick(() => {
            this.addSong();
          })

        Button('移除末首')
          .fontSize(14)
          .height(32)
          .layoutWeight(1)
          .enabled(this.playList.length > 0)
          .onClick(() => {
            this.playList = this.playList.slice(0, -1);
          })
      }
      .width('100%')

      // 条件渲染：根据状态创建不同组件，而不是只改变可见性。
      if (!this.showPlaylist) {
        Text('列表已隐藏，打开开关可再次显示。')
          .fontSize(14)
      } else if (this.playList.length === 0) {
        Text('暂无歌曲，点击“添加一首”添加。')
          .fontSize(14)
      } else {
        SongList()
      }
    }
    .width('100%')
    .alignItems(HorizontalAlign.Start)
  }
}
