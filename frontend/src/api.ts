import type {
  BallEvent,
  ChatMsg,
  LeaderboardEntry,
  MatchListItem,
  PredictionBucket,
  PredictionItem,
  Scorecard,
  User,
} from "./types";

const ENV_API_BASE = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");

export function getApiBase(): string {
  // If explicitly configured (production Vercel -> Render), use it.
  // Otherwise use relative path (works with Vite dev proxy and same-origin deployments).
  return ENV_API_BASE;
}

export function getWsBase(): string {
  const envWs = (import.meta.env.VITE_WS_BASE_URL || "").trim().replace(/\/+$/, "");
  if (envWs) return envWs;
  if (ENV_API_BASE) {
    return ENV_API_BASE.replace(/^http:/i, "ws:").replace(/^https:/i, "wss:");
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}`;
}

export class ApiError extends Error {
  status: number;
  data: Record<string, unknown>;

  constructor(status: number, message: string, data: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${getApiBase()}${path}`, {
    ...options,
    headers,
  });

  let data: Record<string, unknown> = {};
  try {
    data = (await res.json()) as Record<string, unknown>;
  } catch {
    data = {};
  }

  if (!res.ok) {
    const message =
      (typeof data.error === "string" && data.error) ||
      (typeof data.detail === "string" && data.detail) ||
      `Request failed (${res.status})`;
    throw new ApiError(res.status, message, data);
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),

  signup: (email: string, password: string, name: string) =>
    request<{ token: string; user: User }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),

  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  me: (token: string) => request<{ user: User }>("/api/auth/me", {}, token),

  logout: (token: string) =>
    request<{ status: string }>("/api/auth/logout", { method: "POST" }, token),

  listMatches: () => request<MatchListItem[]>("/api/matches"),

  getMatch: (matchId: string) =>
    request<{ id: string; slug: string; scorecard: Scorecard }>(`/api/matches/${matchId}`),

  getBalls: (matchId: string, since = 0) =>
    request<{ balls: BallEvent[] }>(`/api/matches/${matchId}/balls?since=${since}`),

  getPredictions: (matchId: string, token?: string | null) =>
    request<{
      match_id: string;
      current_innings: number;
      next_open_over: number | null;
      distribution: Record<PredictionBucket, number>;
      predictions: PredictionItem[];
    }>(`/api/matches/${matchId}/predictions`, {}, token),

  submitPrediction: (
    matchId: string,
    payload: { innings: number; over: number; bucket: PredictionBucket },
    token: string
  ) =>
    request<{ prediction: PredictionItem; distribution: Record<PredictionBucket, number> }>(
      `/api/matches/${matchId}/predictions`,
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),

  getLeaderboard: (matchId: string) =>
    request<{ match_id: string; leaderboard: LeaderboardEntry[] }>(
      `/api/matches/${matchId}/leaderboard`
    ),

  getChat: (matchId: string) =>
    request<{ messages: ChatMsg[] }>(`/api/matches/${matchId}/chat`),

  sendChat: (matchId: string, text: string, token: string) =>
    request<{ message: ChatMsg }>(
      `/api/matches/${matchId}/chat`,
      { method: "POST", body: JSON.stringify({ text }) },
      token
    ),

  askMatch: (matchId: string, question: string) =>
    request<{ answer: string; grounded: boolean }>(`/api/matches/${matchId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  simulate: (
    matchId: string,
    payload: { action: "step" | "over" | "reset" | "auto_toggle"; outcome?: string; enabled?: boolean },
    token: string
  ) =>
    request<{ status: string; scorecard: Scorecard; auto_simulate?: boolean }>(
      `/api/matches/${matchId}/simulate`,
      { method: "POST", body: JSON.stringify(payload) },
      token
    ),
};
