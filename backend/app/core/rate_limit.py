from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from threading import Lock

from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.redis import get_redis_client

_local_events: dict[str, deque[float]] = defaultdict(deque)
_local_lock = Lock()


def _identity(request: Request) -> str:
    """Signed-in users are limited per account; anonymous callers per client IP."""
    from app.api.deps import _token_from_request
    from app.core.security import decode_access_token

    token = _token_from_request(request)
    user_id = decode_access_token(token) if token else None
    if user_id is not None:
        return f"user:{user_id}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


def rate_limiter(name: str, limit_getter: Callable[[], int], detail: str) -> Callable[[Request], Awaitable[None]]:
    """Build a FastAPI dependency allowing `limit_getter()` calls per minute (Redis-backed, with in-process fallback)."""

    async def enforce(request: Request) -> None:
        identity = _identity(request)
        key = f"{name}-rate:{identity}"
        limit = limit_getter()
        try:
            client = get_redis_client()
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, 60)
            if count > limit:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail, headers={"Retry-After": "60"})
            return
        except HTTPException:
            raise
        except RedisError:
            pass

        now = time.monotonic()
        with _local_lock:
            events = _local_events[key]
            while events and now - events[0] >= 60:
                events.popleft()
            if len(events) >= limit:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail, headers={"Retry-After": "60"})
            events.append(now)

    return enforce


enforce_upload_rate_limit = rate_limiter("image-upload", lambda: settings.UPLOAD_RATE_LIMIT_PER_MINUTE, "Upload rate limit exceeded")
enforce_chat_rate_limit = rate_limiter("chat", lambda: settings.CHAT_RATE_LIMIT_PER_MINUTE, "You're sending messages too quickly. Please wait a moment.")
enforce_generation_rate_limit = rate_limiter("generation", lambda: settings.GENERATION_RATE_LIMIT_PER_MINUTE, "Recipe generation rate limit exceeded. Please wait a moment.")
