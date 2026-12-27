import { common } from '@kit.AbilityKit';

import { PlayerManager } from '../model/PlayerModel';
import { SessionManager } from '../model/SessionModel'
import { RemoteRestoreInfo } from '../common/Types';
import { RemoteDeviceManager } from '../model/RemoteDeviceModel';

const TAG: string = '[Global]'

export default class Global {
  static PlayerManager: PlayerManager;
  static SessionManager: SessionManager;
  static RemoteDeviceManager: RemoteDeviceManager;
  static RestoreInfo: RemoteRestoreInfo = new RemoteRestoreInfo();
  private static restoreInfoHandler: ((info: RemoteRestoreInfo) => void) | undefined = undefined;

  static InitializeManagers(context: common.Context) {
    Global.PlayerManager = new PlayerManager(context);
    Global.SessionManager = new SessionManager(context);
    Global.RemoteDeviceManager = new RemoteDeviceManager();
  }

  static setRestoreInfoHandler(handler: (info: RemoteRestoreInfo) => void): void {
    Global.restoreInfoHandler = handler;
  }

  static clearRestoreInfoHandler(handler: (info: RemoteRestoreInfo) => void): void {
    if (Global.restoreInfoHandler === handler) {
      Global.restoreInfoHandler = undefined;
    }
  }

  static receiveRestoreInfo(info: RemoteRestoreInfo): void {
    Global.RestoreInfo = info;
    Global.RestoreInfo.shouldContinue = true;
    if (Global.restoreInfoHandler !== undefined) {
      Global.restoreInfoHandler(Global.RestoreInfo);
    }
  }
}