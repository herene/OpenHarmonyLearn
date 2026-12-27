import { distributedDeviceManager } from '@kit.DistributedServiceKit';

import Logger from '../common/Logger';
import { BUNDLE_NAME } from '../common/Constants';

const TAG: string = '[NearbyDeviceManager]';
const UNBIND_REFRESH_INTERVAL_MS: number = 500;
const UNBIND_REFRESH_ATTEMPTS: number = 20;
const DISCOVERY_DURATION_MS: number = 60_000;

enum DiscoveryState {
  IDLE,
  RUNNING,
  RECOVERY_REQUIRED
}

export interface UnbindResult {
  discoveryStarted: boolean;
  discoveryError?: string;
}

// Native authentication callbacks can use reason/errInfo instead of BusinessError.message.
interface DeviceBindingFailure {
  code?: number | string;
  reason?: number;
  errInfo?: string;
  message?: string;
}

export class NearbyDeviceManager {

  private deviceManager: distributedDeviceManager.DeviceManager | undefined = undefined;
  private discoveredDevices: Map<string, distributedDeviceManager.DeviceBasicInfo> = new Map();
  private connectedDevices: Map<string, distributedDeviceManager.DeviceBasicInfo> = new Map();
  private discoveryState: DiscoveryState = DiscoveryState.IDLE;
  private discoveryTimer: number | undefined = undefined;
  private discoveryGeneration: number = 0;
  private managerGeneration: number = 0;
  private discoveryExpiryPending: boolean = false;
  private bindingDeviceId: string = '';
  private rejectPendingBind: ((error: Error) => void) | undefined = undefined;
  private unbindingDeviceId: string = '';
  private deviceListListeners: Set<() => void> = new Set();
  private discoveryNoticeListeners: Set<(message: string) => void> = new Set();
  private discoveryDurationMs: number = DISCOVERY_DURATION_MS;

  constructor(discoveryDurationMs: number = DISCOVERY_DURATION_MS) {
    if (!Number.isFinite(discoveryDurationMs) || discoveryDurationMs <= 0) {
      throw new Error('Discovery duration must be a positive number.');
    }
    this.discoveryDurationMs = discoveryDurationMs;
  }

  // Call only after DISTRIBUTED_DATASYNC has been granted.
  initialize(): void {
    if (this.isReady()) {
      return;
    }
    try {
      this.deviceManager = distributedDeviceManager.createDeviceManager(BUNDLE_NAME);
      Logger.info(TAG, 'deviceManager created');
      this.setDeviceManagerCallback();
      this.refreshBoundList();
      this.discoveryState = DiscoveryState.IDLE;
      Logger.info(TAG, 'Device manager initialized');
    } catch (err) {
      // Release partially registered listeners so initialization can be retried.
      this.managerGeneration++;
      if (this.deviceManager !== undefined) {
        try {
          distributedDeviceManager.releaseDeviceManager(this.deviceManager);
          this.deviceManager = undefined;
        } catch (releaseError) {
          Logger.error(TAG, `Release device manager failed: ${releaseError}`);
        }
      }
      this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
      Logger.error(TAG, `Initialize device manager failed: ${err}`);
      throw new Error(this.formatBindingFailure(err as DeviceBindingFailure));
    }
  }

  isReady(): boolean {
    return this.deviceManager !== undefined;
  }

  private getDeviceManager(): distributedDeviceManager.DeviceManager {
    if (this.deviceManager === undefined) {
      throw new Error('Device discovery is not ready. Tap Discover devices first.');
    }
    return this.deviceManager;
  }

  addDeviceListListener(listener: () => void): void {
    this.deviceListListeners.add(listener);
  }

  removeDeviceListListener(listener: () => void): void {
    this.deviceListListeners.delete(listener);
  }

  private notifyDeviceListChanged(): void {
    this.deviceListListeners.forEach((listener) => listener());
  }

  addDiscoveryNoticeListener(listener: (message: string) => void): void {
    this.discoveryNoticeListeners.add(listener);
  }

  removeDiscoveryNoticeListener(listener: (message: string) => void): void {
    this.discoveryNoticeListeners.delete(listener);
  }

  private notifyDiscovery(message: string): void {
    this.discoveryNoticeListeners.forEach((listener) => listener(message));
  }

  private invalidateDiscovery(): void {
    if (this.discoveryTimer !== undefined) {
      clearTimeout(this.discoveryTimer);
      this.discoveryTimer = undefined;
    }
    this.discoveryGeneration++;
    this.discoveryExpiryPending = false;
  }

