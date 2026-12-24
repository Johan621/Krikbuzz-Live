# Krikbuzz Live — Key Engineering Decisions

1. **Dual DB Support (PostgreSQL prod / SQLite local)**: Docker Compose and production use PostgreSQL via `DATABASE_URL`. Local development without Docker defaults to SQLite with WAL mode and `FOREIGN KEYS = ON` so every constraint works out of the box.
2. **Redis Pub/Sub with Single-Instance Fallback**: Multi-instance deployments synchronize WebSocket broadcasts over Redis pattern channel `krikbuzz:match:*`. When `REDIS_URL` is unset/unreachable locally, `PubSubBroker` logs the fallback and routes locally.
3. **bcrypt directly (no passlib)**: Avoids passlib/bcrypt incompatibility on Python 3.12–3.14 while retaining strong adaptive password hashing.
4. **Gemini via `httpx` REST client**: Avoids heavy SDK version drift, gives strict timeout control (`AI_TIMEOUT_SECONDS`), and plugs cleanly into `LLMProvider` abstraction.
5. **Fast Deterministic Safety + Optional LLM Moderation**: Abusive chat is blocked immediately with HTTP 422 even when the LLM provider is unavailable or slow, without consuming the user's 5/10s valid message quota.
6. **Watermarked Replay-then-Live WS Sync**: Registers client buffer *before* querying DB, ensuring zero gaps, zero duplicate deliveries, and strict ascending `seq` ordering.
