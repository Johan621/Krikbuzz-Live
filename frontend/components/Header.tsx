"use client";

import { Activity, LogOut, Shield, User as UserIcon, Wifi, WifiOff, RefreshCw } from "lucide-react";
import { useAppStore } from "@/store/useAppStore";
import { api } from "@/services/api";
import { useState } from "react";

export function Header({ matchTitle }: { matchTitle?: string }) {
  const user = useAppStore((s) => s.user);
  const token = useAppStore((s) => s.token);
  const clearAuth = useAppStore((s) => s.clearAuth);
  const setAuthModalOpen = useAppStore((s) => s.setAuthModalOpen);
  const wsStatus = useAppStore((s) => s.wsStatus);
  const replayedCount = useAppStore((s) => s.replayedCount);
  const matchId = useAppStore((s) => s.matchId);
  const [simLoading, setSimLoading] = useState(false);

  const handleAdminSim = async () => {
    if (!token) return;
    setSimLoading(true);
    try {
      await api.simulate(matchId, token, 1);
    } catch {
      // handled silently by ws status
    } finally {
      setSimLoading(false);
    }
  };

  const statusBadge = {
    live: { label: "LIVE SYNC", cls: "bg-volt-500/15 text-volt-400 border-volt-500/40", Icon: Wifi },
    connecting: { label: "CONNECTING", cls: "bg-amber-500/15 text-amber-300 border-amber-500/40", Icon: RefreshCw },
    reconnecting: { label: "RECONNECTING", cls: "bg-amber-500/15 text-amber-300 border-amber-500/40", Icon: RefreshCw },
    offline: { label: "OFFLINE", cls: "bg-rose-500/15 text-rose-300 border-rose-500/40", Icon: WifiOff },
  }[wsStatus];

  return (
    <header className="sticky top-0 z-30 border-b border-pitch-700/80 bg-pitch-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-volt-lime to-volt-500 text-pitch-950 font-black text-lg shadow-lg shadow-volt-500/20">
            K
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-base font-extrabold tracking-tight text-white">
                Krikbuzz <span className="text-volt-lime">Live</span>
              </span>
              <span className="hidden sm:inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-rose-300 border border-rose-500/30">
                <span className="h-1.5 w-1.5 rounded-full bg-rose-400 animate-pulse" />
                Live
              </span>
            </div>
            {matchTitle && (
              <p className="truncate text-xs text-slate-400">{matchTitle}</p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <div
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${statusBadge.cls}`}
            role="status"
            aria-live="polite"
            title={replayedCount > 0 ? `Replayed ${replayedCount} missed deliveries on sync` : "WebSocket connection status"}
          >
            <statusBadge.Icon className={`h-3.5 w-3.5 ${wsStatus === "connecting" || wsStatus === "reconnecting" ? "animate-spin" : ""}`} />
            <span className="hidden md:inline">{statusBadge.label}</span>
          </div>

          {user?.role === "admin" && (
            <button
              onClick={handleAdminSim}
              disabled={simLoading}
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg border border-volt-500/40 bg-volt-500/10 px-2.5 py-1.5 text-xs font-semibold text-volt-400 transition hover:bg-volt-500/20 disabled:opacity-50"
            >
              <Activity className="h-3.5 w-3.5" />
              {simLoading ? "Bowling..." : "Bowl Ball"}
            </button>
          )}

          {user ? (
            <div className="flex items-center gap-2 rounded-xl border border-pitch-700 bg-pitch-900 px-2.5 py-1.5">
              {user.role === "admin" ? (
                <Shield className="h-3.5 w-3.5 text-volt-lime" />
              ) : (
                <UserIcon className="h-3.5 w-3.5 text-slate-300" />
              )}
              <span className="max-w-[90px] truncate text-xs font-medium text-white">
                {user.name}
              </span>
              <button
                onClick={clearAuth}
                aria-label="Sign out"
                className="rounded p-0.5 text-slate-400 transition hover:text-rose-300"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <button
              onClick={() => setAuthModalOpen(true)}
              className="rounded-xl bg-volt-lime px-3.5 py-1.5 text-xs font-bold text-pitch-950 transition hover:bg-volt-400"
            >
              Sign in
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
