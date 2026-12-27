export interface GameMessage {
  kind: string;
  gameId: string;
  senderNetworkId: string;
  senderName: string;
  board: string;
  round: number;
  turn: string;
  winner: string;
  winningLine: string;
}

export interface WinResult {
  winner: string;
  line: string;
}
