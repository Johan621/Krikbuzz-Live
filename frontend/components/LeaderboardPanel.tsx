"use client";

import { useQuery } from "@tanstack/react-query";
import { Trophy } from "lucide-react";
import { api } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";

export function LeaderboardPanel({ matchId }: { matchId: string }) {
  const token = useAppStore((s) => s.token);
  const { data, isLoading } = useQuery({
    queryKey: ["leaderboard", matchId, token],
    queryFn: () => api.getLeaderboard(matchId, token),
    refetchInterval: 10000,
  });

  const entries = data?.leaderboard ?? [];

  return (
    <div className="rounded-2xl border border-pitch-700/80 bg-pitch-900 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-bold text-white">
          <Trophy className="h-4 w-4 text-amber-300" />
          Live Leaderboard
        </h2>
        <span className="text-[11px] text-slate-400">{entries.length} fans ranked</span>
      </div>

      {isLoading ? (
        <div className="py-8 text-center text-xs text-slate-400">Loading rankings...</div>
      ) : entries.length === 0 ? (
        <div className="rounded-xl border border-dashed border-pitch-700 py-8 text-center text-xs text-slate-400">
          No scored predictions yet. Submit a prediction for the upcoming over to get on the board!
        </div>
      ) : (
        <div className="space-y-1.5">
          {entries.map((entry) => (
            <div
              key={entry.user_id}
              className={`flex items-center justify-between rounded-xl border px-3 py-2 text-xs ${
                entry.is_current_user
                  ? "border-volt-lime/50 bg-volt-lime/10"
                  : "border-pitch-700/50 bg-pitch-950/60"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-bold ${
                    entry.rank === 1
                      ? "bg-amber-400/20 text-amber-300"
                      : entry.rank === 2
                      ? "bg-slate-300/20 text-slate-200"
                      : entry.rank === 3
                      ? "bg-orange-400/20 text-orange-300"
                      : "bg-pitch-800 text-slate-400"
                  }`}
                >
                  {entry.rank}
                </span>
                <div className="min-w-0">
                  <p className="truncate font-semibold text-white">
                    {entry.username}
                    {entry.is_current_user && (
                      <span className="ml-1.5 text-[10px] font-bold text-volt-lime">(You)</span>
                    )}
                  </p>
                  <p className="text-[10px] text-slate-400">
                    {entry.correct_predictions} exact / {entry.total_predictions} total
                  </p>
                </div>
              </div>
              <span className="font-mono text-sm font-black text-volt-400 tabular-nums">
                {entry.total_points}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
