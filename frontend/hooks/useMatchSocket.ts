"use client";

import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { WS_BASE } from "@/services/api";
import { useAppStore } from "@/store/useAppStore";
import type { BallEvent, ChatMessage } from "@/types/cricket";

export function useMatchSocket(matchId: string) {
  const queryClient = useQueryClient();
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const attemptRef = useRef(0);
  const lastSeqRef = useRef(0);

  const setWsStatus = useAppStore((s) => s.setWsStatus);
  const setReplayedCount = useAppStore((s) => s.setReplayedCount);
  const ingestBalls = useAppStore((s) => s.ingestBalls);
  const updateBallCommentary = useAppStore((s) => s.updateBallCommentary);
  const addChatMessage = useAppStore((s) => s.addChatMessage);

  // Keep ref in sync with store so reconnect sends exact latest processed seq
  const storeLastSeq = useAppStore((s) => s.lastSeq);
  useEffect(() => {
    lastSeqRef.current = storeLastSeq;
  }, [storeLastSeq]);

  useEffect(() => {
    let unmounted = false;

    const cleanupTimers = () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (heartbeatRef.current) {
        clearInterval(heartbeatRef.current);
        heartbeatRef.current = null;
      }
    };

    const connect = () => {
      if (unmounted) return;
      cleanupTimers();
      setWsStatus(attemptRef.current === 0 ? "connecting" : "reconnecting");

      const since = lastSeqRef.current;
      const url = `${WS_BASE}/ws?matchId=${encodeURIComponent(matchId)}&since=${since}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (unmounted) return;
        attemptRef.current = 0;
        setWsStatus("live");
        heartbeatRef.current = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping" }));
          }
        }, 20000);
      };

      ws.onmessage = (event) => {
        if (unmounted) return;
        try {
          const data = JSON.parse(event.data);
          if (data.type === "ball") {
            const ball = data as BallEvent;
            ingestBalls([ball]);
            if (ball.seq > lastSeqRef.current) {
              lastSeqRef.current = ball.seq;
            }
            // Refresh authoritative scorecard & match detail from API
            queryClient.invalidateQueries({ queryKey: ["match", matchId] });
            queryClient.invalidateQueries({ queryKey: ["predictions", matchId] });
          } else if (data.type === "commentary") {
            updateBallCommentary(data.seq, data.commentary);
          } else if (data.type === "chat") {
            addChatMessage(data as ChatMessage);
          } else if (data.type === "leaderboard_update") {
            queryClient.invalidateQueries({ queryKey: ["leaderboard", matchId] });
            queryClient.invalidateQueries({ queryKey: ["predictions", matchId] });
          } else if (data.type === "innings_summary") {
            queryClient.invalidateQueries({ queryKey: ["summary", matchId] });
          } else if (data.type === "match_reset") {
            useAppStore.getState().resetBalls();
            queryClient.invalidateQueries({ queryKey: ["match", matchId] });
            queryClient.invalidateQueries({ queryKey: ["predictions", matchId] });
          } else if (data.type === "sync") {
            setReplayedCount(Number(data.replayed || 0));
            if (typeof data.last_seq === "number" && data.last_seq > lastSeqRef.current) {
              lastSeqRef.current = data.last_seq;
            }
            // Refresh all match panels after reconnect so chat/leaderboard/score never stay stale
            queryClient.invalidateQueries({ queryKey: ["match", matchId] });
            queryClient.invalidateQueries({ queryKey: ["chat", matchId] });
            queryClient.invalidateQueries({ queryKey: ["leaderboard", matchId] });
            queryClient.invalidateQueries({ queryKey: ["predictions", matchId] });
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onerror = () => {
        // onclose will trigger reconnection
      };

      ws.onclose = () => {
        cleanupTimers();
        if (unmounted) return;
        attemptRef.current += 1;
        setWsStatus(attemptRef.current > 4 ? "offline" : "reconnecting");
        const delay = Math.min(1000 * Math.pow(1.6, attemptRef.current - 1), 10000);
        reconnectTimerRef.current = setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      unmounted = true;
      cleanupTimers();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [matchId, queryClient, setWsStatus, setReplayedCount, ingestBalls, updateBallCommentary, addChatMessage]);
}