  private setDeviceManagerCallback(): void {
    const manager = this.getDeviceManager();
    const generation = this.managerGeneration;
    manager.on('deviceStateChange', (data) => {
      if (this.deviceManager !== manager || this.managerGeneration !== generation) {
        return;
      }
      let action: distributedDeviceManager.DeviceStateChange = data.action;
      switch (action) {
        case distributedDeviceManager.DeviceStateChange.UNAVAILABLE:
          Logger.info(TAG, `Device ${data.device.deviceName} offline`);
          this.connectedDevices.delete(data.device.deviceId);
          break;
        case distributedDeviceManager.DeviceStateChange.AVAILABLE:
          Logger.info(TAG, `Device ${data.device.deviceName} online`);
          this.connectedDevices.set(data.device.deviceId, data.device);
          break;
        default:
          // UNKNOWN can arrive after a successful bind/list refresh on this firmware.
          // Recheck current availability instead of deleting an already available peer.
          try {
            this.refreshBoundList();
            return;
          } catch (err) {
            Logger.error(TAG, `Refresh after device state ${action} failed: ${err}`);
            this.connectedDevices.delete(data.device.deviceId);
          }
          break;
      }
      this.notifyDeviceListChanged();
    });
    manager.on('serviceDie', (info) => {
      if (this.deviceManager !== manager || this.managerGeneration !== generation) {
        return;
      }
      Logger.error(TAG, `serviceDie: ${JSON.stringify(info)}`);
      this.invalidateDiscovery();
      this.managerGeneration++;
      this.deviceManager = undefined;
      this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
      this.discoveredDevices.clear();
      this.connectedDevices.clear();
      if (this.rejectPendingBind !== undefined) {
        this.rejectPendingBind(new Error('The device service disconnected during binding. Try again.'));
      }
      this.notifyDeviceListChanged();
      this.notifyDiscovery('设备服务暂时断开，请重新搜索附近设备。');
    });
  }

  private setDiscoveryCallbacks(manager: distributedDeviceManager.DeviceManager): void {
    const managerGeneration = this.managerGeneration;
    const generation = this.discoveryGeneration;
    manager.off('discoverSuccess');
    manager.off('discoverFailure');
    manager.on('discoverSuccess', (data) => {
      if (this.deviceManager !== manager || this.managerGeneration !== managerGeneration ||
        this.discoveryGeneration !== generation || this.discoveryState !== DiscoveryState.RUNNING) {
        return;
      }
      let dev: distributedDeviceManager.DeviceBasicInfo = data.device;
      if (!this.discoveredDevices.has(dev.deviceId)) {
        Logger.info(TAG, `New device: <${dev.deviceId}: ${dev.deviceName}>`);
      }
      this.discoveredDevices.set(dev.deviceId, dev);
      this.notifyDeviceListChanged();
    });
    manager.on('discoverFailure', (data) => {
      if (this.deviceManager !== manager || this.managerGeneration !== managerGeneration ||
        this.discoveryGeneration !== generation || this.discoveryState !== DiscoveryState.RUNNING) {
        return;
      }
      this.invalidateDiscovery();
      this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
      Logger.error(TAG, `discoverFailure data = ${JSON.stringify(data)}`);
      Logger.error(TAG, `Discovery failed, reason=${data.reason}`);
      this.notifyDiscovery('搜索失败，请靠近同伴后重新搜索。');
    });
  }

  private rebuildDeviceManager(): void {
    this.invalidateDiscovery();
    this.managerGeneration++;
    this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
    if (this.deviceManager !== undefined) {
      // Retain the handle if release fails, so the next attempt can retry cleanup.
      distributedDeviceManager.releaseDeviceManager(this.deviceManager);
      this.deviceManager = undefined;
    }
    this.initialize();
    Logger.info(TAG, 'Device manager rebuilt for discovery recovery');
  }

  restartDiscover(): void {
    this.ensureNoDeviceOperation();
    this.restartDiscoverySession();
  }

  private restartDiscoverySession(): void {
    // A local RUNNING flag cannot establish that the system subscription still exists.
    this.stopDiscoverySession();
    if (!this.isReady()) {
      this.initialize();
    }
    const manager = this.getDeviceManager();
    this.invalidateDiscovery();
    try {
      this.setDiscoveryCallbacks(manager);
      this.discoveredDevices.clear();
      this.notifyDeviceListChanged();
      this.discoveryState = DiscoveryState.RUNNING;
      manager.startDiscovering({ 'discoverTargetType': 1 });
      if (this.discoveryState !== DiscoveryState.RUNNING) {
        throw new Error('Device discovery failed to start. Try again.');
      }
      const generation = this.discoveryGeneration;
      this.discoveryTimer = setTimeout(() => {
        if (generation !== this.discoveryGeneration || this.discoveryState !== DiscoveryState.RUNNING) {
          return;
        }
        this.discoveryTimer = undefined;
        if (this.bindingDeviceId.length > 0 || this.unbindingDeviceId.length > 0) {
          this.discoveryExpiryPending = true;
          Logger.info(TAG, 'Discovery expiry deferred until the device operation finishes');
          return;
        }
        this.finishDiscoveryRound();
      }, this.discoveryDurationMs);
      Logger.info(TAG, `Device discovery started; durationMs=${this.discoveryDurationMs}`);
    } catch (e) {
      this.invalidateDiscovery();
      this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
      Logger.error(TAG, `Discover error: ${this.formatBindingFailure(e as DeviceBindingFailure)}`);
      throw new Error(this.formatBindingFailure(e as DeviceBindingFailure));
    }
  }

