# Krikbuzz Live

A production-quality, real-time AI-powered cricket match centre built with **Next.js + TypeScript**, **FastAPI**, **SQLAlchemy**, **Redis Pub/Sub**, and **Gemini AI** (with deterministic grounded fallbacks).

## Features
- **Authentication & RBAC (M1)**: JWT auth, bcrypt hashing, `fan` and `admin` roles, admin-only `/api/matches/:id/simulate`.
- **Live Match Feed & Scoring Engine (M2)**: Monotonic `seq` per match, legal vs illegal deliveries, batters/bowlers stats, run rate, extras, continuous `demo` match simulator.
- **Real-Time WebSocket Sync & Replay (M3)**: `/ws?matchId=demo&since=<seq>` with watermarked replay-then-live buffering, zero duplicates, heartbeat, exponential backoff reconnect, and Redis Pub/Sub (with single-instance fallback).
- **Predictions & Leaderboard (M4)**: Next-over buckets (`0-5`, `6-10`, `11+`), one per fan per over, DB unique constraint, auto-lock on over start, exact (10 pts) / adjacent (3 pts) / miss (0 pts) scoring, live leaderboard.
- **Moderated Fan Chat (M5)**: Real-time broadcast, persistence, 5 msgs / 10s rate limit (HTTP 429), abusive message rejection (HTTP 422).
- **Grounded AI Features (M6)**: Async non-blocking ball commentary, DB-grounded *Ask the Match* Q&A (refuses unrecorded data), and AI innings summaries.

## Quick Start (Local — Windows PowerShell)

### 1. Environment Configuration
Copy `.env.example` to `backend/.env` and replace placeholder secrets (`JWT_SECRET_KEY`, `ADMIN_PASSWORD`, and optional `GEMINI_API_KEY`):
```powershell
Copy-Item .env.example backend\.env
```
Configure the seeded admin account using these variables in `backend/.env`:
- `ADMIN_EMAIL` (default: `admin@krikbuzz.live`)
- `ADMIN_PASSWORD` (**required unique strong password in production**)
- `ADMIN_NAME` (default: `Krikbuzz Admin`)

### 2. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:3000.

### 4. Docker Compose (PostgreSQL + Redis + Backend + Frontend)
Ensure `backend/.env` exists (step 1). Optionally set `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` in your shell or root `.env` to override local defaults.
```powershell
docker compose up --build -d
# Optional multi-instance mode (adds backend-2 on port 8001 sharing Postgres & Redis):
docker compose --profile scale up --build -d
```

## Documentation
- [PRODUCTION_AUDIT.md](PRODUCTION_AUDIT.md) — Phase 9–11 audit report, reconciled verification status, requirements matrix (M1–M7, G1–G2) & benchmarks
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — system design & walkthrough answers (replay, AI grounding, 100k scale)
- [API.md](docs/API.md) — REST & WebSocket contract
- [DATABASE.md](docs/DATABASE.md) — relational schema & constraints
- [DECISIONS.md](docs/DECISIONS.md) — key technical tradeoffs
- [TESTING.md](docs/TESTING.md) — test execution guide (Pytest, Vitest, Playwright)
