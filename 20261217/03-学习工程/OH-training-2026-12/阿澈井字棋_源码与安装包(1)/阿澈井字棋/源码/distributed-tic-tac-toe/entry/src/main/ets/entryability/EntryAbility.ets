import { AbilityConstant, ConfigurationConstant, UIAbility, Want } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
import { GameBridge } from '../model/GameBridge';
import { WIRE_KEY } from '../common/Constants';
import Logger from '../common/Logger';

const TAG: string = '[EntryAbility]';

export default class EntryAbility extends UIAbility {
  onCreate(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    this.context.getApplicationContext().setColorMode(ConfigurationConstant.ColorMode.COLOR_MODE_LIGHT);
    Logger.info(TAG, 'onCreate');
    GameBridge.attach(this.context);
    this.consumeWant(want);
  }

  onNewWant(want: Want, launchParam: AbilityConstant.LaunchParam): void {
    Logger.info(TAG, 'onNewWant');
    GameBridge.attach(this.context);
    this.consumeWant(want);
  }

  private consumeWant(want: Want): void {
    if (want.parameters === undefined) {
      return;
    }
    const raw: Object | undefined = want.parameters[WIRE_KEY];
    if (typeof raw === 'string') {
      Logger.info(TAG, '远端棋局消息已送达');
      GameBridge.receive(raw as string);
    }
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        Logger.error(TAG, `loadContent failed: ${JSON.stringify(err)}`);
        return;
      }
      Logger.info(TAG, 'loadContent succeeded');
    });
  }
}
