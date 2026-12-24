"use client";

import { FormEvent, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Bot, Sparkles, Send } from "lucide-react";
import { api } from "@/services/api";

interface QaEntry {
  q: string;
  a: string;
  provider?: string;
}

const SUGGESTIONS = [
  "Who is the top scorer?",
  "How many runs has the team scored?",
  "Who took the latest wicket?",
  "What is the current run rate?",
  "How many runs did the last over produce?",
];

export function AskMatchPanel({ matchId }: { matchId: string }) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<QaEntry[]>([
    {
      q: "What can I ask you?",
      a: "Ask anything about the live match! Every number comes strictly from the verified match database—I never invent statistics.",
      provider: "grounded-engine",
    },
  ]);

  const askMutation = useMutation({
    mutationFn: (q: string) => api.askMatch(matchId, q),
    onSuccess: (res, q) => {
      setHistory((prev) => [...prev, { q, a: res.answer, provider: res.provider }]);
      setQuestion("");
    },
    onError: () => {
      setHistory((prev) => [
        ...prev,
        { q: question, a: "Sorry, could not reach the match AI service right now." },
      ]);
    },
  });

  const sendQuestion = (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || askMutation.isPending) return;
    askMutation.mutate(trimmed);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendQuestion(question);
  };

  return (
    <div className="flex h-[480px] flex-col rounded-2xl border border-pitch-700/80 bg-pitch-900">
      <div className="flex items-center justify-between border-b border-pitch-700/70 px-4 py-3">
        <h2 className="flex items-center gap-2 text-sm font-bold text-white">
          <Sparkles className="h-4 w-4 text-volt-lime" />
          Ask the Match AI
        </h2>
        <span className="rounded-full bg-volt-500/15 px-2 py-0.5 text-[10px] font-semibold text-volt-400 border border-volt-500/30">
          DB Grounded
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5 border-b border-pitch-700/50 px-3 py-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => sendQuestion(s)}
            className="rounded-full border border-pitch-700 bg-pitch-950 px-2.5 py-1 text-[10px] font-medium text-slate-300 transition hover:border-volt-lime/60 hover:text-volt-lime"
          >
            {s}
          </button>
        ))}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        {history.map((item, idx) => (
          <div key={idx} className="space-y-1.5">
            <div className="ml-8 rounded-xl bg-pitch-800 px-3 py-2 text-xs text-white">
              {item.q}
            </div>
            <div className="mr-4 flex gap-2 rounded-xl border border-volt-500/20 bg-pitch-950/80 px-3 py-2">
              <Bot className="mt-0.5 h-4 w-4 shrink-0 text-volt-400" />
              <div className="min-w-0">
                <p className="text-xs leading-relaxed text-slate-200">{item.a}</p>
                {item.provider && (
                  <p className="mt-1 text-[9px] font-mono uppercase tracking-wider text-slate-500">
                    source: {item.provider}
                  </p>
                )}
              </div>
            </div>
          </div>
        ))}
        {askMutation.isPending && (
          <div className="text-xs italic text-slate-400 px-2">Querying verified match stats...</div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2 border-t border-pitch-700/70 p-3">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about top scorer, run rate, last over..."
          aria-label="Ask the match question"
          className="flex-1 rounded-xl border border-pitch-700 bg-pitch-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-volt-lime focus:outline-none"
        />
        <button
          type="submit"
          disabled={askMutation.isPending}
          aria-label="Ask question"
          className="inline-flex items-center justify-center rounded-xl bg-volt-lime px-3.5 text-pitch-950 transition hover:bg-volt-400 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}
