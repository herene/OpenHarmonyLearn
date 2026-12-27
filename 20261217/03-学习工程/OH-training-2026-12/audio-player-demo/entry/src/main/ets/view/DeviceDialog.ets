import { distributedDeviceManager } from "@kit.DistributedServiceKit";
import Global from "../common/Global";
import Logger from "../common/Logger";
import { common } from "@kit.AbilityKit";
import { BusinessError } from "@kit.BasicServicesKit";
import { MusicStyle } from "../common/MusicStyle";

const TAG: string = 'DeviceDialog';
const MAX_VISIBLE_DEVICES: number = 3;
const DEVICE_ROW_HEIGHT: number = 56;
const DEVICE_LIST_HEIGHT: number = MAX_VISIBLE_DEVICES * DEVICE_ROW_HEIGHT;
const DEVICE_TAB_BAR_HEIGHT: number = 44;

@CustomDialog
export struct DeviceDialog {
  controller: CustomDialogController;
  @State deviceList: Array<distributedDeviceManager.DeviceBasicInfo> = [];
  @State boundList: Array<distributedDeviceManager.DeviceBasicInfo> = [];
  @State selectedDeviceId: string = '';
  @State binding: boolean = false;
  @State starting: boolean = false;
  @State unbindingDeviceId: string = '';
  @State activeTab: number = 0;

  private active: boolean = false;
  private deviceListListener: () => void = () => this.updateDeviceLists();

