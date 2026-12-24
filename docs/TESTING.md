# Krikbuzz Live — Testing Guide

## Backend (Pytest — 22 tests)
```powershell
cd backend
.\.venv\Scripts\pytest -v
```
Covers:
- `tests/test_auth.py` — signup, duplicate email, login, wrong password, `/me`, RBAC on `/simulate`
- `tests/test_scoring_and_simulator.py` — illegal deliveries, run rate, extras, batter/bowler stats, monotonic deterministic simulator
- `tests/test_websocket.py` — replay ordering, zero duplicates, **50 simultaneous WebSocket clients**, replay/live buffer overtaking guard
- `tests/test_predictions.py` — exact/adjacent/non-adjacent scoring, DB unique constraint, auto-lock on over start, leaderboard update
- `tests/test_chat_and_ai.py` — moderation HTTP 422, rate limit 5/10s HTTP 429, grounded Ask the Match & out-of-scope refusal
- `tests/test_contract.py` — exact API contract from the challenge spec
- `tests/test_audit_regressions.py` — production secret validation, expired JWT, admin privilege escalation, demo reset monotonic `seq`, concurrent simulator & duplicate predictions, AI provider failure fallback
- `tests/test_phase10_rate_limit_and_gemini.py` — concurrent chat rate limit (`5 × 201`, `5 × 429`), Redis atomic Lua rate limiter + fallback, Gemini `x-goog-api-key` header parsing/error/timeout tests

## Frontend (Vitest + TypeScript + Build)
```powershell
cd frontend
npm test
npm run typecheck
npm run build
```

## Playwright E2E (optional install)
```powershell
cd frontend
npm install -D @playwright/test
npx playwright install chromium
npm run test:e2e
```
