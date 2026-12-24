"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Lock, Target } from "lucide-react";
import { api, ApiError } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { MatchDetail, PredictionBucket } from "@/types/cricket";

const BUCKETS: Array<{ value: PredictionBucket; label: string; desc: string }> = [
  { value: "0-5", label: "0–5", desc: "Tight over" },
  { value: "6-10", label: "6–10", desc: "Steady flow" },
  { value: "11+", label: "11+", desc: "Big over" },
];

export function PredictionsPanel({ match }: { match: MatchDetail }) {
  const token = useAppStore((s) => s.token);
  const setAuthModalOpen = useAppStore((s) => s.setAuthModalOpen);
  const queryClient = useQueryClient();

  const st = match.current_state;
  const completedOvers = Math.floor(st.legal_balls / 6);
  const nextOver = Math.min(completedOvers + (st.legal_balls % 6 > 0 ? 2 : 1), match.max_overs);
  const isFinalOverStarted = nextOver === completedOvers + 1 && st.legal_balls % 6 > 0;

  const [selected, setSelected] = useState<PredictionBucket>("6-10");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const { data: myPredictions = [] } = useQuery({
    queryKey: ["predictions", match.id, token],
    queryFn: () => api.getMyPredictions(match.id, token!),
    enabled: Boolean(token),
  });

  const { data: leaderboard } = useQuery({
    queryKey: ["leaderboard", match.id, token],
    queryFn: () => api.getLeaderboard(match.id, token),
  });

  const existingForNext = myPredictions.find(
    (p) => p.innings === st.innings_number && p.over === nextOver
  );

  const submitMutation = useMutation({
    mutationFn: () => api.submitPrediction(match.id, token!, st.innings_number, nextOver, selected),
    onSuccess: () => {
      setFeedback({ type: "ok", text: `Locked in "${selected}" for Over ${nextOver}!` });
      queryClient.invalidateQueries({ queryKey: ["predictions", match.id] });
    },
    onError: (err) => {
      setFeedback({
        type: "err",
        text: err instanceof ApiError ? err.message : "Could not submit prediction",
      });
    },
  });

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-pitch-700/80 bg-pitch-900 p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-bold text-white">
              <Target className="h-4 w-4 text-volt-lime" />
              Next-Over Prediction
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Predict runs in <strong className="text-white">Innings {st.innings_number}, Over {nextOver}</strong>{" "}
              (exact: 10 pts, adjacent: 3 pts).
            </p>
          </div>
          {token && (
            <div className="rounded-xl border border-pitch-700 bg-pitch-950 px-3 py-1.5 text-right shrink-0">
              <p className="text-[10px] uppercase tracking-wider text-slate-400">Your Score</p>
              <p className="font-mono text-sm font-extrabold text-volt-lime">
                {leaderboard?.current_user_points ?? 0} pts
                {leaderboard?.current_user_rank ? ` (#${leaderboard.current_user_rank})` : ""}
              </p>
            </div>
          )}
        </div>

        <div className="mt-4 grid grid-cols-3 gap-2.5">
          {BUCKETS.map((b) => {
            const active = (existingForNext?.bucket || selected) === b.value;
            return (
              <button
                key={b.value}
                type="button"
                disabled={Boolean(existingForNext) || isFinalOverStarted}
                onClick={() => {
                  setSelected(b.value);
                  setFeedback(null);
                }}
                className={`rounded-xl border p-3 text-center transition ${
                  active
                    ? "border-volt-lime bg-volt-lime/15 text-volt-lime"
                    : "border-pitch-700 bg-pitch-950/70 text-slate-200 hover:border-pitch-700/90"
                } disabled:cursor-not-allowed disabled:opacity-60`}
              >
                <div className="font-mono text-lg font-black">{b.label}</div>
                <div className="text-[10px] text-slate-400">{b.desc}</div>
              </button>
            );
          })}
        </div>

        <div className="mt-4">
          {!token ? (
            <button
              onClick={() => setAuthModalOpen(true)}
              className="w-full rounded-xl bg-volt-lime py-2.5 text-xs font-bold text-pitch-950 transition hover:bg-volt-400"
            >
              Sign in to predict Over {nextOver}
            </button>
          ) : existingForNext ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-volt-500/40 bg-volt-500/10 py-2.5 text-xs font-semibold text-volt-400">
              {existingForNext.status === "locked" ? (
                <Lock className="h-4 w-4" />
              ) : (
                <CheckCircle2 className="h-4 w-4" />
              )}
              Submitted: {existingForNext.bucket} ({existingForNext.status})
            </div>
          ) : isFinalOverStarted ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 py-2.5 text-xs font-semibold text-amber-300">
              <Lock className="h-4 w-4" />
              Over {nextOver} is locked
            </div>
          ) : (
            <button
              onClick={() => submitMutation.mutate()}
              disabled={submitMutation.isPending}
              className="w-full rounded-xl bg-volt-lime py-2.5 text-xs font-bold text-pitch-950 transition hover:bg-volt-400 disabled:opacity-50"
            >
              {submitMutation.isPending ? "Submitting..." : `Submit "${selected}" for Over ${nextOver}`}
            </button>
          )}
        </div>

        {feedback && (
          <p
            className={`mt-2.5 text-xs ${
              feedback.type === "ok" ? "text-volt-400" : "text-rose-300"
            }`}
          >
            {feedback.text}
          </p>
        )}
      </div>

      {/* Prediction History */}
      {token && (
        <div className="rounded-2xl border border-pitch-700/80 bg-pitch-900 p-4">
          <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-400">
            Your Prediction History
          </h3>
          {myPredictions.length === 0 ? (
            <p className="text-xs text-slate-500">No predictions yet for this match.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {myPredictions.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between rounded-xl border border-pitch-700/60 bg-pitch-950/60 px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-white">
                      Inn {p.innings}, Ov {p.over}
                    </span>
                    <span className="ml-2 font-mono text-volt-400">{p.bucket}</span>
                  </div>
                  <div className="flex items-center gap-2 font-mono">
                    {p.status === "scored" ? (
                      <>
                        <span className="text-slate-400">Actual: {p.actual_runs}</span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            p.points === 10
                              ? "bg-volt-lime/20 text-volt-lime"
                              : p.points === 3
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          +{p.points}
                        </span>
                      </>
                    ) : (
                      <span className="rounded bg-pitch-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-300">
                        {p.status}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
