import { distributedDeviceManager } from '@kit.DistributedServiceKit';
import { common } from '@kit.AbilityKit';
import Logger from '../common/Logger';
import { GameMessage } from '../common/Types';

const TAG: string = '[RemoteDeviceManager]';
const BUNDLE_NAME: string = 'com.demo.tictactoe';
const APP_NAME: string = 'TicTacToe';
const DISCOVERY_DURATION_MS: number = 60_000;

export class RemoteDeviceManager {
  private deviceManager: distributedDeviceManager.DeviceManager | undefined = undefined;
  private discoveredDevices: Map<string, distributedDeviceManager.DeviceBasicInfo> = new Map();
  private connectedDevices: Map<string, distributedDeviceManager.DeviceBasicInfo> = new Map();
  private deviceListListeners: Set<() => void> = new Set();
  private discoveryNoticeListeners: Set<(message: string) => void> = new Set();
  private discoveryTimer: number | undefined = undefined;
  private bindingDeviceId: string = '';

  isReady(): boolean {
    return this.deviceManager !== undefined;
  }

  private getDeviceManager(): distributedDeviceManager.DeviceManager {
    if (this.deviceManager === undefined) {
      throw new Error('设备服务尚未初始化，请先授权并搜索附近设备。');
    }
    return this.deviceManager;
  }

  initialize(): void {
    if (this.deviceManager !== undefined) {
      return;
    }
    this.deviceManager = distributedDeviceManager.createDeviceManager(BUNDLE_NAME);
    this.installDeviceCallbacks();
    this.refreshBoundList();
    Logger.info(TAG, 'DeviceManager initialized');
  }

  private installDeviceCallbacks(): void {
    const manager = this.getDeviceManager();
    manager.on('discoverSuccess', (data) => {
      if (this.deviceManager !== manager) {
        return;
      }
      const device = data.device;
      this.discoveredDevices.set(device.deviceId, device);
      this.notifyDeviceListChanged();
      Logger.info(TAG, `Discovered ${device.deviceName}`);
    });
    manager.on('discoverFailure', (data) => {
      if (this.deviceManager !== manager) {
        return;
      }
      Logger.error(TAG, `Discovery failed: ${data.reason}`);
      this.notifyDiscovery('设备发现失败，请重新搜索。');
    });
    manager.on('deviceStateChange', (data) => {
      if (this.deviceManager !== manager) {
        return;
      }
      switch (data.action) {
        case distributedDeviceManager.DeviceStateChange.AVAILABLE:
          this.connectedDevices.set(data.device.deviceId, data.device);
          break;
        case distributedDeviceManager.DeviceStateChange.UNAVAILABLE:
          this.connectedDevices.delete(data.device.deviceId);
          break;
        default:
          break;
      }
      this.notifyDeviceListChanged();
    });
    manager.on('serviceDie', () => {
      if (this.deviceManager !== manager) {
        return;
      }
      this.clearDiscoveryTimer();
      this.deviceManager = undefined;
      this.discoveredDevices.clear();
      this.connectedDevices.clear();
      this.notifyDeviceListChanged();
      this.notifyDiscovery('设备服务已断开，请重新授权并搜索。');
    });
  }

  addDeviceListListener(listener: () => void): void {
    this.deviceListListeners.add(listener);
  }

  removeDeviceListListener(listener: () => void): void {
    this.deviceListListeners.delete(listener);
  }

  addDiscoveryNoticeListener(listener: (message: string) => void): void {
    this.discoveryNoticeListeners.add(listener);
  }

  removeDiscoveryNoticeListener(listener: (message: string) => void): void {
    this.discoveryNoticeListeners.delete(listener);
  }

  private notifyDeviceListChanged(): void {
    this.deviceListListeners.forEach((listener: () => void) => listener());
  }

  private notifyDiscovery(message: string): void {
    this.discoveryNoticeListeners.forEach((listener: (text: string) => void) => listener(message));
  }

