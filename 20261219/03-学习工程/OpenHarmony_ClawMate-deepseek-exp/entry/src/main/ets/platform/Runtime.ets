import { common } from '@kit.AbilityKit';
import { backgroundTaskManager } from '@kit.BackgroundTasksKit';
import { RunScope } from '../core/RunScope';
import { BusinessError } from '@kit.BasicServicesKit';

export class Runtime {
  static context: common.UIAbilityContext;
  private static active: RunScope | null = null;
  private static delayId: number = -1;
  private static expiryTimer: number = -1;
  private static report: ((line: string) => void) | null = null;
  static begin(scope: RunScope, report?: (line: string) => void): void {
    Runtime.active = scope;
    Runtime.report = report || null;
  }
  static stop(): void { if (Runtime.active !== null) { Runtime.active.stop(); } }
  static foreground(): void {
    Runtime.releaseDelay();
  }
  static onBackground(): void {
    if (Runtime.active === null) { return; }
    // 重复切后台时先归还上一次的短时任务，避免只留下新 requestId 而漏掉旧申请。
    Runtime.releaseDelay();
    try {
      let delay = backgroundTaskManager.requestSuspendDelay('完成当前用户发起的短时任务', (): void => {
        Runtime.expire(delay.requestId, '系统后台额度到期，请返回 App 后重新发起任务。');
      });
      Runtime.delayId = delay.requestId;
      if (Runtime.report !== null) { Runtime.report('已获准短时后台运行：' + delay.actualDelayTime + ' ms'); }
      let milliseconds = Math.max(0, delay.actualDelayTime - 1000);
      Runtime.active.limit(milliseconds);
      Runtime.expiryTimer = setTimeout((): void => {
        Runtime.expire(Runtime.delayId, '后台运行额度到期。');
      }, milliseconds);
      try {
        backgroundTaskManager.getRemainingDelayTime(delay.requestId).then((remaining: number): void => {
          if (Runtime.active !== null && Runtime.report !== null) {
            Runtime.report('本次短时后台剩余额度：' + remaining + ' ms');
          }
        }).catch((): void => { /* 诊断失败不改变业务结果。 */ });
      } catch (e) { /* 低版本或测试替身可能没有诊断接口。 */ }
    } catch (e) {
      let error = e as BusinessError;
      if (Runtime.report !== null) { Runtime.report('短时后台申请失败，code=' + error.code + '，message=' + error.message); }
      Runtime.active.stop('suspended', '系统未授予短时后台运行额度，任务已暂停。');
    }
  }
  static finish(scope?: RunScope): void {
    if (scope !== undefined && Runtime.active !== scope) { return; }
    Runtime.active = null; Runtime.releaseDelay(); Runtime.report = null;
  }
  private static releaseDelay(): void {
    clearTimeout(Runtime.expiryTimer);
    if (Runtime.delayId >= 0) {
      try { backgroundTaskManager.cancelSuspendDelay(Runtime.delayId); } catch (e) { /* 可能已到期。 */ }
      Runtime.delayId = -1;
    }
  }
  private static expire(requestId: number, message: string): void {
    if (requestId < 0 || requestId !== Runtime.delayId) { return; }
    Runtime.delayId = -1;
    clearTimeout(Runtime.expiryTimer);
    Runtime.expiryTimer = -1;
    try { backgroundTaskManager.cancelSuspendDelay(requestId); } catch (e) { /* 可能已由系统回收。 */ }
    if (Runtime.active !== null) { Runtime.active.stop('suspended', message); }
  }
}
