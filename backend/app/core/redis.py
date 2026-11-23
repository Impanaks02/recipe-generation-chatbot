from __future__ import annotations

from typing import Optional

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

_client: Optional[Redis] = None


def get_redis_client() -> Redis:
    """Return the shared lazy Redis client; this does not connect until used."""
    global _client
    if _client is None:
        _client = Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2)
    return _client


async def redis_get(key: str) -> Optional[str]:
    return await get_redis_client().get(key)


async def redis_set(key: str, value: str, expires_in: int = 3600) -> None:
    await get_redis_client().set(key, value, ex=expires_in)


async def redis_delete(key: str) -> int:
    return await get_redis_client().delete(key)


async def redis_health_check() -> bool:
    try:
        return bool(await get_redis_client().ping())
    except RedisError:
        return False


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
