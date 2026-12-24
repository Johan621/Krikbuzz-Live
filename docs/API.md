# Krikbuzz Live — API Contract

Base URL (local): `http://localhost:8000`
WebSocket URL (local): `ws://localhost:8000/ws?matchId=<id>&since=<seq>`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/api/health` | Public | Returns `{"status":"ok"}` |
| `POST` | `/api/auth/signup` | Public | Register fan account (`email`, `password`, `name`) -> `{"token","user"}` |
| `POST` | `/api/auth/login` | Public | Login (`email`, `password`) -> `{"token","user"}` |
| `GET` | `/api/auth/me` | Bearer | Current authenticated user |
| `GET` | `/api/matches` | Public | List matches including `demo` |
| `GET` | `/api/matches/:id` | Public | Full match detail, batters, bowlers, over summaries |
| `GET` | `/api/matches/:id/balls?since=<seq>` | Public | Missed deliveries in ascending `seq` -> `{"balls":[...]}` |
| `GET` | `/api/matches/:id/summary` | Public | Stored AI innings summaries |
| `POST` | `/api/matches/:id/simulate` | Admin | Manually generate `count` balls (optional `seed`) |
| `POST` | `/api/matches/:id/predictions` | Bearer | Submit prediction `{"innings":1,"over":5,"bucket":"6-10"}` |
| `GET` | `/api/matches/:id/predictions/me` | Bearer | Current user's prediction history |
| `GET` | `/api/matches/:id/leaderboard` | Optional | Live prediction leaderboard |
| `GET` | `/api/matches/:id/chat` | Public | Recent approved fan chat messages |
| `POST` | `/api/matches/:id/chat` | Bearer | Post chat message `{"text":"..."}` (5/10s limit; HTTP 422 if abusive) |
| `POST` | `/api/matches/:id/ask` | Public | Grounded AI Q&A `{"question":"..."}` -> `{"answer":"..."}` |
| `WS` | `/ws?matchId=<id>&since=<seq>` | Public | Replays missed balls then streams live `ball`, `commentary`, `chat`, `leaderboard_update` |
