import { describe, expect, it } from "vitest";
import { formatBallLabel, mergeBallsBySeq } from "../utils/balls";
import type { BallEvent } from "../types/cricket";

function makeBall(seq: number, over = 1, ball = 1, commentary: string | null = null): BallEvent {
  return {
    id: `ball-${seq}`,
    match_id: "demo",
    seq,
    innings: 1,
    over,
    over_number: over,
    ball,
    ball_number: ball,
    runs: 1,
    total_runs: 1,
    bat_runs: 1,
    extras: 0,
    extra_runs: 0,
    extra_type: null,
    is_legal: true,
    is_wicket: false,
    wicket_type: null,
    dismissed_player: null,
    striker: "R. Sharma",
    non_striker: "I. Kishan",
    bowler: "J. Hazlewood",
    event_code: "1",
    commentary,
    created_at: "2026-12-24T05:00:00Z",
    timestamp: "2026-12-24T05:00:00Z",
  };
}

describe("mergeBallsBySeq", () => {
  it("deduplicates overlapping replay/live deliveries and sorts ascending", () => {
    const existing = [makeBall(1), makeBall(2)];
    const incoming = [makeBall(2, 1, 2, "Updated commentary"), makeBall(4), makeBall(3)];

    const result = mergeBallsBySeq(existing, incoming);
    expect(result.balls.map((b) => b.seq)).toEqual([1, 2, 3, 4]);
    expect(result.lastSeq).toBe(4);
    expect(result.addedCount).toBe(2);
    expect(result.balls[1].commentary).toBe("Updated commentary");
  });

  it("formats over.ball labels cleanly", () => {
    expect(formatBallLabel(makeBall(1, 1, 1))).toBe("0.1");
    expect(formatBallLabel(makeBall(6, 1, 6))).toBe("0.6");
    expect(formatBallLabel(makeBall(7, 2, 1))).toBe("1.1");
  });
});
