"use client";

import { create } from "zustand";
import type { BallEvent, ChatMessage, User, WsStatus } from "@/types/cricket";
import { mergeBallsBySeq } from "@/utils/balls";

const TOKEN_KEY = "krikbuzz_token";
const USER_KEY = "krikbuzz_user";

interface AppState {
  // Auth
  token: string | null;
  user: User | null;
  authModalOpen: boolean;
  setAuth: (token: string, user: User) => void;
  clearAuth: () => void;
  hydrateAuth: () => void;
  setAuthModalOpen: (open: boolean) => void;

  // Match real-time state
  matchId: string;
  setMatchId: (id: string) => void;
  wsStatus: WsStatus;
  setWsStatus: (status: WsStatus) => void;
  replayedCount: number;
  setReplayedCount: (count: number) => void;
  balls: BallEvent[];
  lastSeq: number;
  ingestBalls: (incoming: BallEvent[]) => void;
  updateBallCommentary: (seq: number, commentary: string) => void;
  resetBalls: () => void;

  // Chat real-time state
  chatMessages: ChatMessage[];
  setChatMessages: (msgs: ChatMessage[]) => void;
  addChatMessage: (msg: ChatMessage) => void;
}

export const useAppStore = create<AppState>((set) => ({
  token: null,
  user: null,
  authModalOpen: false,

  setAuth: (token, user) => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(TOKEN_KEY, token);
      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
    }
    set({ token, user, authModalOpen: false });
  },

  clearAuth: () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(USER_KEY);
    }
    set({ token: null, user: null });
  },

  hydrateAuth: () => {
    if (typeof window === "undefined") return;
    try {
      const token = window.localStorage.getItem(TOKEN_KEY);
      const rawUser = window.localStorage.getItem(USER_KEY);
      if (token && rawUser) {
        set({ token, user: JSON.parse(rawUser) as User });
      }
    } catch {
      // ignore corrupted storage
    }
  },

  setAuthModalOpen: (open) => set({ authModalOpen: open }),

  matchId: "demo",
  setMatchId: (matchId) => set({ matchId, balls: [], lastSeq: 0, chatMessages: [], replayedCount: 0 }),

  wsStatus: "connecting",
  setWsStatus: (wsStatus) => set({ wsStatus }),

  replayedCount: 0,
  setReplayedCount: (replayedCount) => set({ replayedCount }),

  balls: [],
  lastSeq: 0,

  ingestBalls: (incoming) =>
    set((state) => {
      const merged = mergeBallsBySeq(state.balls, incoming);
      return { balls: merged.balls, lastSeq: merged.lastSeq };
    }),

  updateBallCommentary: (seq, commentary) =>
    set((state) => ({
      balls: state.balls.map((b) => (b.seq === seq ? { ...b, commentary } : b)),
    })),

  resetBalls: () => set({ balls: [], lastSeq: 0 }),

  chatMessages: [],
  setChatMessages: (chatMessages) => set({ chatMessages }),
  addChatMessage: (msg) =>
    set((state) => {
      if (state.chatMessages.some((m) => m.id === msg.id)) return state;
      return { chatMessages: [...state.chatMessages, msg].slice(-120) };
    }),
}));
