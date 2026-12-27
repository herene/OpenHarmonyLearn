import http from '@ohos.net.http';
import { BusinessError } from '@ohos.base';

interface FlowerState {
  me: string;
  players: string[];
  holder: string;
  session: string;
  round: number;
}

@Entry
@Component
struct Index {
  @State address: string = 'http://192.168.122.11:8080';
  @State status: string = '正在连接...';
  @State me: string = '';
  @State holder: string = '';
  @State players: string[] = [];
  @State session: string = '';
  @State round: number = 0;
  @State connected: boolean = false;
  @State sending: boolean = false;
  @State lastError: string = '';

  private timer: number = -1;
  private inFlight: boolean = false;
  private active: boolean = true;

  aboutToAppear(): void {
    this.active = true;
    this.startPolling();
  }

  aboutToDisappear(): void {
    this.active = false;
    this.stopPolling();
  }

  private baseUrl(): string {
    let value = this.address.trim();
    if (value.endsWith('/')) {
      value = value.slice(0, -1);
    }
    return value;
  }

  private startPolling(): void {
    this.stopPolling();
    this.fetchState(false);
    this.timer = setInterval(() => {
      this.fetchState(false);
    }, 800);
  }

  private stopPolling(): void {
    if (this.timer >= 0) {
      clearInterval(this.timer);
      this.timer = -1;
    }
  }

  private fetchState(manual: boolean): void {
    if (!this.active || this.inFlight) {
      return;
    }
    const base = this.baseUrl();
    if (base.length === 0) {
      this.connected = false;
      this.status = '请输入服务地址';
      return;
    }
    this.inFlight = true;
    if (manual) {
      this.status = '正在获取状态...';
    }
    const client = http.createHttp();
    client.request(base + '/state', {
      method: http.RequestMethod.GET,
      header: { 'Content-Type': 'application/json' },
      expectDataType: http.HttpDataType.STRING,
      connectTimeout: 3000,
      readTimeout: 3000
    }, (err: BusinessError, data: http.HttpResponse) => {
      this.inFlight = false;
      client.destroy();
      if (!this.active) {
        return;
      }
      if (err) {
        this.connected = false;
        this.status = '连接中断';
        this.lastError = JSON.stringify(err);
        return;
      }
      if (data.responseCode !== 200) {
        this.connected = false;
        this.status = `请求失败 HTTP ${data.responseCode}`;
        this.lastError = data.result as string;
        return;
      }
      try {
        const parsed = JSON.parse(data.result as string) as FlowerState;
        this.me = parsed.me;
        this.players = parsed.players;
        this.holder = parsed.holder;
        this.session = parsed.session;
        this.round = parsed.round;
        this.connected = true;
        this.status = '已连接';
        this.lastError = '';
      } catch (e) {
        this.connected = false;
        this.status = '状态解析失败';
        this.lastError = JSON.stringify(e);
      }
    });
  }

  private passFlower(): void {
    if (!this.connected || this.sending || this.me.length === 0 || this.me !== this.holder) {
      return;
    }
    const base = this.baseUrl();
    this.sending = true;
    this.status = '正在传花...';
    const client = http.createHttp();
    client.request(base + '/pass', {
      method: http.RequestMethod.POST,
      header: { 'Content-Type': 'application/json' },
      extraData: JSON.stringify({ session: this.session, round: this.round }),
      expectDataType: http.HttpDataType.STRING,
      connectTimeout: 3000,
      readTimeout: 3000
    }, (err: BusinessError, data: http.HttpResponse) => {
      client.destroy();
      if (!this.active) {
        this.sending = false;
        return;
      }
      if (err) {
        this.sending = false;
        this.connected = false;
        this.status = '传花失败：连接中断';
        this.lastError = JSON.stringify(err);
        return;
      }
      this.sending = false;
      if (data.responseCode === 200) {
        this.status = '传花成功';
        this.fetchState(false);
      } else if (data.responseCode === 409) {
        this.status = '状态已更新，正在刷新';
        this.fetchState(false);
      } else if (data.responseCode === 403) {
        this.status = '本机不在玩家名单中';
        this.lastError = data.result as string;
      } else {
        this.status = `传花失败 HTTP ${data.responseCode}`;
        this.lastError = data.result as string;
      }
    });
  }

  private isHolder(): boolean {
    return this.connected && this.me.length > 0 && this.me === this.holder;
  }

