# Krikbuzz Live — Architecture & Technical Walkthrough

## System Overview
Krikbuzz Live is a real-time AI-powered cricket match centre built with **Next.js (TypeScript)**, **FastAPI**, **SQLAlchemy** (PostgreSQL in production, SQLite fallback locally), **Redis Pub/Sub** (with single-instance in-memory fallback), and a **pluggable AI layer** (Gemini primary with deterministic grounded fallbacks).

```
Browser (Next.js + Zustand + TanStack Query + Native WS)
   │  REST (/api/*) + WebSocket (/ws?matchId=demo&since=<seq>)
   ▼
FastAPI Backend
   ├── Auth & RBAC (bcrypt + JWT, server-side role checks)
   ├── Cricket Scoring Engine (authoritative calculations from Ball rows)
   ├── Autonomous Ball Simulator (demo match, persistent, deterministic seed)
   ├── Predictions & Leaderboard (transactional locking & scoring)
   ├── Fan Chat (5 msgs/10s sliding-window rate limit + AI/rule moderation)
   ├── ConnectionManager (watermarked replay-then-live WebSocket sync)
   └── AI Worker Queue (async commentary & innings summary)
   │
   ├──► PostgreSQL (normalized relational store, unique seq constraint)
   ├──► Redis Pub/Sub (multi-instance fan-out, channel: krikbuzz:match:<id>)
   └──► Gemini API (commentary, Ask the Match, moderation, summaries)
```

---

## Walkthrough Q1: How does a reconnecting fan receive missed balls?
1. **Monotonic Sequencing**: Every delivery in a match receives a strictly increasing integer `seq` stored with a database unique constraint `UNIQUE (match_id, seq)`.
2. **Persist Before Broadcast**: `generate_next_ball()` commits the `Ball` row and updated `Innings` totals to the database **before** publishing the WebSocket event.
3. **Watermarked Replay-then-Live Handshake** (`app/websocket/manager.py`):
   - Client sends its last processed `seq` via `/ws?matchId=demo&since=<seq>`.
   - The server registers the `ClientConnection` with `replaying = True` **before** querying the database.
   - Any live events emitted while the DB query runs are queued in `client.pending_live`.
   - Persisted deliveries with `seq > since` are streamed strictly in ascending `seq` order, updating `client.max_sent_seq`.
   - Under `client.send_lock`, buffered live events are sorted by `seq`, deduplicated (`seq <= max_sent_seq` skipped), and flushed before flipping `replaying = False`.
   - A final `{"type": "sync", "replayed": N, "last_seq": M}` message tells the client replay is complete.
4. **Client Deduplication**: The frontend Zustand store merges balls through `mergeBallsBySeq()` keyed by `seq`, guaranteeing zero duplicate rows and preserving ascending order.

---

## Walkthrough Q2: How do you prevent AI from inventing match statistics?
1. **Deterministic Backend Calculations**: Totals, wickets, overs, legal balls, run rate, extras, batter/bowler stats, top scorer, and latest wicket are computed in Python (`scoring_service.py` and `AIService.build_match_facts()`) strictly from persisted `Ball` rows.
2. **Minimal Verified Context**: The LLM receives only the compact JSON snapshot of verified facts — never raw free-form prompts asking it to count or guess.
3. **Strict Grounding Prompt & Refusal**: The system prompt forbids inventing player names, numbers, or match events. When the requested data does not exist (e.g., before ball 1, or weather/humidity), the service explicitly states that the available match data cannot answer the question.
4. **Async Non-Blocking Commentary**: Ball commentary runs in `AIWorker` via an `asyncio.Queue` so LLM latency never blocks WebSocket delivery. If the LLM provider is unavailable or unconfigured, a deterministic fact-only fallback ensures every delivery still gets a commentary line.

---

## Walkthrough Q3: What breaks first at 100,000 fans?
> Note: This application has been verified locally with 50 simultaneous WebSocket replay clients, **not** load-tested at 100,000 concurrent users.

At 100,000 concurrent fans, the first bottlenecks would be:
1. **Single-Process WebSocket Fan-Out & Memory**: Holding 100k open sockets and calling `send_json` per client from one Python event loop saturates CPU serialization and file descriptors.
   - *Fix*: Horizontal gateway pods behind L4/L7 load balancers, pre-serializing each ball payload once to JSON bytes before fan-out, and using Redis Pub/Sub (or NATS/Kafka) to shard broadcasts.
2. **Reconnection Storms**: If a gateway restarts, 100k clients reconnecting simultaneously with `?since=<seq>` will hammer the DB with replay queries.
   - *Fix*: Jittered exponential backoff on the client, caching the latest N balls in Redis Streams / Sorted Sets so replays hit memory instead of PostgreSQL, and read replicas.
3. **Database Write/Read Contention**: Recomputing full scorecards on every `GET /api/matches/demo` call under heavy invalidation traffic will overload PostgreSQL.
   - *Fix*: Cache computed `MatchDetail` snapshots in Redis invalidated per new `seq`, push state deltas over WebSocket instead of triggering REST refetches on every ball, and use PgBouncer connection pooling.
4. **AI Queue Backpressure & Rate Limits**: One LLM call per ball is O(1) per match (not per fan), so commentary scales well, but *Ask the Match* and chat moderation scale with active users and require Redis-backed distributed rate limiting, response caching for common questions, and bounded worker pools.
