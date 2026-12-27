import UIAbility from '@ohos.app.ability.UIAbility';
import window from '@ohos.window';
import hilog from '@ohos.hilog';

export default class EntryAbility extends UIAbility {
  onWindowStageCreate(windowStage: window.WindowStage): void {
    windowStage.loadContent('pages/Index', (err) => {
      if (err.code) {
        hilog.error(0x0001, 'MyFlower', 'LOAD_FAILED %{public}s', JSON.stringify(err));
      } else {
        hilog.info(0x0001, 'MyFlower', 'PAGE_READY');
      }
    });
    windowStage.getMainWindow().then((win: window.Window) => {
      win.setWindowKeepScreenOn(true);
    });
  }
}