  stopDiscover(): void {
    this.ensureNoDeviceOperation();
    this.stopDiscoverySession();
  }

  private stopDiscoverySession(): void {
    this.invalidateDiscovery();
    if (this.discoveryState === DiscoveryState.RECOVERY_REQUIRED) {
      this.rebuildDeviceManager();
      return;
    }
    if (this.discoveryState === DiscoveryState.IDLE) {
      return;
    }
    try {
      this.getDeviceManager().stopDiscovering();
      this.discoveryState = DiscoveryState.IDLE;
      Logger.info(TAG, 'Device discovery stopped');
    } catch (e) {
      this.discoveryState = DiscoveryState.RECOVERY_REQUIRED;
      const error = e as DeviceBindingFailure;
      Logger.error(TAG, `Stop discover error: ${this.formatBindingFailure(error)}, codeType=${typeof error.code}`);
      // Native synchronous exceptions on this firmware use a string error code.
      if (error.code === 401 || error.code === '401') {
        // This firmware reports an expired subscription as 401. Do not assume success:
        // release the uncertain session and require successful initialization of a new one.
        this.rebuildDeviceManager();
        return;
      }
      throw new Error(this.formatBindingFailure(error));
    }
  }

  private finishDiscoveryRound(): void {
    try {
      this.stopDiscoverySession();
      this.notifyDiscovery('搜索结束，可以点击“搜索附近设备”再找一次。');
      Logger.info(TAG, 'Discovery round finished');
    } catch (err) {
      const message = this.formatBindingFailure(err as DeviceBindingFailure);
      Logger.error(TAG, `Finish discovery failed: ${message}`);
      this.notifyDiscovery('结束搜索时出了点问题，请重新搜索附近设备。');
    }
  }

  private finishDeferredDiscovery(): void {
    if (this.discoveryExpiryPending && this.bindingDeviceId.length === 0 && this.unbindingDeviceId.length === 0) {
      this.finishDiscoveryRound();
    }
  }

  exportDeviceList(): Array<distributedDeviceManager.DeviceBasicInfo> {
    return Array.from(this.discoveredDevices.values()).filter((device) => !this.connectedDevices.has(device.deviceId));
  }

  private formatBindingFailure(error: DeviceBindingFailure): string {
    const details: Array<string> = [];
    if (error.code !== undefined) {
      // In a native authentication callback, code is the auth status; zero alone is not success.
      details.push(`code=${error.code}`);
    }
    if (error.reason !== undefined) {
      details.push(`reason=${error.reason}`);
    }
    const description = error.errInfo || error.message || 'The system did not provide a binding failure description.';
    return details.length > 0 ? `${description} (${details.join(', ')})` : description;
  }

  private ensureNotUnbinding(): void {
    if (this.unbindingDeviceId.length > 0) {
      throw new Error('A device is being unbound. Wait for it to finish.');
    }
  }

  private ensureNoDeviceOperation(): void {
    this.ensureNotUnbinding();
    if (this.bindingDeviceId.length > 0) {
      throw new Error('A device is being bound. Wait for it to finish.');
    }
  }

