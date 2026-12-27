import { RenderingControlDemo } from '../components/RenderingControlDemo';

@Entry
@Component
struct HomePage {
  @State text: string = 'Hello World!';
  @State inputText: string = '';
  @State isBold: boolean = false;

  build() {
    Scroll() {
      Column({ space: 8 }) {
        Text(this.text)
          .fontSize(24)
          .fontWeight(this.isBold ? FontWeight.Bold : FontWeight.Normal)
          .maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis })
          .width('100%')
          .height(32)

        Row({ space: 8 }) {
          TextInput({ placeholder: '输入要显示的文字', text: this.inputText })
            .fontSize(16)
            .height(40)
            .layoutWeight(1)
            .onChange((value: string) => {
              this.inputText = value;
            })

          Button('更新文字')
            .fontSize(14)
            .width(88)
            .height(40)
            .onClick(() => {
              // 修改 @State 后，顶部的 Text 会自动更新。
              this.text = this.inputText.trim() || 'Hello World!';
            })
        }
        .width('100%')

        Row({ space: 8 }) {
          Text('文字加粗')
            .fontSize(14)

          Toggle({ type: ToggleType.Switch, isOn: this.isBold })
            .onChange((isOn: boolean) => {
              this.isBold = isOn;
            })
        }
        .height(40)

        Divider()

        RenderingControlDemo()
      }
      .width('100%')
      .alignItems(HorizontalAlign.Start)
      .padding({ top: 12, right: 16, bottom: 12, left: 16 })
    }
    .width('100%')
    .height('100%')
    .align(Alignment.TopStart)
  }
}
