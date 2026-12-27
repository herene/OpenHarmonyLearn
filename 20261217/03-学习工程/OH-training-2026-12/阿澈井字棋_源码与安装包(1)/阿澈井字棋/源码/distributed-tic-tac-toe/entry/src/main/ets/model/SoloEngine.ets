import { EMPTY_CELL, SYMBOL_O, SYMBOL_X } from '../common/Constants';
import { findWinningLine } from './GameEngine';

// Minimax with alpha-beta pruning keeps the computer opponent compact and deterministic.
// Scores prefer a quick win and delay an unavoidable loss.
function minimax(board: string, turn: string, ai: string, human: string, depth: number,
  alphaValue: number, betaValue: number): number {
  const aiWin: string = findWinningLine(board, ai);
  if (aiWin.length > 0) {
    return 10 - depth;
  }
  const humanWin: string = findWinningLine(board, human);
  if (humanWin.length > 0) {
    return depth - 10;
  }

  let hasEmpty: boolean = false;
  for (let i = 0; i < 9; i++) {
    if (board.charAt(i) === EMPTY_CELL) {
      hasEmpty = true;
      break;
    }
  }
  if (!hasEmpty) {
    return 0;
  }

  let alpha: number = alphaValue;
  let beta: number = betaValue;
  if (turn === ai) {
    let best: number = -1000;
    for (let i = 0; i < 9; i++) {
      if (board.charAt(i) !== EMPTY_CELL) {
        continue;
      }
      const nextBoard: string = board.substring(0, i) + ai + board.substring(i + 1);
      const score: number = minimax(nextBoard, human, ai, human, depth + 1, alpha, beta);
      if (score > best) {
        best = score;
      }
      if (best > alpha) {
        alpha = best;
      }
      if (alpha >= beta) {
        break;
      }
    }
    return best;
  }

  let best: number = 1000;
  for (let i = 0; i < 9; i++) {
    if (board.charAt(i) !== EMPTY_CELL) {
      continue;
    }
    const nextBoard: string = board.substring(0, i) + human + board.substring(i + 1);
    const score: number = minimax(nextBoard, ai, ai, human, depth + 1, alpha, beta);
    if (score < best) {
      best = score;
    }
    if (best < beta) {
      beta = best;
    }
    if (alpha >= beta) {
      break;
    }
  }
  return best;
}

// Returns the index the computer should play. Ties between equally good moves are varied
// so two games do not feel like the same script.
export function chooseComputerMove(board: string, ai: string = SYMBOL_O, human: string = SYMBOL_X): number {
  if (board.length !== 9) {
    return -1;
  }
  let bestScore: number = -1000;
  const bestMoves: Array<number> = [];
  for (let i = 0; i < 9; i++) {
    if (board.charAt(i) !== EMPTY_CELL) {
      continue;
    }
    const nextBoard: string = board.substring(0, i) + ai + board.substring(i + 1);
    const score: number = minimax(nextBoard, human, ai, human, 1, -10000, 10000);
    if (score > bestScore) {
      bestScore = score;
      bestMoves.length = 0;
      bestMoves.push(i);
    } else if (score === bestScore) {
      bestMoves.push(i);
    }
  }
  if (bestMoves.length === 0) {
    return -1;
  }
  const choice: number = Math.floor(Math.random() * bestMoves.length);
  return bestMoves[choice];
}
