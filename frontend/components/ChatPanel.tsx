"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { MessageSquare, Send, ShieldAlert } from "lucide-react";
import { api, ApiError } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import { formatTime } from "@/utils/balls";

export function ChatPanel({ matchId }: { matchId: string }) {
  const token = useAppStore((s) => s.token);
  const setAuthModalOpen = useAppStore((s) => s.setAuthModalOpen);
  const chatMessages = useAppStore((s) => s.chatMessages);
  const setChatMessages = useAppStore((s) => s.setChatMessages);
  const addChatMessage = useAppStore((s) => s.addChatMessage);

  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  const { data } = useQuery({
    queryKey: ["chat", matchId],
    queryFn: () => api.getChatHistory(matchId),
  });

  useEffect(() => {
    if (data?.messages) {
      setChatMessages(data.messages);
    }
  }, [data, setChatMessages]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages.length]);

  const sendMutation = useMutation({
    mutationFn: (msgText: string) => api.postChat(matchId, token!, msgText),
    onSuccess: (created) => {
      addChatMessage(created);
      setText("");
      setError(null);
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to send message");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    if (!token) {
      setAuthModalOpen(true);
      return;
    }
    sendMutation.mutate(text.trim());
  };

  return (
    <div className="flex h-[480px] flex-col rounded-2xl border border-pitch-700/80 bg-pitch-900">
      <div className="flex items-center justify-between border-b border-pitch-700/70 px-4 py-3">
        <h2 className="flex items-center gap-2 text-sm font-bold text-white">
          <MessageSquare className="h-4 w-4 text-sky-400" />
          Live Fan Chat
        </h2>
        <span className="text-[10px] text-slate-400">Moderated • 5 msgs / 10s</span>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {chatMessages.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-500">
            Be the first fan to cheer in the chat!
          </div>
        ) : (
          chatMessages.map((m) => (
            <div key={m.id} className="flex items-start gap-2.5">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-pitch-800 border border-pitch-700 text-[11px] font-bold text-volt-400">
                {m.user_name.slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1 rounded-xl border border-pitch-700/50 bg-pitch-950/70 px-3 py-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[11px] font-bold text-white">
                    {m.user_name}
                    {m.user_role === "admin" && (
                      <span className="ml-1.5 rounded bg-volt-lime/15 px-1 text-[9px] uppercase text-volt-lime">
                        Admin
                      </span>
                    )}
                  </span>
                  <span className="text-[10px] font-mono text-slate-500 shrink-0">
                    {formatTime(m.created_at)}
                  </span>
                </div>
                <p className="mt-0.5 break-words text-xs text-slate-200">{m.text}</p>
              </div>
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>

      <div className="border-t border-pitch-700/70 p-3">
        {error && (
          <div className="mb-2 flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            placeholder={token ? "Send a message..." : "Sign in to chat with fans..."}
            aria-label="Chat message"
            className="flex-1 rounded-xl border border-pitch-700 bg-pitch-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-volt-lime focus:outline-none"
          />
          <button
            type="submit"
            disabled={sendMutation.isPending}
            aria-label="Send message"
            className="inline-flex items-center justify-center rounded-xl bg-volt-lime px-3.5 text-pitch-950 transition hover:bg-volt-400 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
