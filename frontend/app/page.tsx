"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Radio, Target, Trophy } from "lucide-react";
import { Header } from "@/components/Header";
import { ScoreHero } from "@/components/ScoreHero";
import { BallFeed } from "@/components/BallFeed";
import { PredictionsPanel } from "@/components/PredictionsPanel";
import { LeaderboardPanel } from "@/components/LeaderboardPanel";
import { ScorecardPanel } from "@/components/ScorecardPanel";
import { ChatPanel } from "@/components/ChatPanel";
import { AskMatchPanel } from "@/components/AskMatchPanel";
import { AuthModal } from "@/components/AuthModal";
import { useMatchSocket } from "@/hooks/useMatchSocket";
import { api } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";

type MainTab = "commentary" | "scorecard" | "predictions" | "leaderboard";

export default function HomePage() {
  const matchId = useAppStore((s) => s.matchId);
  const balls = useAppStore((s) => s.balls);
  const [activeTab, setActiveTab] = useState<MainTab>("commentary");
  const [sideTab, setSideTab] = useState<"ask" | "chat">("ask");

  // Connect live WebSocket with replay-from-since synchronization
  useMatchSocket(matchId);

  const { data: match, isLoading, isError } = useQuery({
    queryKey: ["match", matchId],
    queryFn: () => api.getMatch(matchId),
    refetchInterval: 12000,
  });

  const tabs: Array<{ id: MainTab; label: string; Icon: typeof Radio }> = [
    { id: "commentary", label: "Live Feed", Icon: Radio },
    { id: "scorecard", label: "Scorecard", Icon: BarChart3 },
    { id: "predictions", label: "Predict", Icon: Target },
    { id: "leaderboard", label: "Leaderboard", Icon: Trophy },
  ];

  return (
    <div className="min-h-screen bg-pitch-950">
      <Header matchTitle={match?.title} />

      <main className="mx-auto max-w-7xl space-y-5 px-4 py-5 sm:px-6">
        {isLoading ? (
          <div className="h-44 animate-pulse rounded-2xl border border-pitch-700 bg-pitch-900" />
        ) : isError || !match ? (
          <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-6 text-center text-sm text-rose-200">
            Could not connect to the Krikbuzz Live backend at{" "}
            <code className="font-mono text-xs">http://localhost:8000</code>. Make sure the FastAPI
            server is running.
          </div>
        ) : (
          <>
            <ScoreHero match={match} recentBalls={balls} />

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* Left 8 columns: Commentary / Scorecard / Predictions / Leaderboard */}
              <div className="space-y-4 lg:col-span-8">
                <nav
                  aria-label="Match sections"
                  className="flex gap-1.5 overflow-x-auto rounded-2xl border border-pitch-700/80 bg-pitch-900 p-1.5"
                >
                  {tabs.map(({ id, label, Icon }) => {
                    const active = activeTab === id;
                    return (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setActiveTab(id)}
                        className={`flex flex-1 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-3 py-2 text-xs font-bold transition ${
                          active
                            ? "bg-volt-lime text-pitch-950 shadow-sm"
                            : "text-slate-300 hover:bg-pitch-800 hover:text-white"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {label}
                      </button>
                    );
                  })}
                </nav>

                {activeTab === "commentary" && <BallFeed balls={balls} />}
                {activeTab === "scorecard" && <ScorecardPanel match={match} />}
                {activeTab === "predictions" && <PredictionsPanel match={match} />}
                {activeTab === "leaderboard" && <LeaderboardPanel matchId={matchId} />}
              </div>

              {/* Right 4 columns: Ask the Match AI & Live Fan Chat */}
              <aside className="space-y-4 lg:col-span-4">
                <div className="flex gap-1.5 rounded-2xl border border-pitch-700/80 bg-pitch-900 p-1.5">
                  <button
                    type="button"
                    onClick={() => setSideTab("ask")}
                    className={`flex-1 rounded-xl py-2 text-xs font-bold transition ${
                      sideTab === "ask"
                        ? "bg-pitch-800 text-volt-lime border border-volt-lime/30"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    Ask the Match
                  </button>
                  <button
                    type="button"
                    onClick={() => setSideTab("chat")}
                    className={`flex-1 rounded-xl py-2 text-xs font-bold transition ${
                      sideTab === "chat"
                        ? "bg-pitch-800 text-sky-300 border border-sky-400/30"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    Fan Chat
                  </button>
                </div>

                {sideTab === "ask" ? (
                  <AskMatchPanel matchId={matchId} />
                ) : (
                  <ChatPanel matchId={matchId} />
                )}
              </aside>
            </div>
          </>
        )}
      </main>

      <AuthModal />
    </div>
  );
}
