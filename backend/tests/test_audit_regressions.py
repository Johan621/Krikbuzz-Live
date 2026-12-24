import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pydantic import ValidationError

from app.ai.provider import LLMProvider
from app.ai.service import AIService
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models.entities import Match
from app.simulator.engine import _reset_match_for_continuous_demo


def test_production_rejects_default_secrets():
    with pytest.raises(ValidationError):
        Settings(ENVIRONMENT="production")

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="a-very-strong-unique-production-secret-key-32+",
            ADMIN_PASSWORD="Admin@12345",
        )

    valid = Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="a-very-strong-unique-production-secret-key-32+",
        ADMIN_PASSWORD="Str0ng!ProdPassword99",
    )
    assert valid.ENVIRONMENT == "production"


def test_expired_jwt_rejected(client, fan_auth):
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": fan_auth["user"]["id"],
            "email": fan_auth["user"]["email"],
            "role": "fan",
            "name": fan_auth["user"]["name"],
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


def test_signup_prevents_admin_privilege_escalation(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "attacker@example.com",
            "password": "securepassword",
            "name": "Mallory",
            "role": "admin",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["user"]["role"] == "fan"

    token = resp.json()["token"]
    sim = client.post("/api/matches/demo/simulate", headers={"Authorization": f"Bearer {token}"})
    assert sim.status_code == 403


def test_demo_reset_preserves_monotonic_seq(client, admin_auth):
    r = client.post(
        "/api/matches/demo/simulate",
        json={"count": 5, "seed": 99},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    assert r.status_code == 200
    assert r.json()["balls"][-1]["seq"] == 5

    db = SessionLocal()
    try:
        match = db.query(Match).filter(Match.id == "demo").first()
        _reset_match_for_continuous_demo(db, match)
        db.commit()
        db.refresh(match)
        assert match.last_seq == 5
    finally:
        db.close()

    r2 = client.post(
        "/api/matches/demo/simulate",
        json={"count": 1, "seed": 100},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    assert r2.status_code == 200
    assert r2.json()["balls"][0]["seq"] == 6


@pytest.mark.asyncio
async def test_concurrent_simulator_steps_are_serialized(client, app):
    simulator = app.state.simulator
    results = await asyncio.gather(*(simulator.step("demo", seed=300 + i) for i in range(10)))
    seqs = sorted(r["seq"] for r in results)
    assert seqs == list(range(1, 11))


def test_concurrent_duplicate_predictions(client, fan_auth):
    headers = {"Authorization": f"Bearer {fan_auth['token']}"}

    def _submit(_):
        return client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 5, "bucket": "6-10"},
            headers=headers,
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(_submit, range(10)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 9


@pytest.mark.asyncio
async def test_ai_provider_failure_falls_back_gracefully():
    class BrokenProvider(LLMProvider):
        name = "broken"

        async def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
            raise TimeoutError("Upstream LLM timed out")

    svc = AIService(provider=BrokenProvider())
    res = await svc.generate_commentary(
        {
            "over": 1,
            "ball": 3,
            "bowler": "J. Bumrah",
            "striker": "V. Kohli",
            "bat_runs": 4,
            "total_runs": 4,
            "extra_type": None,
            "is_wicket": False,
        }
    )
    assert res.provider == "fallback"
    assert "FOUR" in res.text
    assert "J. Bumrah" in res.text
