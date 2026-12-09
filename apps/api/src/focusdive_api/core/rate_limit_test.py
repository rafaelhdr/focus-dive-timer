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
    assert exc.value.detail == {"message": "Too many attempts", "retry_after": 60}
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

    with pytest.raises(rate_limit.RateLimitExceeded) as exc:
        asyncio.run(rate_limit.hit(redis, "k", limit=5, window_seconds=120))

    assert exc.value.headers == {"Retry-After": "120"}
    assert redis.expirations["k"] == 120


def test_rate_limit_key_normalises_email() -> None:
    assert rate_limit.rate_limit_key("  Alice@Example.COM ") == "alice@example.com"


@pytest.mark.parametrize(
    ("failures", "expected"), [(0, 1), (1, 1), (2, 2), (3, 4), (10, 512), (11, 900), (50, 900)]
)
def test_backoff_seconds(failures, expected) -> None:
    assert rate_limit.backoff_seconds(failures, cap=900) == expected


def test_claim_attempt_admits_one_request_per_backoff() -> None:
    # Concurrent guesses cannot all slip through: the gate is claimed with SET NX.
    redis = FakeRedis()

    async def run():
        await rate_limit.claim_attempt(redis, "gate", "fail", cap=900)
        await rate_limit.claim_attempt(redis, "gate", "fail", cap=900)

    with pytest.raises(rate_limit.RateLimitExceeded):
        asyncio.run(run())


def test_record_failure_refreshes_window_and_sets_backoff() -> None:
    redis = FakeRedis()

    async def run():
        for _ in range(3):
            await rate_limit.record_failure(redis, "gate", "fail", window_seconds=3600, cap=900)

    asyncio.run(run())
    assert redis.data["fail"] == "3"
    assert redis.expirations["fail"] == 3600
    assert redis.expirations["gate"] == 4