  async bindDevice(deviceId: string): Promise<void> {
    this.ensureNoDeviceOperation();
    const manager = this.getDeviceManager();
    const generation = this.managerGeneration;
    if (!this.discoveredDevices.has(deviceId)) {
      throw new Error('The selected device is no longer available. Discover devices again.');
    }
    const bindParam: Record<string, Object> = {
      'bindLevel': 3,
      'bindType': 1,
      'targetPkgName': BUNDLE_NAME,
      'appName': 'TicTacToe'
    };
    const bindStartedAt = Date.now();
    this.bindingDeviceId = deviceId;
    Logger.info(TAG, `Trying to bind ${deviceId}, params=${JSON.stringify(bindParam)}`);
    try {
      await new Promise<void>((resolve, reject) => {
        this.rejectPendingBind = reject;
        manager.bindTarget(deviceId, bindParam, (err, data) => {
          if (this.deviceManager !== manager || this.managerGeneration !== generation) {
            reject(new Error('The device service changed during binding. Try again.'));
            return;
          }
          Logger.info(TAG, `Bind callback: deviceId=${deviceId}, elapsedMs=${Date.now() - bindStartedAt}, ` +
            `error=${JSON.stringify(err) ?? 'null'}, data=${JSON.stringify(data) ?? 'null'}`);
          if (err) {
            reject(err);
            return;
          }
          Logger.info(TAG, `Device bound: ${data.deviceId}`);
          resolve();
        });
      });
      try {
        this.refreshBoundList();
      } catch (err) {
        // Binding can finish before the device becomes AVAILABLE.
        Logger.error(TAG, `Refresh devices after binding failed: ${err}`);
      }
    } catch (err) {
      // Normalize both asynchronous authentication failures and synchronous API exceptions.
      const error = err as DeviceBindingFailure;
      const message = this.formatBindingFailure(error);
      Logger.error(TAG, `Bind device failed: deviceId=${deviceId}, elapsedMs=${Date.now() - bindStartedAt}, ` +
        `${message}, rawError=${JSON.stringify(error)}`);
      throw new Error(message);
    } finally {
      this.rejectPendingBind = undefined;
      this.bindingDeviceId = '';
      this.finishDeferredDiscovery();
    }
  }

  async unbindDevice(deviceId: string): Promise<UnbindResult> {
    this.ensureNoDeviceOperation();
    const manager = this.getDeviceManager();
    this.refreshBoundList();
    if (!this.connectedDevices.has(deviceId)) {
      throw new Error('The selected device is no longer available. Refresh the device list and try again.');
    }

    this.unbindingDeviceId = deviceId;
    try {
      Logger.info(TAG, `Requesting unbind: ${deviceId}`);
      manager.unbindTarget(deviceId);
      // A cached discovery result must not be presented as a fresh unbound device.
      this.discoveredDevices.delete(deviceId);

      // unbindTarget has no completion callback. Let the system's available list
      // confirm removal; do not optimistically remove a still-available device.
      for (let attempt = 0; attempt < UNBIND_REFRESH_ATTEMPTS; attempt++) {
        if (this.deviceManager !== manager) {
          throw new Error('The device service restarted during unbinding. Refresh the device list.');
        }
        this.refreshBoundList();
        if (!this.connectedDevices.has(deviceId)) {
          Logger.info(TAG, `Device no longer available after unbind: ${deviceId}`);
          try {
            // Unbinding is confirmed; a new round is useful even if the previous one ended.
            this.restartDiscoverySession();
            return { discoveryStarted: true };
          } catch (err) {
            const message = this.formatBindingFailure(err as DeviceBindingFailure);
            Logger.error(TAG, `Restart discovery after unbinding failed: ${message}`);
            return { discoveryStarted: false, discoveryError: message };
          }
        }
        if (attempt < UNBIND_REFRESH_ATTEMPTS - 1) {
          await new Promise<void>((resolve) => setTimeout(resolve, UNBIND_REFRESH_INTERVAL_MS));
        }
      }
      throw new Error('Unbind was requested, but the device is still available. Refresh the list before retrying.');
    } catch (err) {
      const error = err as DeviceBindingFailure;
      const message = this.formatBindingFailure(error);
      Logger.error(TAG, `Unbind device failed: deviceId=${deviceId}, ${message}`);
      throw new Error(message);
    } finally {
      this.unbindingDeviceId = '';
      this.finishDeferredDiscovery();
    }
  }

  refreshBoundList(): void {
    const devices = this.getDeviceManager().getAvailableDeviceListSync();
    this.connectedDevices.clear();
    devices.forEach((device) => {
      this.connectedDevices.set(device.deviceId, device);
      Logger.info(TAG, `Available device: ${device.deviceName}, NetworkID: ${device.networkId}`);
    });
    Logger.info(TAG, `Available device count: ${devices.length}`);
    this.notifyDeviceListChanged();
  }

  exportBoundList(): Array<distributedDeviceManager.DeviceBasicInfo> {
    return Array.from(this.connectedDevices.values());
  }

  exportLocalName(): string {
    try {
      return this.getDeviceManager().getLocalDeviceName();
    } catch (err) {
      Logger.error(TAG, `Read local device name failed: ${err}`);
      return '本机';
    }
  }

  exportLocalNetworkId(): string {
    try {
      return this.getDeviceManager().getLocalDeviceNetworkId();
    } catch (err) {
      Logger.error(TAG, `Read local network id failed: ${err}`);
      return '';
    }
  }
}
