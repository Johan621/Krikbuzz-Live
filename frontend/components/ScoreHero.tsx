"use client";

import { motion, AnimatePresence } from "framer-motion";
import type { BallEvent, MatchDetail } from "@/types/cricket";
import { getBallBadgeClass } from "@/utils/balls";

interface ScoreHeroProps {
  match: MatchDetail;
  recentBalls: BallEvent[];
}

export function ScoreHero({ match, recentBalls }: ScoreHeroProps) {
  const st = match.current_state;
  const lastTwelve = [...recentBalls].slice(-12);

  return (
    <section
      aria-label="Live Scorecard"
      className="relative overflow-hidden rounded-2xl border border-pitch-700/90 bg-gradient-to-br from-pitch-900 via-pitch-850 to-pitch-950 p-5 shadow-2xl"
    >
      <div className="pointer-events-none absolute -right-20 -top-20 h-60 w-60 rounded-full bg-volt-500/10 blur-3xl" />

      <div className="relative flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="rounded-md bg-pitch-800 px-2 py-0.5 font-semibold text-volt-400 border border-pitch-700">
              {match.format} • INN {st.innings_number}
            </span>
            <span>{match.venue}</span>
            {match.result_text && (
              <span className="rounded-md bg-volt-lime/15 px-2 py-0.5 font-semibold text-volt-lime border border-volt-lime/30">
                {match.result_text}
              </span>
            )}
          </div>

          <div className="mt-3 flex flex-wrap items-baseline gap-3">
            <h1 className="text-xl font-bold text-white sm:text-2xl">{st.batting_team}</h1>
            <motion.span
              key={`${st.runs}-${st.wickets}`}
              initial={{ scale: 1.06, color: "#a3e635" }}
              animate={{ scale: 1, color: "#ffffff" }}
              transition={{ duration: 0.35 }}
              className="font-mono text-4xl font-black tracking-tight tabular-nums sm:text-5xl"
            >
              {st.runs}/{st.wickets}
            </motion.span>
            <span className="font-mono text-lg font-semibold text-slate-300 tabular-nums">
              ({st.overs} ov)
            </span>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs sm:text-sm text-slate-300">
            <span>
              CRR: <strong className="font-mono text-volt-400">{st.run_rate.toFixed(2)}</strong>
            </span>
            <span>
              Extras: <strong className="font-mono text-white">{st.extras}</strong>
            </span>
            {st.target !== null && (
              <span>
                Target <strong className="font-mono text-white">{st.target}</strong> • Need{" "}
                <strong className="font-mono text-volt-lime">{st.required_runs}</strong> (RRR{" "}
                <strong className="font-mono text-amber-300">{st.required_run_rate?.toFixed(2)}</strong>)
              </span>
            )}
            <span className="text-slate-400">vs {st.bowling_team}</span>
          </div>
        </div>

        {/* Active Batters & Bowler */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:min-w-[390px]">
          <div className="rounded-xl border border-pitch-700/80 bg-pitch-950/60 p-3">
            <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              At the Crease
            </p>
            <div className="space-y-1.5">
              {st.current_batters.length === 0 ? (
                <p className="text-xs text-slate-500">Waiting for first ball...</p>
              ) : (
                st.current_batters.map((b) => (
                  <div key={b.name} className="flex items-center justify-between text-xs">
                    <span className="truncate font-semibold text-white">
                      {b.name}
                      {b.on_strike && <span className="ml-1 text-volt-lime">*</span>}
                    </span>
                    <span className="font-mono tabular-nums text-slate-200">
                      <strong>{b.runs}</strong>{" "}
                      <span className="text-slate-400">({b.balls})</span>
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-xl border border-pitch-700/80 bg-pitch-950/60 p-3">
            <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Current Bowler
            </p>
            {st.current_bowler ? (
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="truncate font-semibold text-white">{st.current_bowler.name}</span>
                  <span className="font-mono font-bold text-volt-400 tabular-nums">
                    {st.current_bowler.wickets}/{st.current_bowler.runs_conceded}
                  </span>
                </div>
                <p className="font-mono text-[11px] text-slate-400 tabular-nums">
                  {st.current_bowler.overs} ov • Econ {st.current_bowler.economy.toFixed(2)}
                </p>
              </div>
            ) : (
              <p className="text-xs text-slate-500">Waiting for first over...</p>
            )}
          </div>
        </div>
      </div>

      {/* Recent Ball Sequence */}
      <div className="relative mt-5 flex flex-wrap items-center gap-2 border-t border-pitch-700/60 pt-4">
        <span className="mr-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          Recent Balls
        </span>
        <AnimatePresence initial={false}>
          {lastTwelve.length === 0 ? (
            <span className="text-xs text-slate-500">Deliveries will appear live here.</span>
          ) : (
            lastTwelve.map((ball) => (
              <motion.span
                key={ball.seq}
                initial={{ opacity: 0, scale: 0.7 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 0.2 }}
                title={`Seq #${ball.seq} • Over ${ball.over_number - 1}.${ball.ball_number}`}
                className={`inline-flex h-7 min-w-[28px] items-center justify-center rounded-full border px-1.5 font-mono text-[11px] font-bold ${getBallBadgeClass(ball.event_code)}`}
              >
                {ball.event_code}
              </motion.span>
            ))
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}
