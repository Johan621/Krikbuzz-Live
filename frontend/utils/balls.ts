import type { BallEvent } from "@/types/cricket";

/**
 * Merge incoming balls into an existing map keyed by `seq`.
 * Guarantees zero duplicate processing and preserves ascending sequence ordering.
 */
export function mergeBallsBySeq(
  existing: BallEvent[],
  incoming: BallEvent[]
): { balls: BallEvent[]; lastSeq: number; addedCount: number } {
  const map = new Map<number, BallEvent>();
  for (const b of existing) {
    map.set(b.seq, b);
  }
  let addedCount = 0;
  for (const b of incoming) {
    if (!map.has(b.seq)) {
      addedCount += 1;
      map.set(b.seq, b);
    } else {
      // Allow commentary update on already-seen ball without duplicating the ball
      const prev = map.get(b.seq)!;
      if (!prev.commentary && b.commentary) {
        map.set(b.seq, { ...prev, commentary: b.commentary });
      }
    }
  }
  const sorted = Array.from(map.values()).sort((a, b) => a.seq - b.seq);
  const lastSeq = sorted.length > 0 ? sorted[sorted.length - 1].seq : 0;
  return { balls: sorted, lastSeq, addedCount };
}

export function formatBallLabel(ball: BallEvent): string {
  return `${ball.over_number - 1}.${ball.ball_number}`;
}

export function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return "";
  }
}

export function getBallBadgeClass(code: string): string {
  if (code === "W") return "bg-rose-500/20 text-rose-300 border-rose-500/40";
  if (code === "6") return "bg-volt-lime/20 text-volt-lime border-volt-lime/50";
  if (code === "4") return "bg-volt-500/20 text-volt-400 border-volt-500/40";
  if (code.startsWith("Wd") || code.startsWith("Nb")) return "bg-amber-500/20 text-amber-300 border-amber-500/40";
  if (code === "0") return "bg-slate-800/80 text-slate-400 border-slate-700";
  return "bg-sky-500/15 text-sky-300 border-sky-500/30";
}
