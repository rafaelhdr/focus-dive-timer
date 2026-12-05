"""Fixed-window rate limits backed by Redis counters."""

from fastapi import HTTPException, status
from redis.asyncio import Redis


class RateLimitExceeded(HTTPException):
    def __init__(self, retry_after: int, detail: str = "Too many requests") -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers={"Retry-After": str(retry_after)},
        )


async def _retry_after(redis: Redis, key: str, window_seconds: int) -> int:
    ttl = await redis.ttl(key)
    if ttl is None or ttl < 0:
        # The counter has no expiry (e.g. the process died between INCR and
        # EXPIRE). Re-arm it so the key cannot lock someone out forever.
        await redis.expire(key, window_seconds)
        return window_seconds
    return int(ttl)


async def hit(redis: Redis, key: str, *, limit: int, window_seconds: int) -> None:
    """Count one request against ``key``. Raise 429 once ``limit`` is exceeded.

    ``limit <= 0`` disables the limit.
    """
    if limit <= 0:
        return
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        raise RateLimitExceeded(await _retry_after(redis, key, window_seconds))


async def record_failure(redis: Redis, key: str, *, window_seconds: int) -> None:
    """Count one failure against ``key``; pair with :func:`check`."""
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)


async def check(redis: Redis, key: str, *, limit: int, window_seconds: int) -> None:
    """Raise 429 if ``key`` has already reached ``limit``, without counting."""
    if limit <= 0:
        return
    raw = await redis.get(key)
    if raw is not None and int(raw) >= limit:
        raise RateLimitExceeded(await _retry_after(redis, key, window_seconds))
