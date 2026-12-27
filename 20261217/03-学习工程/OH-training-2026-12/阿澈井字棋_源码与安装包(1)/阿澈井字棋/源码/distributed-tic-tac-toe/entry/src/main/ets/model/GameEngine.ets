import { GameState } from '../common/GameTypes';
import {
  EMPTY_CELL,
  PROTOCOL,
  STATUS_FINISHED,
  STATUS_PLAYING,
  SYMBOL_O,
  SYMBOL_X,
  WINNER_DRAW
} from '../common/Constants';

const WIN_LINES: number[][] = [
  [0, 1, 2],
  [3, 4, 5],
  [6, 7, 8],
  [0, 3, 6],
  [1, 4, 7],
  [2, 5, 8],
  [0, 4, 8],
  [2, 4, 6]
];

export function emptyGame(): GameState {
  return {
    gameId: '',
    round: 1,
    board: '---------',
    turn: '',
    moveCount: 0,
    status: '',
    winner: '',
    winningLine: '',
    inviterName: '',
    inviterNetworkId: '',
    accepterName: '',
    accepterNetworkId: '',
    revision: 0,
    updatedBy: ''
  };
}

export function createInitialState(gameId: string, inviterName: string, inviterNetworkId: string,
  accepterName: string, accepterNetworkId: string): GameState {
  return {
    gameId: gameId,
    round: 1,
    board: '---------',
    turn: SYMBOL_X,
    moveCount: 0,
    status: STATUS_PLAYING,
    winner: '',
    winningLine: '',
    inviterName: inviterName,
    inviterNetworkId: inviterNetworkId,
    accepterName: accepterName,
    accepterNetworkId: accepterNetworkId,
    revision: 1,
    updatedBy: SYMBOL_X
  };
}

export function cloneState(state: GameState): GameState {
  return {
    gameId: state.gameId,
    round: state.round,
    board: state.board,
    turn: state.turn,
    moveCount: state.moveCount,
    status: state.status,
    winner: state.winner,
    winningLine: state.winningLine,
    inviterName: state.inviterName,
    inviterNetworkId: state.inviterNetworkId,
    accepterName: state.accepterName,
    accepterNetworkId: state.accepterNetworkId,
    revision: state.revision,
    updatedBy: state.updatedBy
  };
}

export function otherSymbol(symbol: string): string {
  return symbol === SYMBOL_X ? SYMBOL_O : SYMBOL_X;
}

export function findWinningLine(board: string, symbol: string): string {
  if (board.length !== 9) {
    return '';
  }
  for (let i = 0; i < WIN_LINES.length; i++) {
    const line: number[] = WIN_LINES[i];
    if (board.charAt(line[0]) === symbol && board.charAt(line[1]) === symbol &&
      board.charAt(line[2]) === symbol) {
      return `${line[0]},${line[1]},${line[2]}`;
    }
  }
  return '';
}

export function applyMove(state: GameState, index: number, actor: string): GameState | null {
  if (state.status !== STATUS_PLAYING || state.turn !== actor) {
    return null;
  }
  if (index < 0 || index > 8 || state.board.length !== 9 || state.board.charAt(index) !== EMPTY_CELL) {
    return null;
  }
  const nextBoard: string = state.board.substring(0, index) + actor + state.board.substring(index + 1);
  const nextCount: number = state.moveCount + 1;
  const winLine: string = findWinningLine(nextBoard, actor);
  let nextStatus: string = STATUS_PLAYING;
  let nextWinner: string = '';
  let nextTurn: string = otherSymbol(actor);
  if (winLine.length > 0) {
    nextStatus = STATUS_FINISHED;
    nextWinner = actor;
    nextTurn = '';
  } else if (nextCount >= 9) {
    nextStatus = STATUS_FINISHED;
    nextWinner = WINNER_DRAW;
    nextTurn = '';
  }
  return {
    gameId: state.gameId,
    round: state.round,
    board: nextBoard,
    turn: nextTurn,
    moveCount: nextCount,
    status: nextStatus,
    winner: nextWinner,
    winningLine: winLine,
    inviterName: state.inviterName,
    inviterNetworkId: state.inviterNetworkId,
    accepterName: state.accepterName,
    accepterNetworkId: state.accepterNetworkId,
    revision: state.revision + 1,
    updatedBy: actor
  };
}

export function createRematch(state: GameState, actor: string): GameState | null {
  if (state.status !== STATUS_FINISHED || actor !== SYMBOL_X) {
    return null;
  }
  return {
    gameId: state.gameId,
    round: state.round + 1,
    board: '---------',
    turn: SYMBOL_X,
    moveCount: 0,
    status: STATUS_PLAYING,
    winner: '',
    winningLine: '',
    inviterName: state.inviterName,
    inviterNetworkId: state.inviterNetworkId,
    accepterName: state.accepterName,
    accepterNetworkId: state.accepterNetworkId,
    revision: state.revision + 1,
    updatedBy: actor
  };
}

// Positive means incoming is newer, negative means current is newer.
export function compareStates(incoming: GameState, current: GameState): number {
  if (incoming.gameId !== current.gameId) {
    return 0;
  }
  if (incoming.round !== current.round) {
    return incoming.round > current.round ? 1 : -1;
  }
  if (incoming.revision !== current.revision) {
    return incoming.revision > current.revision ? 1 : -1;
  }
  if (incoming.moveCount !== current.moveCount) {
    return incoming.moveCount > current.moveCount ? 1 : -1;
  }
  return 0;
}

export function validBoard(board: string): boolean {
  if (board.length !== 9) {
    return false;
  }
  for (let i = 0; i < board.length; i++) {
    const ch: string = board.charAt(i);
    if (ch !== 'X' && ch !== 'O' && ch !== EMPTY_CELL) {
      return false;
    }
  }
  return true;
}

export function validState(state: GameState): boolean {
  if (typeof state.gameId !== 'string' || state.gameId.length === 0 || !validBoard(state.board)) {
    return false;
  }
  if (state.round < 1 || state.moveCount < 0 || state.moveCount > 9 || state.revision < 0) {
    return false;
  }
  if (state.status !== STATUS_PLAYING && state.status !== STATUS_FINISHED) {
    return false;
  }
  if (state.status === STATUS_PLAYING && state.turn !== SYMBOL_X && state.turn !== SYMBOL_O) {
    return false;
  }
  return true;
}

export function protocolName(): string {
  return PROTOCOL;
}
