import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from app.core.config import get_settings

logger = logging.getLogger("krikbuzz.websocket.pubsub")
settings = get_settings()

EventCallback = Callable[[str, dict], Awaitable[None]]


class PubSubBroker:
    """
    Redis Pub/Sub broker for multi-instance WebSocket fan-out, with an automatic
    single-instance in-memory fallback when REDIS_URL is unset or unreachable.
    """

    def __init__(self, redis_url: str = ""):
        self.redis_url = redis_url
        self._callback: EventCallback | None = None
        self._redis = None
        self._pubsub = None
        self._listener_task: asyncio.Task | None = None
        self._running: bool = False
        self.mode: str = "memory"

    @property
    def redis_client(self):
        return self._redis if self.mode == "redis" else None

    async def start(self, callback: EventCallback) -> None:
        self._callback = callback
        self._running = True
        if not self.redis_url:
            self.mode = "memory"
            logger.info("PubSub running in single-instance memory mode (REDIS_URL not set)")
            return

        await self._connect_redis()

    async def _connect_redis(self) -> bool:
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(self.redis_url, decode_responses=True)
            await client.ping()
            pubsub = client.pubsub()
            await pubsub.psubscribe("krikbuzz:match:*")
            self._redis = client
            self._pubsub = pubsub
            self.mode = "redis"
            if self._listener_task is None or self._listener_task.done():
                self._listener_task = asyncio.create_task(self._listen(), name="redis-pubsub-listener")
            logger.info("PubSub connected to Redis at %s", self.redis_url)
            return True
        except Exception as exc:
            logger.warning("Redis unavailable (%s); falling back to single-instance memory mode", exc)
            self._redis = None
            self._pubsub = None
            self.mode = "memory"
            return False

    async def stop(self) -> None:
        self._running = False
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
            self._listener_task = None
        if self._pubsub:
            await self._pubsub.close()
            self._pubsub = None
        if self._redis:
            await self._redis.close()
            self._redis = None

    async def publish(self, match_id: str, event: dict) -> None:
        if self.mode == "redis" and self._redis is not None:
            try:
                await self._redis.publish(f"krikbuzz:match:{match_id}", json.dumps(event, default=str))
                return
            except Exception as exc:
                logger.warning("Redis publish failed (%s); delivering locally", exc)
        if self._callback:
            await self._callback(match_id, event)

    async def _listen(self) -> None:
        backoff = 1.0
        while self._running:
            if self._pubsub is None:
                connected = await self._connect_redis()
                if not connected:
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 15.0)
                    continue
            try:
                async for message in self._pubsub.listen():
                    if not self._running:
                        break
                    if message.get("type") != "pmessage":
                        continue
                    channel = str(message.get("channel", ""))
                    match_id = channel.split("krikbuzz:match:", 1)[-1]
                    raw = message.get("data")
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if self._callback:
                        await self._callback(match_id, event)
                backoff = 1.0
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Redis pubsub listener disconnected; reconnecting in %.1fs", backoff)
                self._pubsub = None
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 15.0)
