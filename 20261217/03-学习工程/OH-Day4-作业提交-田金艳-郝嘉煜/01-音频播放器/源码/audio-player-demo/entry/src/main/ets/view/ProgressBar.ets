import Util from '../common/Util';
import { MusicStyle } from '../common/MusicStyle';

@Component
export struct ProgressBar {
  @Link current: number;
  @Link total: number;
  onSeek: (value: number) => void = () => {};
  @State private dragging: boolean = false;
  @State private draggingValue: number = 0;

  private displayValue(): number {
    return this.dragging ? this.draggingValue : this.current;
  }

  build() {
    Column({ space: 0 }) {
      Slider({
        value: this.displayValue(),
        min: 0,
        max: this.total > 0 ? this.total : 1,
        step: 1000
      })
        .width('100%')
        .height(44)
        .blockColor(MusicStyle.TEXT_PRIMARY)
        .selectedColor(MusicStyle.TEXT_PRIMARY)
        .trackColor(MusicStyle.TRACK)
        .trackThickness(3)
        .enabled(this.total > 0)
        .accessibilityText('播放进度')
        .onChange((value: number, mode: SliderChangeMode) => {
          if (mode === SliderChangeMode.Begin || mode === SliderChangeMode.Moving) {
            this.dragging = true;
            this.draggingValue = value;
          } else if (mode === SliderChangeMode.End) {
            this.dragging = false;
            this.onSeek(value);
          } else if (mode === SliderChangeMode.Click) {
            this.dragging = false;
            this.onSeek(value);
          }
        })

      Row() {
        Text(Util.formatDuration(this.displayValue()))
          .fontSize(11)
          .fontColor(MusicStyle.TEXT_SECONDARY)
        Blank()
        Text(Util.formatDuration(this.total))
          .fontSize(11)
          .fontColor(MusicStyle.TEXT_SECONDARY)
      }
      .width('100%')
      .padding({ left: 2, right: 2 })
    }
    .width('100%')
  }
}
