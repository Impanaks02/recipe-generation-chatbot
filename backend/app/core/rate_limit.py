from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.redis import get_redis_client

_local_events: dict[str, deque[float]] = defaultdict(deque)
_local_lock = Lock()


async def enforce_upload_rate_limit(request: Request) -> None:
    """Limit uploads per connected client IP; fall back to an in-process window if Redis is down."""
    identity = request.client.host if request.client else "unknown"
    key = f"image-upload-rate:{identity}"
    limit = settings.UPLOAD_RATE_LIMIT_PER_MINUTE
    try:
        client = get_redis_client()
        count = await client.incr(key)
        if count == 1:
            await client.expire(key, 60)
        if count > limit:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Upload rate limit exceeded")
        return
    except HTTPException:
        raise
    except RedisError:
        pass

    now = time.monotonic()
    with _local_lock:
        events = _local_events[identity]
        while events and now - events[0] >= 60:
            events.popleft()
        if len(events) >= limit:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Upload rate limit exceeded")
        events.append(now)
