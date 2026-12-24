"use client";

import { motion, AnimatePresence } from "framer-motion";
import { Radio } from "lucide-react";
import type { BallEvent } from "@/types/cricket";
import { formatBallLabel, getBallBadgeClass } from "@/utils/balls";

export function BallFeed({ balls }: { balls: BallEvent[] }) {
  const ordered = [...balls].sort((a, b) => b.seq - a.seq);

  return (
    <div className="rounded-2xl border border-pitch-700/80 bg-pitch-900 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-bold text-white">
          <Radio className="h-4 w-4 text-volt-400" />
          Ball-by-Ball Commentary
        </h2>
        <span className="font-mono text-[11px] text-slate-400">{ordered.length} balls</span>
      </div>

      {ordered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-pitch-700 py-12 text-center text-sm text-slate-400">
          Waiting for live deliveries from the match engine...
        </div>
      ) : (
        <div className="max-h-[540px] space-y-2.5 overflow-y-auto pr-1">
          <AnimatePresence initial={false}>
            {ordered.slice(0, 60).map((b) => (
              <motion.article
                key={b.seq}
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22 }}
                className="flex gap-3 rounded-xl border border-pitch-700/60 bg-pitch-950/70 p-3 transition hover:border-pitch-700"
              >
                <div className="flex flex-col items-center gap-1 shrink-0 w-12">
                  <span
                    className={`inline-flex h-8 w-8 items-center justify-center rounded-full border font-mono text-xs font-extrabold ${getBallBadgeClass(b.event_code)}`}
                  >
                    {b.event_code}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400 tabular-nums">
                    {formatBallLabel(b)}
                  </span>
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-semibold text-white">
                      {b.bowler} <span className="text-slate-500">to</span> {b.striker}
                    </p>
                    <div className="flex items-center gap-1.5 text-[10px] font-mono text-slate-500">
                      {b.replayed && (
                        <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-amber-300">
                          replayed
                        </span>
                      )}
                      <span>#{b.seq}</span>
                    </div>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-300">
                    {b.commentary || (
                      <span className="italic text-slate-500">
                        Generating AI commentary for this delivery...
                      </span>
                    )}
                  </p>
                </div>
              </motion.article>
            ))}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