  private phaseText(): string {
    if (!this.connected) {
      return '连接中断';
    }
    if (this.me.length === 0) {
      return '正在连接';
    }
    return this.me === this.holder ? '花在本机' : '等待接收';
  }

  private phaseHint(): string {
    if (!this.connected) {
      return '请检查服务地址后重试';
    }
    if (this.me.length === 0) {
      return '正在从服务端读取状态';
    }
    if (this.me === this.holder) {
      return '花朵在你手里，点一下传给下一位';
    }
    return '花朵在对方手里，请等待';
  }

  private buttonText(): string {
    if (!this.connected) {
      return '连接中断';
    }
    if (this.me.length === 0) {
      return '正在连接';
    }
    if (this.me !== this.holder) {
      return '等待接收';
    }
    return this.sending ? '发送中...' : '点击传花';
  }

  private canPass(): boolean {
    return this.connected && !this.sending &&
      this.me.length > 0 && this.me === this.holder;
  }

  build() {
    Stack() {
      Image($r('app.media.flower'))
        .width(78)
        .height(78)
        .opacity(0.12)
        .position({ x: 286, y: 52 })
        .rotate({ angle: 16 })
      Image($r('app.media.flower'))
        .width(88)
        .height(88)
        .opacity(0.10)
        .position({ x: -28, y: 570 })
        .rotate({ angle: -18 })

      Scroll() {
        Column({ space: 16 }) {
          Row({ space: 10 }) {
            Row({ space: 10 }) {
              Image($r('app.media.flower'))
                .width(40)
                .height(40)
                .objectFit(ImageFit.Contain)
              Column({ space: 2 }) {
                Text('击鼓传花')
                  .fontSize(26)
                  .fontWeight(FontWeight.Bold)
                  .fontColor('#422333')
                Text('把花开到下一台设备')
                  .fontSize(12)
                  .fontColor('#9B6D7E')
              }
              .alignItems(HorizontalAlign.Start)
            }
            .layoutWeight(1)

            Row({ space: 5 }) {
              Circle({ width: 8, height: 8 })
                .fill(this.connected ? '#3FB96B' : '#D6455D')
              Text(this.connected ? '在线' : '离线')
                .fontSize(12)
                .fontWeight(FontWeight.Medium)
                .fontColor(this.connected ? '#2F7D4E' : '#B23A48')
            }
            .padding({ left: 11, right: 11, top: 7, bottom: 7 })
            .backgroundColor('#CCFFFFFF')
            .borderRadius(18)
          }
          .width('100%')
          .alignItems(VerticalAlign.Center)

          Column({ space: 10 }) {
            Stack() {
              Circle({ width: 248, height: 248 })
                .fill('#80FFFFFF')
              Circle({ width: 214, height: 214 })
                .fill('#FFFFF7FA')
              Circle({ width: 188, height: 188 })
                .fill('#FFFFE6EF')
              Image($r('app.media.flower'))
                .width(176)
                .height(176)
                .objectFit(ImageFit.Contain)
                .opacity(this.connected ? 1 : 0.35)
                .scale({ x: this.isHolder() ? 1.08 : 1, y: this.isHolder() ? 1.08 : 1 })
                .animation({ duration: 300, curve: Curve.EaseOut })
            }
            .width(248)
            .height(248)

            Text(this.phaseText())
              .fontSize(30)
              .fontWeight(FontWeight.Bold)
              .fontColor(this.isHolder() ? '#C2185B' : '#4A2638')

            Text(this.phaseHint())
              .fontSize(14)
              .fontColor('#8F6374')
              .textAlign(TextAlign.Center)

            Text(`第 ${this.round} 轮`)
              .fontSize(13)
              .fontWeight(FontWeight.Medium)
              .fontColor('#A34463')
              .padding({ left: 16, right: 16, top: 6, bottom: 6 })
              .backgroundColor('#33F06292')
              .borderRadius(18)
          }
          .width('100%')
          .alignItems(HorizontalAlign.Center)
          .padding({ top: 2, bottom: 2 })

          Row({ space: 12 }) {
            Column({ space: 6 }) {
              Text('本机地址')
                .fontSize(12)
                .fontColor('#9B6D7E')
              Text(this.me.length > 0 ? this.me : '--')
                .fontSize(14)
                .fontWeight(FontWeight.Medium)
                .fontColor('#40222F')
                .maxLines(1)
            }
            .layoutWeight(1)
            .alignItems(HorizontalAlign.Start)
            .padding(15)
            .backgroundColor('#D9FFFFFF')
            .borderRadius(20)
            .shadow({ radius: 16, color: '#12B14B70', offsetX: 0, offsetY: 8 })

            Column({ space: 6 }) {
              Text('持花设备')
                .fontSize(12)
                .fontColor('#9B6D7E')
              Text(this.holder.length > 0 ? this.holder : '--')
                .fontSize(14)
                .fontWeight(FontWeight.Medium)
                .fontColor('#40222F')
                .maxLines(1)
            }
            .layoutWeight(1)
            .alignItems(HorizontalAlign.Start)
            .padding(15)
            .backgroundColor('#D9FFFFFF')
            .borderRadius(20)
            .shadow({ radius: 16, color: '#12B14B70', offsetX: 0, offsetY: 8 })
          }
          .width('100%')

          Column({ space: 8 }) {
            Row() {
              Text('玩家顺序')
                .fontSize(12)
                .fontColor('#9B6D7E')
              Blank()
              Text(`${this.players.length} 台`)
                .fontSize(12)
                .fontColor('#B37A8E')
            }
            .width('100%')
            Scroll() {
              Row() {
                Text(this.players.length > 0 ? this.players.join('  →  ') : '等待服务端返回')
                  .fontSize(14)
                  .fontColor('#4A2638')
                  .maxLines(1)
                  .lineHeight(20)
              }
            }
            .scrollable(ScrollDirection.Horizontal)
            .scrollBar(BarState.Off)
            .width('100%')
          }
          .width('100%')
          .padding(15)
          .backgroundColor('#D9FFFFFF')
          .borderRadius(20)
          .shadow({ radius: 16, color: '#12B14B70', offsetX: 0, offsetY: 8 })

          Button() {
            Row({ space: 10 }) {
              if (this.isHolder()) {
                Stack() {
                  Circle({ width: 32, height: 32 })
                    .fill('#FFFFFF')
                  Image($r('app.media.flower'))
                    .width(24)
                    .height(24)
                    .objectFit(ImageFit.Contain)
                }
                .width(32)
                .height(32)
              }
              Text(this.buttonText())
                .fontSize(21)
                .fontWeight(FontWeight.Medium)
                .fontColor(this.canPass() ? '#FFFFFF' : '#A2838F')
            }
            .justifyContent(FlexAlign.Center)
          }
          .width('100%')
          .height(62)
          .borderRadius(31)
          .backgroundColor(this.canPass() ? '#F06292' : '#F8D8E2')
          .shadow({
            radius: this.canPass() ? 18 : 0,
            color: this.canPass() ? '#55E3578B' : '#00000000',
            offsetX: 0,
            offsetY: this.canPass() ? 9 : 0
          })
          .enabled(this.canPass())
          .onClick(() => {
            this.passFlower();
          })

          Column({ space: 10 }) {
            Row() {
              Text('连接设置')
                .fontSize(12)
                .fontColor('#9B6D7E')
              Blank()
              Text('服务地址')
                .fontSize(11)
                .fontColor('#B37A8E')
            }
            .width('100%')
            Row({ space: 8 }) {
              TextInput({ text: this.address, placeholder: 'http://192.168.122.11:8080' })
                .fontSize(12)
                .fontColor('#40222F')
                .backgroundColor('#F7EDF1')
                .borderRadius(14)
                .height(42)
                .layoutWeight(1)
                .onChange((value: string) => {
                  this.address = value;
                })
              Button('GET /state')
                .fontSize(12)
                .height(42)
                .backgroundColor('#FFF0F5')
                .fontColor('#B23A59')
                .borderRadius(14)
                .onClick(() => {
                  this.fetchState(true);
                })
            }
            .width('100%')
            if (this.lastError.length > 0) {
              Text(this.lastError)
                .fontSize(10)
                .fontColor('#B71C1C')
                .width('100%')
                .maxLines(3)
                .textOverflow({ overflow: TextOverflow.Ellipsis })
            }
          }
          .width('100%')
          .padding(15)
          .backgroundColor('#B3FFFFFF')
          .borderRadius(22)
        }
        .width('100%')
        .padding({ left: 22, right: 22, top: 18, bottom: 28 })
      }
      .width('100%')
      .height('100%')
      .scrollBar(BarState.Off)
    }
    .width('100%')
    .height('100%')
    .linearGradient({
      angle: 155,
      colors: [['#FFF8F4', 0], ['#FFE6EE', 0.58], ['#FFF2E4', 1]]
    })
  }
}
