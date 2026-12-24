import type {
  AskResponse,
  AuthResponse,
  BallEvent,
  ChatMessage,
  InningsSummaryData,
  LeaderboardResponse,
  MatchDetail,
  MatchSummary,
  Prediction,
  PredictionBucket,
  User,
} from "@/types/cricket";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export const WS_BASE =
  process.env.NEXT_PUBLIC_WS_URL?.replace(/\/$/, "") ||
  API_BASE.replace(/^http/, "ws");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.detail) message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore json parse errors
    }
    throw new ApiError(message, resp.status);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),

  signup: (email: string, password: string, name: string) =>
    request<AuthResponse>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),

  login: (email: string, password: string) =>
    request<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  me: (token: string) => request<User>("/api/auth/me", {}, token),

  listMatches: () => request<MatchSummary[]>("/api/matches"),

  getMatch: (matchId: string) => request<MatchDetail>(`/api/matches/${encodeURIComponent(matchId)}`),

  getBalls: (matchId: string, since = 0) =>
    request<{ balls: BallEvent[] }>(`/api/matches/${encodeURIComponent(matchId)}/balls?since=${since}`),

  getSummaries: (matchId: string) =>
    request<InningsSummaryData[]>(`/api/matches/${encodeURIComponent(matchId)}/summary`),

  simulate: (matchId: string, token: string, count = 1) =>
    request<{ match_id: string; count: number; balls: BallEvent[] }>(
      `/api/matches/${encodeURIComponent(matchId)}/simulate`,
      { method: "POST", body: JSON.stringify({ count }) },
      token
    ),

  submitPrediction: (
    matchId: string,
    token: string,
    innings: number,
    over: number,
    bucket: PredictionBucket
  ) =>
    request<Prediction>(
      `/api/matches/${encodeURIComponent(matchId)}/predictions`,
      { method: "POST", body: JSON.stringify({ innings, over, bucket }) },
      token
    ),

  getMyPredictions: (matchId: string, token: string) =>
    request<Prediction[]>(`/api/matches/${encodeURIComponent(matchId)}/predictions/me`, {}, token),

  getLeaderboard: (matchId: string, token?: string | null) =>
    request<LeaderboardResponse>(`/api/matches/${encodeURIComponent(matchId)}/leaderboard`, {}, token),

  getChatHistory: (matchId: string) =>
    request<{ messages: ChatMessage[] }>(`/api/matches/${encodeURIComponent(matchId)}/chat`),

  postChat: (matchId: string, token: string, text: string) =>
    request<ChatMessage>(
      `/api/matches/${encodeURIComponent(matchId)}/chat`,
      { method: "POST", body: JSON.stringify({ text }) },
      token
    ),

  askMatch: (matchId: string, question: string) =>
    request<AskResponse>(`/api/matches/${encodeURIComponent(matchId)}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
};
