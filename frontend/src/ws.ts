import { getWsBase } from "./api";
import type {
  BallEvent,
  ChatMsg,
  InningsSummary,
  LeaderboardEntry,
  PredictionBucket,
  Scorecard,
  WsStatus,
} from "./types";

export type WsInboundEvent =
  | { type: "ball"; seq: number; replay?: boolean; ball: BallEvent; scorecard: Scorecard }
  | { type: "snapshot"; seq: number; scorecard: Scorecard }
  | { type: "commentary"; seq: number; commentary: string; source: string }
  | { type: "chat"; message: ChatMsg }
  | {
      type: "prediction_update";
      innings?: number;
      over?: number;
      distribution?: Record<PredictionBucket, number>;
      settled?: Array<{
        id: number;
        user_id: number;
        innings: number;
        over: number;
        bucket: PredictionBucket;
        actual_runs: number;
        actual_bucket: string;
        points: number;
        outcome: "exact" | "near" | "miss";
      }>;
    }
  | { type: "leaderboard_update"; leaderboard: LeaderboardEntry[] }
  | { type: "innings_summary"; summary: InningsSummary }
  | { type: "match_reset"; seq: number; scorecard: Scorecard }
  | { type: "match_state"; auto_simulate: boolean; scorecard: Scorecard }
  | { type: "pong" };

export class MatchSocketClient {
  private matchId: string;
  private getLastSeq: () => number;
  private onEvent: (ev: WsInboundEvent) => void;
  private onStatus: (status: WsStatus) => void;

  private ws: WebSocket | null = null;
  private closedByClient = false;
  private retryAttempt = 0;
  private reconnectTimer: number | null = null;
  private pingTimer: number | null = null;

  constructor(
    matchId: string,
    getLastSeq: () => number,
    onEvent: (ev: WsInboundEvent) => void,
    onStatus: (status: WsStatus) => void
  ) {
    this.matchId = matchId;
    this.getLastSeq = getLastSeq;
    this.onEvent = onEvent;
    this.onStatus = onStatus;
  }

  public connect(): void {
    this.closedByClient = false;
    this.openSocket(this.retryAttempt > 0 ? "reconnecting" : "connecting");
  }

  public disconnect(): void {
    this.closedByClient = true;
    this.clearTimers();
    if (this.ws) {
      this.ws.close(1000, "client-close");
      this.ws = null;
    }
    this.onStatus("offline");
  }

  private clearTimers(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private openSocket(initialStatus: WsStatus): void {
    this.clearTimers();
    this.onStatus(initialStatus);

    const since = Math.max(0, this.getLastSeq());
    const url = `${getWsBase()}/ws?matchId=${encodeURIComponent(this.matchId)}&since=${since}`;
    const socket = new WebSocket(url);
    this.ws = socket;

    socket.onopen = () => {
      this.retryAttempt = 0;
      this.onStatus("connected");
      this.pingTimer = window.setInterval(() => {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 20000);
    };

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as WsInboundEvent;
        this.onEvent(data);
      } catch {
        // Ignore malformed frame
      }
    };

    socket.onerror = () => {
      // Handled by onclose retry
    };

    socket.onclose = () => {
      this.clearTimers();
      this.ws = null;
      if (this.closedByClient) {
        return;
      }
      this.retryAttempt += 1;
      const delay = Math.min(10000, 700 * Math.pow(1.6, Math.min(this.retryAttempt, 6)));
      this.onStatus("reconnecting");
      this.reconnectTimer = window.setTimeout(() => {
        this.openSocket("reconnecting");
      }, delay);
    };
  }
}
