import { VirtualJoystick } from '../components/VirtualJoystick';
import { ButtonAction, buttonCommand, mapSticks } from '../teleop/controller';
import { TeleopClient } from '../teleop/TeleopClient';
import { FlightStatus, createInitialStatus } from '../teleop/TeleopProtocol';

/**
 * Stage 1 · 极简默认遥控界面（ArkTS）
 *
 * 只包含基础双摇杆、状态文字和四个基础按钮，方便你和 AI Agent 直接改成自己喜欢的风格。
 */
@Entry
@Component
struct Index {
  @State private status: FlightStatus = createInitialStatus();
  @State private serviceAlive: boolean = false;
  @State private logText: string = '等待连接板端飞控';

  private client: TeleopClient = new TeleopClient();
  private leftX: number = 0;
  private leftY: number = 0;
  private rightX: number = 0;
  private rightY: number = 0;

  aboutToAppear(): void {
    this.client.start((nextStatus: FlightStatus, alive: boolean) => {
      this.status = nextStatus;
      this.serviceAlive = alive;
      if (nextStatus.reason) {
        this.logText = nextStatus.reason;
      }
    });
  }

  aboutToDisappear(): void {
    this.client.stop();
  }

  onPageHide(): void {
    this.leftX = 0;
    this.leftY = 0;
    this.rightX = 0;
    this.rightY = 0;
    this.client.resetAxes();
  }

  private sendAxes(): void {
    this.client.setAxes(mapSticks(this.leftX, this.leftY, this.rightX, this.rightY));
  }

  private sendAction(action: ButtonAction): void {
    const cmd = buttonCommand(action);
    if (cmd !== null) {
      this.client.sendCommand(cmd);
    }
  }

  build() {
    Row({ space: 20 }) {
      VirtualJoystick({
        title: '升降 · 转向',
        topLabel: '上升',
        bottomLabel: '下降',
        leftLabel: '左转',
        rightLabel: '右转',
        onStickChange: (x: number, y: number) => {
          this.leftX = x;
          this.leftY = y;
          this.sendAxes();
        }
      })

      Column({ space: 12 }) {
        Text(this.serviceAlive ? (this.status.armed ? '已解锁' : '未解锁') : '服务离线')
          .fontSize(16)
          .fontWeight(FontWeight.Medium)
        Text(this.logText)
          .fontSize(13)
          .fontColor('#475569')
          .maxLines(2)
          .textAlign(TextAlign.Center)

        Button('连接飞控')
          .width(160)
          .onClick(() => {
            this.sendAction('connect');
          })
        Button('起飞')
          .width(160)
          .onClick(() => {
            this.sendAction('takeoff');
          })
        Button('降落')
          .width(160)
          .onClick(() => {
            this.sendAction('land');
          })
        Button('强制断开')
          .width(160)
          .onClick(() => {
            this.sendAction('disconnect');
          })
      }
      .width(200)
      .justifyContent(FlexAlign.Center)
      .alignItems(HorizontalAlign.Center)

      VirtualJoystick({
        title: '前后 · 左右',
        topLabel: '前进',
        bottomLabel: '后退',
        leftLabel: '左移',
        rightLabel: '右移',
        onStickChange: (x: number, y: number) => {
          this.rightX = x;
          this.rightY = y;
          this.sendAxes();
        }
      })
    }
    .width('100%')
    .height('100%')
    .justifyContent(FlexAlign.Center)
    .alignItems(VerticalAlign.Center)
  }
}
