"""Redis-backed rate limits: fixed windows for /login, backoff for /verify."""

from fastapi import HTTPException, status
from redis.asyncio import Redis


class RateLimitExceeded(HTTPException):
    def __init__(self, retry_after: int) -> None:
        retry_after = max(1, int(retry_after))
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            # Body carries retry_after too: the clients read the parsed JSON body.
            detail={"message": "Too many attempts", "retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit_key(email: str) -> str:
    """Normalise an email for rate-limit keys only (not for identity)."""
    return email.strip().lower()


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


def backoff_seconds(failures: int, cap: int) -> int:
    """1s, 2s, 4s, ... after each consecutive failure, capped at ``cap``."""
    if failures <= 0:
        return 1
    return min(2 ** (failures - 1), cap)


async def claim_attempt(redis: Redis, gate_key: str, failures_key: str, *, cap: int) -> None:
    """Allow one attempt per backoff period; raise 429 while the gate is closed.

    ``SET NX`` makes this atomic, so concurrent requests cannot all slip through
    before the first failure is recorded.
    """
    failures = int(await redis.get(failures_key) or 0)
    acquired = await redis.set(gate_key, "1", ex=backoff_seconds(failures, cap), nx=True)
    if not acquired:
        raise RateLimitExceeded(await _retry_after(redis, gate_key, 1))


async def record_failure(
    redis: Redis, gate_key: str, failures_key: str, *, window_seconds: int, cap: int
) -> None:
    """Count a failure and close the gate for the next backoff period.

    The failure count expires ``window_seconds`` after the *last* failure, so a
    steady attacker keeps the maximum backoff.
    """
    failures = await redis.incr(failures_key)
    await redis.expire(failures_key, window_seconds)
    await redis.set(gate_key, "1", ex=backoff_seconds(failures, cap))
