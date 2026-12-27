export interface PeerDevice {
  deviceId: string;
  deviceName: string;
  networkId: string;
}

export interface GameState {
  gameId: string;
  round: number;
  board: string;
  turn: string;
  moveCount: number;
  status: string;
  winner: string;
  winningLine: string;
  inviterName: string;
  inviterNetworkId: string;
  accepterName: string;
  accepterNetworkId: string;
  revision: number;
  updatedBy: string;
}

export interface WireMessage {
  protocol: string;
  kind: string;
  fromName: string;
  fromRole: string;
  fromNetworkId: string;
  toName: string;
  targetNetworkId: string;
  gameId: string;
  state: GameState | null;
  note: string;
}