  aboutToAppear(): void {
    this.active = true;
    Global.RemoteDeviceManager.addDeviceListListener(this.deviceListListener);
    this.updateDeviceLists();
    try {
      Global.RemoteDeviceManager.refreshBoundList();
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `Refresh devices failed: [${error.code}] ${error.message}`);
      this.showMessage(`无法刷新设备列表：${error.message}`);
    }
  }

  aboutToDisappear(): void {
    this.active = false;
    Global.RemoteDeviceManager.removeDeviceListListener(this.deviceListListener);
  }

  private updateDeviceLists(): void {
    this.deviceList = Global.RemoteDeviceManager.exportDeviceList();
    this.boundList = Global.RemoteDeviceManager.exportBoundList();
    if (!this.deviceList.some((device) => device.deviceId === this.selectedDeviceId)) {
      this.selectedDeviceId = '';
    }
  }

  private selectDevice(deviceId: string): void {
    if (!this.binding && !this.starting && this.unbindingDeviceId.length === 0) {
      this.selectedDeviceId = deviceId;
      Logger.info(TAG, `Selected device: ${deviceId}`);
    }
  }

  private showMessage(message: string): void {
    this.getUIContext().getPromptAction().showToast({ message: message });
  }

  private isBusy(): boolean {
    return this.binding || this.starting || this.unbindingDeviceId.length > 0;
  }

  private async bindSelectedDevice(): Promise<void> {
    if (this.binding || this.starting || this.unbindingDeviceId.length > 0) {
      return;
    }
    if (this.selectedDeviceId.length === 0) {
      this.showMessage('请先选择要绑定的设备。');
      return;
    }
    this.binding = true;
    try {
      await Global.RemoteDeviceManager.bindDevice(this.selectedDeviceId);
      if (this.active) {
        this.showMessage('绑定成功，设备上线后会出现在下方列表。');
      }
    } catch (err) {
      const error = err as Error;
      const message = error.message || '系统未返回绑定失败原因。';
      Logger.error(TAG, `Bind device failed: ${message}`);
      if (this.active) {
        this.showMessage(`绑定失败：${message}`);
      }
    } finally {
      if (this.active) {
        this.binding = false;
      }
    }
  }

  private async startRemoteAbility(deviceId: string): Promise<void> {
    if (this.binding || this.starting || this.unbindingDeviceId.length > 0) {
      return;
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context === undefined) {
      this.showMessage('应用尚未就绪，请稍后重试。');
      return;
    }
    this.starting = true;
    try {
      await Global.RemoteDeviceManager.startRemoteAbility(context, Global.PlayerManager.exportRestoreInfo(), deviceId);
      if (this.active) {
        this.showMessage('已在远端设备启动应用。');
      }
    } catch (err) {
      const error = err as BusinessError;
      Logger.error(TAG, `Remote startup failed: [${error.code}] ${error.message}`);
      if (this.active) {
        this.showMessage(`无法启动远端应用：${error.message}`);
      }
    } finally {
      if (this.active) {
        this.starting = false;
      }
    }
  }

  private async unbindDevice(device: distributedDeviceManager.DeviceBasicInfo): Promise<void> {
    if (this.binding || this.starting || this.unbindingDeviceId.length > 0) {
      return;
    }
    this.unbindingDeviceId = device.deviceId;
    try {
      const result = await Global.RemoteDeviceManager.unbindDevice(device.deviceId);
      if (this.active) {
        this.showMessage(result.discoveryStarted ? `${device.deviceName} 已解绑，正在重新发现设备...` :
          `${device.deviceName} 已解绑，但无法重新开始发现：${result.discoveryError}`);
      }
    } catch (err) {
      const error = err as Error;
      const message = error.message || '系统未返回解绑失败原因。';
      Logger.error(TAG, `Unbind device failed: ${message}`);
      if (this.active) {
        this.showMessage(`无法确认解绑结果：${message}`);
      }
    } finally {
      if (this.active) {
        this.unbindingDeviceId = '';
        this.updateDeviceLists();
      }
    }
  }

  build() {
    Column({ space: 14 }) {
      Column({ space: 4 }) {
        Text('设备列表')
          .fontSize(22)
          .width('100%')
          .fontColor(MusicStyle.TEXT_PRIMARY)
          .textAlign(TextAlign.Start)
          .fontWeight(700)
        Text('选择设备进行绑定，或接续到已绑定设备')
          .fontSize(13)
          .width('100%')
          .fontColor(MusicStyle.TEXT_SECONDARY)
      }
      .width('100%')
      .alignItems(HorizontalAlign.Start)

      Tabs({ index: this.activeTab }) {
        TabContent() {
          if (this.deviceList.length === 0) {
            Column({ space: 6 }) {
              Text('未发现待绑定设备')
                .fontSize(14)
                .fontColor(MusicStyle.TEXT_SECONDARY)
              Text('请确保附近设备已开启协同功能')
                .fontSize(12)
                .fontColor(MusicStyle.TEXT_TERTIARY)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .justifyContent(FlexAlign.Center)
          } else {
            List() {
              ForEach(this.deviceList, (item: distributedDeviceManager.DeviceBasicInfo) => {
                ListItem() {
                  Row({ space: 8 }) {
                    Text(item.deviceName)
                      .fontSize(16)
                      .fontColor(MusicStyle.TEXT_PRIMARY)
                      .maxLines(1)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                      .layoutWeight(1)

                    Radio({ value: item.deviceId, group: 'deviceBindingGroup' })
                      .radioStyle({
                        checkedBackgroundColor: MusicStyle.ACCENT,
                        uncheckedBorderColor: MusicStyle.TEXT_TERTIARY
                      })
                      .width(24)
                      .height(24)
                      .margin(0)
                      .checked(item.deviceId === this.selectedDeviceId)
                      .onChange((checked: boolean) => {
                        if (checked) {
                          this.selectDevice(item.deviceId);
                        }
                      })
                  }
                  .width('100%')
                  .height(DEVICE_ROW_HEIGHT)
                  .padding({ left: 16, right: 12 })
                  .onClick(() => {
                    this.selectDevice(item.deviceId);
                  })
                }
                .height(DEVICE_ROW_HEIGHT)
              }, (item: distributedDeviceManager.DeviceBasicInfo) => item.deviceId)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .listDirection(Axis.Vertical)
            .scrollBar(BarState.Off)
            .scrollSnapAlign(ScrollSnapAlign.START)
            .edgeEffect(EdgeEffect.None)
            .clip(true)
            .divider({ strokeWidth: 0.5, color: MusicStyle.HAIRLINE, startMargin: 16, endMargin: 0 })
          }
        }
        .tabBar(SubTabBarStyle.of(`待绑定 (${this.deviceList.length})`)
          .labelStyle({
            font: { size: 13, weight: FontWeight.Medium },
            selectedColor: MusicStyle.TEXT_PRIMARY,
            unselectedColor: MusicStyle.TEXT_SECONDARY
          })
          .indicator({
            color: MusicStyle.ACCENT,
            height: 2,
            width: 22,
            borderRadius: 1
          }))

        TabContent() {
          if (this.boundList.length === 0) {
            Column({ space: 6 }) {
              Text('暂无可用的已绑定设备')
                .fontSize(14)
                .fontColor(MusicStyle.TEXT_SECONDARY)
              Text('绑定设备后即可在这里快速接续')
                .fontSize(12)
                .fontColor(MusicStyle.TEXT_TERTIARY)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .justifyContent(FlexAlign.Center)
          } else {
            List() {
              ForEach(this.boundList, (item: distributedDeviceManager.DeviceBasicInfo) => {
                ListItem() {
                  Row({ space: 8 }) {
                    Text(item.deviceName)
                      .fontSize(16)
                      .fontColor(MusicStyle.TEXT_PRIMARY)
                      .maxLines(1)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                      .layoutWeight(1)

                    Button('接续')
                      .type(ButtonType.Capsule)
                      .fontSize(14)
                      .fontWeight(500)
                      .fontColor('#000000')
                      .backgroundColor(MusicStyle.TEXT_PRIMARY)
                      .width(60)
                      .height(44)
                      .padding(0)
                      .enabled(!this.isBusy())
                      .opacity(this.isBusy() ? 0.35 : 1)
                      .onClick(() => {
                        this.startRemoteAbility(item.deviceId);
                      })

                    Button(this.unbindingDeviceId === item.deviceId ? '处理中...' : '解绑')
                      .type(ButtonType.Capsule)
                      .fontSize(14)
                      .fontColor(MusicStyle.ACCENT)
                      .backgroundColor('rgba(255,255,255,0.08)')
                      .width(92)
                      .height(44)
                      .padding(0)
                      .enabled(!this.isBusy())
                      .opacity(this.isBusy() ? 0.35 : 1)
                      .onClick(() => {
                        this.unbindDevice(item);
                      })
                  }
                  .width('100%')
                  .height(DEVICE_ROW_HEIGHT)
                  .padding({ left: 16, right: 8 })
                }
                .height(DEVICE_ROW_HEIGHT)
              }, (item: distributedDeviceManager.DeviceBasicInfo) => item.deviceId)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .listDirection(Axis.Vertical)
            .scrollBar(BarState.Off)
            .scrollSnapAlign(ScrollSnapAlign.START)
            .edgeEffect(EdgeEffect.None)
            .clip(true)
            .divider({ strokeWidth: 0.5, color: MusicStyle.HAIRLINE, startMargin: 16, endMargin: 0 })
          }
        }
        .tabBar(SubTabBarStyle.of(`已绑定 (${this.boundList.length})`)
          .labelStyle({
            font: { size: 13, weight: FontWeight.Medium },
            selectedColor: MusicStyle.TEXT_PRIMARY,
            unselectedColor: MusicStyle.TEXT_SECONDARY
          })
          .indicator({
            color: MusicStyle.ACCENT,
            height: 2,
            width: 22,
            borderRadius: 1
          }))
      }
      .barMode(BarMode.Fixed)
      .barHeight(DEVICE_TAB_BAR_HEIGHT)
      .barBackgroundColor(MusicStyle.CARD)
      .width('100%')
      // Only one tab is visible, with a viewport exactly three device rows high.
      .height(DEVICE_TAB_BAR_HEIGHT + DEVICE_LIST_HEIGHT)
      .scrollable(false)
      .animationDuration(0)
      .enabled(!this.isBusy())
      .onChange((index: number) => {
        this.activeTab = index;
      })

      if ((this.activeTab === 0 ? this.deviceList.length : this.boundList.length) > MAX_VISIBLE_DEVICES) {
        Text('上下滑动查看更多设备。')
          .fontSize(12)
          .fontColor(MusicStyle.TEXT_TERTIARY)
          .width('100%')
      }

      Row({ space: 12 }) {
        Blank()

        Button('取消')
          .height(44)
          .width(88)
          .fontSize(15)
          .fontColor(MusicStyle.TEXT_PRIMARY)
          .backgroundColor(MusicStyle.CONTROL_FILL)
          .borderRadius(22)
          .onClick(() => {
            this.controller.close();
          })

        if (this.activeTab === 0) {
          Button(this.binding ? '绑定中...' : '绑定')
            .height(44)
            .width(96)
            .fontSize(15)
            .fontWeight(600)
            .fontColor('#000000')
            .backgroundColor(MusicStyle.TEXT_PRIMARY)
            .borderRadius(22)
            .enabled(!this.isBusy() && this.selectedDeviceId.length > 0)
            .opacity(!this.isBusy() && this.selectedDeviceId.length > 0 ? 1 : 0.35)
            .onClick(() => {
              this.bindSelectedDevice();
            })
        }
      }
      .width('100%')
      .justifyContent(FlexAlign.End)
    }
    .width('90%')
    .constraintSize({ maxWidth: 440 })
    .padding({ left: 18, right: 18, top: 18, bottom: 18 })
    .backgroundColor(MusicStyle.CARD)
    .borderRadius(24)
    .border({ width: 0.5, color: MusicStyle.CARD_BORDER })
  }
}
