import { AbilityConstant, ConfigurationConstant, UIAbility, Want } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
import Global from '../common/Global';
import Logger from '../common/Logger';
import { RemoteRestoreInfo } from '../common/Types';

const TAG: string = '[EntryAbility]';

export default class EntryAbility extends UIAbility {
  onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    this.context.getApplicationContext().setColorMode(ConfigurationConstant.ColorMode.COLOR_MODE_NOT_SET);
    Logger.info(TAG, 'Ability onCreate');
    this.tryToContinue(want, launchParam);
  }

  onNewWant(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    this.context.getApplicationContext().setColorMode(ConfigurationConstant.ColorMode.COLOR_MODE_NOT_SET);
    Logger.info(TAG, 'Ability onNewWant');
    this.tryToContinue(want, launchParam);
  }

  tryToContinue(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    Logger.info(TAG, 'Try to continue, launchReason: ' + launchParam.launchReason);
    if (want.parameters === undefined || want.parameters.restoreInfo === undefined) {
      return;
    }

    const rawRestoreInfo = want.parameters.restoreInfo;
    let restoreInfo: RemoteRestoreInfo;
    try {
      if (typeof rawRestoreInfo === 'string') {
        restoreInfo = JSON.parse(rawRestoreInfo) as RemoteRestoreInfo;
      } else {
        restoreInfo = rawRestoreInfo as RemoteRestoreInfo;
      }
    } catch (err) {
      Logger.error(TAG, 'Failed to parse restore info: ' + err);
      return;
    }

    if (typeof restoreInfo.playIndex !== 'number' || typeof restoreInfo.currentTime !== 'number') {
      Logger.error(TAG, 'Restore info is missing playIndex or currentTime');
      return;
    }

    Logger.info(TAG, `Received continue request: index=${restoreInfo.playIndex}, time=${restoreInfo.currentTime}`);
    Global.receiveRestoreInfo(restoreInfo);
  }

  onContinue(wantParam: Record<string, Object>): AbilityConstant.OnContinueResult | Promise<AbilityConstant.OnContinueResult> {
    wantParam['restoreInfo'] = Global.PlayerManager.exportRestoreInfo();
    return AbilityConstant.OnContinueResult.AGREE;
  }

  onDestroy(): void {
    Logger.info(TAG, 'Ability onDestroy');
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    Logger.info(TAG, 'Ability onWindowStageCreate');
    windowStage.loadContent('pages/PlayerHome', (err) => {
      if (err.code) {
        Logger.info(TAG, 'Failed to load the content. Cause: %{public}s', JSON.stringify(err) ?? '');
        return;
      }
      Logger.info(TAG, 'Succeeded in loading the content.');
    });
  }

  onWindowStageDestroy(): void {
    Logger.info(TAG, 'Ability onWindowStageDestroy');
  }

  onForeground(): void {
    Logger.info(TAG, 'Ability onForeground');
  }

  onBackground(): void {
    Logger.info(TAG, 'Ability onBackground');
  }
}
