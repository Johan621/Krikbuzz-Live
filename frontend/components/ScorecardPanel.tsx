"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import type { MatchDetail } from "@/types/cricket";

export function ScorecardPanel({ match }: { match: MatchDetail }) {
  const st = match.current_state;
  const chartData = st.over_summaries.map((o) => ({
    over: `Ov ${o.over}`,
    runs: o.runs,
    wickets: o.wickets,
  }));

  return (
    <div className="space-y-4">
      {chartData.length > 0 && (
        <div className="rounded-2xl border border-pitch-700/80 bg-pitch-900 p-4">
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-400">
            Runs per Over — {st.batting_team}
          </h3>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis dataKey="over" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0b1322",
                    border: "1px solid #22324f",
                    borderRadius: "10px",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="runs" fill="#a3e635" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Batting Table */}
      <div className="overflow-hidden rounded-2xl border border-pitch-700/80 bg-pitch-900">
        <div className="border-b border-pitch-700/70 px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-slate-300">
          Batting — {st.batting_team}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-pitch-950/60 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2">Batter</th>
                <th className="px-3 py-2 text-right">R</th>
                <th className="px-3 py-2 text-right">B</th>
                <th className="px-3 py-2 text-right">4s</th>
                <th className="px-3 py-2 text-right">6s</th>
                <th className="px-4 py-2 text-right">SR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-pitch-700/40">
              {st.batters.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No batting records yet.
                  </td>
                </tr>
              ) : (
                st.batters.map((b) => (
                  <tr key={b.name} className="hover:bg-pitch-850/60">
                    <td className="px-4 py-2.5">
                      <span className="font-semibold text-white">
                        {b.name}
                        {b.on_strike && <span className="ml-1 text-volt-lime">*</span>}
                      </span>
                      <span className="ml-2 text-[10px] text-slate-400">
                        {b.is_out ? b.dismissal : "not out"}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-white tabular-nums">{b.runs}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-300 tabular-nums">{b.balls}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-300 tabular-nums">{b.fours}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-300 tabular-nums">{b.sixes}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-volt-400 tabular-nums">{b.strike_rate.toFixed(1)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bowling Table */}
      <div className="overflow-hidden rounded-2xl border border-pitch-700/80 bg-pitch-900">
        <div className="border-b border-pitch-700/70 px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-slate-300">
          Bowling — {st.bowling_team}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-pitch-950/60 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2">Bowler</th>
                <th className="px-3 py-2 text-right">O</th>
                <th className="px-3 py-2 text-right">R</th>
                <th className="px-3 py-2 text-right">W</th>
                <th className="px-4 py-2 text-right">Econ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-pitch-700/40">
              {st.bowlers.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    No bowling records yet.
                  </td>
                </tr>
              ) : (
                st.bowlers.map((bw) => (
                  <tr key={bw.name} className="hover:bg-pitch-850/60">
                    <td className="px-4 py-2.5 font-semibold text-white">
                      {bw.name}
                      {bw.is_current && <span className="ml-1.5 text-[10px] text-volt-400">●</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-300 tabular-nums">{bw.overs}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-300 tabular-nums">{bw.runs_conceded}</td>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-volt-lime tabular-nums">{bw.wickets}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-300 tabular-nums">{bw.economy.toFixed(2)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
