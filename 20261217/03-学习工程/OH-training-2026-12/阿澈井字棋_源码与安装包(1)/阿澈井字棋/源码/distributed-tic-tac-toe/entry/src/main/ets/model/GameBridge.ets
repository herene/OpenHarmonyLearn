import { common, Want } from '@kit.AbilityKit';
import { ABILITY_NAME, BUNDLE_NAME, WIRE_KEY } from '../common/Constants';
import { WireMessage } from '../common/GameTypes';

export type WireListener = (raw: string) => void;

export class GameBridge {
  private static context: common.UIAbilityContext | undefined = undefined;
  private static listener: WireListener | undefined = undefined;
  private static pending: string[] = [];

  static attach(context: common.UIAbilityContext): void {
    GameBridge.context = context;
  }

  static receive(raw: string): void {
    if (GameBridge.listener !== undefined) {
      GameBridge.listener(raw);
    } else {
      GameBridge.pending.push(raw);
    }
  }

  static subscribe(listener: WireListener): void {
    GameBridge.listener = listener;
    if (GameBridge.pending.length > 0) {
      const queued: string[] = GameBridge.pending;
      GameBridge.pending = [];
      queued.forEach((raw: string) => {
        listener(raw);
      });
    }
  }

  static unsubscribe(): void {
    GameBridge.listener = undefined;
  }

  static async send(networkId: string, message: WireMessage): Promise<void> {
    if (GameBridge.context === undefined) {
      throw new Error('Ability context is not ready');
    }
    if (networkId.length === 0) {
      throw new Error('Peer network id is empty');
    }
    const want: Want = {
      bundleName: BUNDLE_NAME,
      abilityName: ABILITY_NAME,
      deviceId: networkId,
      parameters: {
        tttMessage: JSON.stringify(message)
      }
    };
    await GameBridge.context.startAbility(want);
  }

  static parameterKey(): string {
    return WIRE_KEY;
  }
}
