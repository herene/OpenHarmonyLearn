import { distributedDeviceManager } from '@kit.DistributedServiceKit';
import Global from '../common/Global';
import Logger from '../common/Logger';

const TAG: string = '[DeviceDialog]';
const MAX_VISIBLE_DEVICES: number = 3;
const DEVICE_ROW_HEIGHT: number = 56;
const DEVICE_LIST_HEIGHT: number = MAX_VISIBLE_DEVICES * DEVICE_ROW_HEIGHT;
const DEVICE_TAB_BAR_HEIGHT: number = 44;

@CustomDialog
export struct DeviceDialog {
  controller: CustomDialogController;
  onInvite: (device: distributedDeviceManager.DeviceBasicInfo) => void = () => {};
  @State deviceList: Array<distributedDeviceManager.DeviceBasicInfo> = [];
  @State boundList: Array<distributedDeviceManager.DeviceBasicInfo> = [];
  @State selectedDeviceId: string = '';
  @State binding: boolean = false;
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
      Logger.error(TAG, `Refresh devices failed: ${err}`);
    }
  }

  aboutToDisappear(): void {
    this.active = false;
    Global.RemoteDeviceManager.removeDeviceListListener(this.deviceListListener);
  }

  private updateDeviceLists(): void {
    if (!this.active) {
      return;
    }
    this.deviceList = Global.RemoteDeviceManager.exportDeviceList();
    this.boundList = Global.RemoteDeviceManager.exportBoundList();
    if (!this.deviceList.some((device: distributedDeviceManager.DeviceBasicInfo) =>
      device.deviceId === this.selectedDeviceId)) {
      this.selectedDeviceId = '';
    }
  }

  private showMessage(message: string): void {
    this.getUIContext().getPromptAction().showToast({ message: message });
  }

  private async bindSelectedDevice(): Promise<void> {
    if (this.binding) {
      return;
    }
    if (this.selectedDeviceId.length === 0) {
      this.showMessage('请先选择一台设备');
      return;
    }
    this.binding = true;
    try {
      await Global.RemoteDeviceManager.bindDevice(this.selectedDeviceId);
      if (this.active) {
        this.showMessage('绑定成功，切换到“已绑定”即可邀请');
      }
    } catch (err) {
      const error = err as Error;
      Logger.error(TAG, `Bind failed: ${error.message}`);
      if (this.active) {
        this.showMessage(`绑定失败：${error.message}`);
      }
    } finally {
      if (this.active) {
        this.binding = false;
      }
    }
  }

  private invite(device: distributedDeviceManager.DeviceBasicInfo): void {
    this.onInvite(device);
    this.controller.close();
  }

  build() {
    Column({ space: 12 }) {
      Text('设备列表')
        .fontSize(22)
        .width('100%')
        .fontColor('#1F2937')
        .textAlign(TextAlign.Start)
        .fontWeight(700)

      Text('两台设备连接同一 Wi-Fi、开启蓝牙并打开本应用后，先绑定再邀请。')
        .fontSize(12)
        .fontColor('#6B7280')
        .width('100%')

      Tabs({ index: this.activeTab }) {
        TabContent() {
          if (this.deviceList.length === 0) {
            Text('暂未发现可绑定的设备')
              .fontSize(14)
              .fontColor('#6B7280')
              .width('100%')
              .height(DEVICE_LIST_HEIGHT)
              .textAlign(TextAlign.Center)
          } else {
            List() {
              ForEach(this.deviceList, (item: distributedDeviceManager.DeviceBasicInfo) => {
                ListItem() {
                  Row({ space: 8 }) {
                    Text(item.deviceName)
                      .fontSize(16)
                      .fontColor('#1F2937')
                      .maxLines(1)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                      .layoutWeight(1)

                    Radio({ value: item.deviceId, group: 'deviceBindingGroup' })
                      .radioStyle({ checkedBackgroundColor: '#2F6B4F' })
                      .width(24)
                      .height(24)
                      .margin(0)
                      .checked(item.deviceId === this.selectedDeviceId)
                      .onChange((checked: boolean) => {
                        if (checked) {
                          this.selectedDeviceId = item.deviceId;
                        }
                      })
                  }
                  .width('100%')
                  .height(DEVICE_ROW_HEIGHT)
                  .padding({ left: 4, right: 12 })
                  .onClick(() => {
                    this.selectedDeviceId = item.deviceId;
                  })
                }
                .height(DEVICE_ROW_HEIGHT)
              }, (item: distributedDeviceManager.DeviceBasicInfo) => item.deviceId)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .scrollBar(BarState.Auto)
          }
        }
        .tabBar(`待绑定 (${this.deviceList.length})`)

        TabContent() {
          if (this.boundList.length === 0) {
            Text('暂无已绑定的可用设备')
              .fontSize(14)
              .fontColor('#6B7280')
              .width('100%')
              .height(DEVICE_LIST_HEIGHT)
              .textAlign(TextAlign.Center)
          } else {
            List() {
              ForEach(this.boundList, (item: distributedDeviceManager.DeviceBasicInfo) => {
                ListItem() {
                  Row({ space: 8 }) {
                    Text(item.deviceName)
                      .fontSize(16)
                      .fontColor('#1F2937')
                      .maxLines(1)
                      .textOverflow({ overflow: TextOverflow.Ellipsis })
                      .layoutWeight(1)

                    Button('邀请')
                      .fontSize(14)
                      .width(72)
                      .height(32)
                      .padding({ left: 8, right: 8 })
                      .backgroundColor('#2F6B4F')
                      .fontColor('#FFFFFF')
                      .enabled(!this.binding)
                      .onClick(() => {
                        this.invite(item);
                      })
                  }
                  .width('100%')
                  .height(DEVICE_ROW_HEIGHT)
                  .padding({ left: 4, right: 12 })
                }
                .height(DEVICE_ROW_HEIGHT)
              }, (item: distributedDeviceManager.DeviceBasicInfo) => item.deviceId)
            }
            .width('100%')
            .height(DEVICE_LIST_HEIGHT)
            .scrollBar(BarState.Auto)
          }
        }
        .tabBar(`已绑定 (${this.boundList.length})`)
      }
      .barMode(BarMode.Fixed)
      .barHeight(DEVICE_TAB_BAR_HEIGHT)
      .width('100%')
      .height(DEVICE_TAB_BAR_HEIGHT + DEVICE_LIST_HEIGHT)
      .scrollable(false)
      .animationDuration(0)
      .onChange((index: number) => {
        this.activeTab = index;
        this.updateDeviceLists();
      })

      Row({ space: 12 }) {
        Button('关闭')
          .height(36)
          .backgroundColor('#E5E7EB')
          .fontColor('#374151')
          .onClick(() => {
            this.controller.close();
          })

        if (this.activeTab === 0) {
          Button(this.binding ? '绑定中...' : '绑定所选设备')
            .height(36)
            .backgroundColor('#2F6B4F')
            .fontColor('#FFFFFF')
            .enabled(!this.binding && this.selectedDeviceId.length > 0)
            .onClick(() => {
              this.bindSelectedDevice();
            })
        }
      }
      .width('100%')
      .justifyContent(FlexAlign.End)
    }
    .width('92%')
    .constraintSize({ maxWidth: 460 })
    .padding(18)
    .backgroundColor('#FFFFFF')
    .border({ color: '#FFFFFF', radius: 22 })
  }
}
