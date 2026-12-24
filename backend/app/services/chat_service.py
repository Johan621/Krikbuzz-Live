import logging
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.ai.service import AIService
from app.core.config import get_settings
from app.models.entities import ChatMessage, Match, User
from app.schemas.schemas import ChatMessageOut

logger = logging.getLogger("krikbuzz.chat")
settings = get_settings()

# Atomic Redis Lua sliding-window rate limiter.
# Returns {1, 0} when allowed (and records the request), or {0, retry_after_ms} when rejected.
_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_msgs = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now_ms - window_ms)
local count = redis.call('ZCARD', key)
if count >= max_msgs then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if oldest[2] then
        retry_ms = math.max(100, window_ms - (now_ms - tonumber(oldest[2])))
    end
    return {0, retry_ms}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms + 1000)
return {1, 0}
"""


class SlidingWindowRateLimiter:
    """
    Distributed Redis-backed sliding-window rate limiter (atomic Lua script on Sorted Set)
    with a thread-safe in-memory fallback for single-instance local development.
    """

    def __init__(self, max_messages: int, window_seconds: int):
        self.max_messages = max_messages
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _memory_check(self, key: str, record_if_allowed: bool) -> tuple[bool, float]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_messages:
                retry_after = max(0.1, round(self.window_seconds - (now - q[0]), 1))
                return False, retry_after
            if record_if_allowed:
                q.append(now)
            return True, 0.0

    def is_allowed(self, key: str) -> tuple[bool, float]:
        return self._memory_check(key, record_if_allowed=False)

    def record(self, key: str) -> None:
        with self._lock:
            self._buckets[key].append(time.monotonic())

    async def check_async(self, key: str, redis_client=None) -> tuple[bool, float]:
        if redis_client is not None:
            redis_key = f"krikbuzz:rl:chat:{key}"
            now_ms = int(time.time() * 1000)
            window_ms = self.window_seconds * 1000
            try:
                await redis_client.zremrangebyscore(redis_key, "-inf", now_ms - window_ms)
                count = await redis_client.zcard(redis_key)
                if count >= self.max_messages:
                    oldest = await redis_client.zrange(redis_key, 0, 0, withscores=True)
                    retry_ms = window_ms
                    if oldest:
                        retry_ms = max(100, window_ms - (now_ms - int(oldest[0][1])))
                    return False, round(retry_ms / 1000.0, 1)
                return True, 0.0
            except Exception as exc:
                logger.warning("Redis rate-limit check failed (%s); using in-memory fallback", exc)
        return self._memory_check(key, record_if_allowed=False)

    async def acquire_async(self, key: str, redis_client=None) -> tuple[bool, float]:
        if redis_client is not None:
            redis_key = f"krikbuzz:rl:chat:{key}"
            now_ms = int(time.time() * 1000)
            window_ms = self.window_seconds * 1000
            member = f"{now_ms}-{uuid.uuid4().hex[:8]}"
            try:
                result = await redis_client.eval(
                    _REDIS_SLIDING_WINDOW_LUA,
                    1,
                    redis_key,
                    now_ms,
                    window_ms,
                    self.max_messages,
                    member,
                )
                allowed = int(result[0]) == 1
                retry_after = round(float(result[1]) / 1000.0, 1) if not allowed else 0.0
                return allowed, retry_after
            except Exception as exc:
                logger.warning("Redis rate-limit acquire failed (%s); using in-memory fallback", exc)
        return self._memory_check(key, record_if_allowed=True)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


chat_rate_limiter = SlidingWindowRateLimiter(
    max_messages=settings.CHAT_RATE_LIMIT_MAX_MESSAGES,
    window_seconds=settings.CHAT_RATE_LIMIT_WINDOW_SECONDS,
)


def chat_to_out(msg: ChatMessage) -> ChatMessageOut:
    return ChatMessageOut(
        id=msg.id,
        match_id=msg.match_id,
        user_id=msg.user_id,
        user_name=msg.user_name,
        user_role=msg.user_role,
        text=msg.text,
        moderation_status=msg.moderation_status,
        created_at=msg.created_at,
    )


async def post_chat_message(
    db: Session,
    match_id: str,
    user: User,
    text: str,
    ai_service: AIService,
    redis_client=None,
) -> ChatMessageOut:
    cleaned = text.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Message cannot be empty",
        )

    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    allowed, retry_after = await chat_rate_limiter.check_async(f"{user.id}", redis_client=redis_client)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: max {settings.CHAT_RATE_LIMIT_MAX_MESSAGES} messages per {settings.CHAT_RATE_LIMIT_WINDOW_SECONDS} seconds. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    moderation = await ai_service.moderate_chat(cleaned)
    if not moderation.allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=moderation.reason or "Message rejected by moderation policy",
        )

    allowed, retry_after = await chat_rate_limiter.acquire_async(f"{user.id}", redis_client=redis_client)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: max {settings.CHAT_RATE_LIMIT_MAX_MESSAGES} messages per {settings.CHAT_RATE_LIMIT_WINDOW_SECONDS} seconds. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    msg = ChatMessage(
        match_id=match_id,
        user_id=user.id,
        user_name=user.name,
        user_role=user.role,
        text=cleaned,
        moderation_status="approved",
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return chat_to_out(msg)


def get_chat_history(db: Session, match_id: str, limit: int = 80) -> list[ChatMessageOut]:
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.match_id == match_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    return [chat_to_out(m) for m in reversed(rows)]