  private clearDiscoveryTimer(): void {
    if (this.discoveryTimer !== undefined) {
      clearTimeout(this.discoveryTimer);
      this.discoveryTimer = undefined;
    }
  }

  restartDiscover(): void {
    if (this.bindingDeviceId.length > 0) {
      throw new Error('正在绑定设备，请稍候。');
    }
    this.stopDiscover();
    const manager = this.getDeviceManager();
    this.discoveredDevices.clear();
    this.notifyDeviceListChanged();
    manager.startDiscovering({ 'discoverTargetType': 1 });
    this.discoveryTimer = setTimeout(() => {
      this.discoveryTimer = undefined;
      if (this.bindingDeviceId.length === 0) {
        try {
          this.getDeviceManager().stopDiscovering();
        } catch (err) {
          Logger.error(TAG, `Stop discovery after timeout failed: ${err}`);
        }
      }
    }, DISCOVERY_DURATION_MS);
    Logger.info(TAG, 'Discovery started');
  }

  stopDiscover(): void {
    this.clearDiscoveryTimer();
    if (this.deviceManager !== undefined) {
      try {
        this.deviceManager.stopDiscovering();
      } catch (err) {
        Logger.warn(TAG, `Stop discovery failed: ${err}`);
      }
    }
  }

  exportDeviceList(): Array<distributedDeviceManager.DeviceBasicInfo> {
    return Array.from(this.discoveredDevices.values()).filter((device) => !this.connectedDevices.has(device.deviceId));
  }

  exportBoundList(): Array<distributedDeviceManager.DeviceBasicInfo> {
    return Array.from(this.connectedDevices.values());
  }

  refreshBoundList(): void {
    const devices = this.getDeviceManager().getAvailableDeviceListSync();
    this.connectedDevices.clear();
    devices.forEach((device: distributedDeviceManager.DeviceBasicInfo) => {
      this.connectedDevices.set(device.deviceId, device);
      Logger.info(TAG, `Available: ${device.deviceName}`);
    });
    this.notifyDeviceListChanged();
  }

  async bindDevice(deviceId: string): Promise<void> {
    if (this.bindingDeviceId.length > 0) {
      throw new Error('正在绑定设备，请稍候。');
    }
    if (!this.discoveredDevices.has(deviceId)) {
      throw new Error('设备已不在发现列表中，请重新搜索。');
    }
    const manager = this.getDeviceManager();
    const bindParam = {
      bindLevel: 3,
      bindType: 1,
      targetPkgName: BUNDLE_NAME,
      appName: APP_NAME
    };
    this.bindingDeviceId = deviceId;
    Logger.info(TAG, `Binding ${deviceId}`);
    try {
      await new Promise<void>((resolve, reject) => {
        manager.bindTarget(deviceId, bindParam, (err, data) => {
          if (err) {
            reject(new Error(err.message || '设备绑定失败。'));
            return;
          }
          Logger.info(TAG, `Bound ${data.deviceId}`);
          resolve();
        });
      });
      this.refreshBoundList();
    } finally {
      this.bindingDeviceId = '';
    }
  }

  getLocalNetworkId(): string {
    return this.getDeviceManager().getLocalDeviceNetworkId();
  }

  getLocalDeviceName(): string {
    return this.getDeviceManager().getLocalDeviceName();
  }

  async sendGameMessage(context: common.UIAbilityContext, targetNetworkId: string,
    message: GameMessage): Promise<void> {
    if (targetNetworkId.length === 0) {
      throw new Error('目标设备没有可用的网络标识，请重新绑定。');
    }
    Logger.info(TAG, `Send ${message.kind} to ${targetNetworkId}`);
    await context.startAbility({
      bundleName: BUNDLE_NAME,
      abilityName: 'EntryAbility',
      deviceId: targetNetworkId,
      parameters: {
        game: message
      }
    });
    Logger.info(TAG, `Sent ${message.kind}`);
  }
}
