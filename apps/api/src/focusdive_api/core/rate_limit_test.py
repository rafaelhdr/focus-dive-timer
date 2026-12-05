import asyncio

import pytest

from focusdive_api.core import rate_limit
from focusdive_api.testing.fakes import FakeRedis


def test_hit_allows_up_to_limit_then_raises_429() -> None:
    redis = FakeRedis()

    async def run():
        for _ in range(3):
            await rate_limit.hit(redis, "k", limit=3, window_seconds=60)
        await rate_limit.hit(redis, "k", limit=3, window_seconds=60)

    with pytest.raises(rate_limit.RateLimitExceeded) as exc:
        asyncio.run(run())

    assert exc.value.status_code == 429
    assert exc.value.headers == {"Retry-After": "60"}
    assert redis.expirations["k"] == 60


def test_hit_with_zero_limit_is_disabled() -> None:
    redis = FakeRedis()

    async def run():
        for _ in range(10):
            await rate_limit.hit(redis, "k", limit=0, window_seconds=60)

    asyncio.run(run())
    assert "k" not in redis.data


def test_counter_without_ttl_is_rearmed() -> None:
    # If EXPIRE never ran, the key must not lock the user out forever.
    redis = FakeRedis()
    redis.data["k"] = "5"
    redis._attempts["k"] = 5

    with pytest.raises(rate_limit.RateLimitExceeded) as exc:
        asyncio.run(rate_limit.check(redis, "k", limit=5, window_seconds=120))

    assert exc.value.headers == {"Retry-After": "120"}
    assert redis.expirations["k"] == 120


def test_check_does_not_count() -> None:
    redis = FakeRedis()

    async def run():
        for _ in range(5):
            await rate_limit.check(redis, "k", limit=1, window_seconds=60)
        await rate_limit.record_failure(redis, "k", window_seconds=60)

    asyncio.run(run())
    with pytest.raises(rate_limit.RateLimitExceeded):
        asyncio.run(rate_limit.check(redis, "k", limit=1, window_seconds=60))
