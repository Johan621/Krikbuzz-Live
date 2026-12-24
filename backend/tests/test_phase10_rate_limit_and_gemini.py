import asyncio
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from app.ai.provider import GeminiProvider
from app.ai.service import AIService
from app.services.chat_service import SlidingWindowRateLimiter


def test_concurrent_chat_rate_limit_enforces_exact_cap(client, fan_auth):
    headers = {"Authorization": f"Bearer {fan_auth['token']}"}

    def _send(i: int) -> int:
        return client.post(
            "/api/matches/demo/chat",
            json={"text": f"Concurrent cheer {i}"},
            headers=headers,
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(_send, range(10)))

    assert statuses.count(201) == 5
    assert statuses.count(429) == 5


@pytest.mark.asyncio
async def test_redis_rate_limiter_uses_atomic_lua_and_falls_back():
    limiter = SlidingWindowRateLimiter(max_messages=5, window_seconds=10)
    calls = []

    class FakeRedis:
        def __init__(self, count_return=0, fail=False):
            self.count_return = count_return
            self.fail = fail

        async def eval(self, script, numkeys, key, now_ms, window_ms, max_msgs, member):
            calls.append((key, max_msgs))
            if self.fail:
                raise ConnectionError("Redis down")
            if self.count_return < max_msgs:
                self.count_return += 1
                return [1, 0]
            return [0, 4200]

    redis_ok = FakeRedis(count_return=4)
    allowed1, retry1 = await limiter.acquire_async("u1", redis_client=redis_ok)
    assert allowed1 is True and retry1 == 0.0
    allowed2, retry2 = await limiter.acquire_async("u1", redis_client=redis_ok)
    assert allowed2 is False and retry2 == 4.2
    assert calls[0][0] == "krikbuzz:rl:chat:u1"

    # Graceful fallback when Redis raises
    redis_down = FakeRedis(fail=True)
    allowed3, _ = await limiter.acquire_async("u2", redis_client=redis_down)
    assert allowed3 is True


@pytest.mark.asyncio
async def test_gemini_provider_header_parsing_and_error_handling(monkeypatch):
    captured = {}

    class MockResponse:
        def __init__(self, json_data, status_code=200):
            self._json = json_data
            self.status_code = status_code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=None, response=self)

        def json(self):
            return self._json

    class MockClient:
        def __init__(self, response=None, exc=None):
            self._response = response
            self._exc = exc

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            if self._exc:
                raise self._exc
            return self._response

    # 1. Valid response uses x-goog-api-key header (never query string)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda timeout: MockClient(
            response=MockResponse(
                {"candidates": [{"content": {"parts": [{"text": "Crisp drive for four!"}]}}]}
            )
        ),
    )
    p = GeminiProvider(api_key="test-key-123", model="gemini-2.0-flash", timeout=5.0)
    text = await p.generate("sys", "user")
    assert text == "Crisp drive for four!"
    assert "key=" not in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == "test-key-123"

    # 2. Empty candidates raises cleanly -> AIService falls back
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda timeout: MockClient(response=MockResponse({"candidates": []}))
    )
    svc = AIService(provider=p)
    fb = await svc.generate_commentary(
        {
            "over": 1,
            "ball": 1,
            "bowler": "J. Bumrah",
            "striker": "V. Kohli",
            "bat_runs": 6,
            "total_runs": 6,
            "extra_type": None,
            "is_wicket": False,
        }
    )
    assert fb.provider == "fallback"
    assert "SIX" in fb.text

    # 3. Timeout falls back cleanly
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda timeout: MockClient(exc=httpx.ReadTimeout("timeout"))
    )
    fb2 = await svc.generate_commentary(
        {
            "over": 1,
            "ball": 2,
            "bowler": "J. Bumrah",
            "striker": "V. Kohli",
            "bat_runs": 0,
            "total_runs": 0,
            "extra_type": None,
            "is_wicket": True,
            "wicket_type": "bowled",
            "dismissed_player": "V. Kohli",
        }
    )
    assert fb2.provider == "fallback"
    assert "WICKET" in fb2.text
