"""Slack OAuth ``state``: CSRF protection for the connect callback (finding A8)."""

import asyncio

import pytest

from focusdive_api.api.v1.integrations.slack.oauth_state import (
    MAX_STATE_LENGTH,
    STATE_TTL_SECONDS,
    OAuthStateStore,
)
from focusdive_api.testing.fakes import FakeRedis

ALICE = "alice@focusdive.app"
MALLORY = "mallory@focusdive.app"


@pytest.fixture
def redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def store(redis) -> OAuthStateStore:
    return OAuthStateStore(redis)  # type: ignore[arg-type]


def _issue(store: OAuthStateStore, subject: str = ALICE) -> str:
    return asyncio.run(store.issue(subject)).state


def _consume(store: OAuthStateStore, state: str | None, subject: str = ALICE) -> bool:
    return asyncio.run(store.consume(state, subject))


def test_state_is_random_and_long(store) -> None:
    states = {_issue(store) for _ in range(20)}
    assert len(states) == 20
    assert all(len(s) >= 43 for s in states)  # 32 random bytes, base64url


def test_state_is_accepted_once_for_its_user(store) -> None:
    state = _issue(store)

    assert _consume(store, state) is True
    assert _consume(store, state) is False


def test_state_of_another_user_is_rejected_and_burned(store) -> None:
    # Login CSRF: Mallory's own state cannot complete a connect in Alice's session.
    state = _issue(store, MALLORY)

    assert _consume(store, state, ALICE) is False
    assert _consume(store, state, MALLORY) is False


@pytest.mark.parametrize("state", [None, "", "forged-state", "x" * (MAX_STATE_LENGTH + 1)])
def test_missing_forged_or_oversized_state_is_rejected(store, state) -> None:
    _issue(store)
    assert _consume(store, state) is False


def test_redis_holds_no_state_or_email_and_expires(store, redis) -> None:
    state = _issue(store)

    ((key, value),) = redis.data.items()
    assert state not in key and state not in value
    assert ALICE not in key and ALICE not in value
    assert redis.expirations[key] == STATE_TTL_SECONDS


def test_expired_state_is_rejected(store, redis) -> None:
    state = _issue(store)
    redis.data.clear()  # what the TTL does

    assert _consume(store, state) is False


class TestConnectRoute:
    def _headers(self, ctx, user_id: str = "user_123") -> dict:
        return {"Authorization": f"Bearer {ctx.tokens.create_access_token(user_id=user_id)}"}

    def _state(self, ctx, user_id: str = "user_123") -> str:
        res = ctx.client.post(
            "/v1/integrations/slack/oauth-state", headers=self._headers(ctx, user_id)
        )
        assert res.status_code == 200
        assert res.json()["expires_in"] == STATE_TTL_SECONDS
        return res.json()["state"]

    def _connect(self, ctx, state: str | None, user_id: str = "user_123"):
        body = {"code": "good-code"} if state is None else {"code": "good-code", "state": state}
        return ctx.client.post(
            "/v1/integrations/slack/connect", json=body, headers=self._headers(ctx, user_id)
        )

    def test_oauth_state_requires_auth(self, ctx) -> None:
        assert ctx.client.post("/v1/integrations/slack/oauth-state").status_code in (401, 403)

    def test_valid_state_connects(self, ctx) -> None:
        res = self._connect(ctx, self._state(ctx))

        assert res.status_code == 200
        assert ctx.slack.exchange_calls == ["good-code"]

    @pytest.mark.parametrize("state", [None, "forged-state"])
    def test_missing_or_forged_state_never_reaches_slack(self, ctx, state) -> None:
        res = self._connect(ctx, state)

        assert res.status_code == 400
        assert res.json() == {"detail": "Invalid OAuth state"}
        assert ctx.slack.exchange_calls == []

    def test_state_cannot_be_replayed(self, ctx) -> None:
        state = self._state(ctx)
        assert self._connect(ctx, state).status_code == 200

        assert self._connect(ctx, state).status_code == 400
        assert ctx.slack.exchange_calls == ["good-code"]

    def test_state_issued_to_another_user_is_rejected(self, ctx) -> None:
        state = self._state(ctx, user_id="attacker@focusdive.app")

        assert self._connect(ctx, state, user_id="user_123").status_code == 400
        assert ctx.slack.exchange_calls == []
