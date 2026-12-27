import { AbilityConstant, ConfigurationConstant, UIAbility, Want } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
import Logger from '../common/Logger';
import GameBus from '../common/GameBus';
import { GameMessage } from '../common/Types';

const TAG: string = '[EntryAbility]';

export default class EntryAbility extends UIAbility {
  onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    this.context.getApplicationContext().setColorMode(ConfigurationConstant.ColorMode.COLOR_MODE_NOT_SET);
    Logger.info(TAG, `onCreate launchReason=${launchParam.launchReason}`);
    this.acceptWant(want);
  }

  onNewWant(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    Logger.info(TAG, `onNewWant launchReason=${launchParam.launchReason}`);
    this.acceptWant(want);
  }

  private acceptWant(want: Want): void {
    if (want.parameters === undefined) {
      return;
    }
    const game = want.parameters.game;
    if (game === undefined || game === null) {
      return;
    }
    GameBus.dispatch(game as GameMessage);
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/GameHome', (err) => {
      if (err.code) {
        Logger.error(TAG, `loadContent failed: ${JSON.stringify(err)}`);
        return;
      }
      Logger.info(TAG, 'GameHome loaded');
    });
  }
}
