import { GameMessage } from './Types';

export default class GameBus {
  private static listener: ((message: GameMessage) => void) | undefined = undefined;
  private static pending: GameMessage | undefined = undefined;

  static subscribe(listener: (message: GameMessage) => void): void {
    GameBus.listener = listener;
    if (GameBus.pending !== undefined) {
      const pending = GameBus.pending;
      GameBus.pending = undefined;
      listener(pending);
    }
  }

  static unsubscribe(listener: (message: GameMessage) => void): void {
    if (GameBus.listener === listener) {
      GameBus.listener = undefined;
    }
  }

  static dispatch(message: GameMessage): void {
    if (GameBus.listener !== undefined) {
      GameBus.listener(message);
    } else {
      GameBus.pending = message;
    }
  }
}
