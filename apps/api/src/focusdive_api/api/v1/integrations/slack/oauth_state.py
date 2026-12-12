"""OAuth ``state`` for the Slack connect flow (CSRF protection, finding A8).

Without it, an attacker can send a logged-in victim to ``/slack/connect?code=<attacker's code>``
and bind the attacker's Slack account to the victim's FocusDive account.

- ``issue`` returns 256 random bits (``secrets.token_urlsafe(32)``) for the logged-in user.
  Redis stores it under ``sha256(state)`` with ``sha256(subject)`` as the value and a short TTL,
  so neither the state nor the email appears in a Redis key or value.
- ``consume`` is single use: the key is deleted on the first attempt, whether it matches or not.
  Only the caller whose ``DEL`` removed the key can succeed, so two racing requests cannot both
  use one state. The bound user is compared in constant time.
- Nothing here logs the state, the code or any token.
"""

import hashlib
import hmac
import secrets

from fastapi import Depends
from pydantic import BaseModel
from redis.asyncio import Redis

from focusdive_api.core.redis import get_redis

STATE_TTL_SECONDS = 600
MAX_STATE_LENGTH = 128
_KEY_PREFIX = "slack_oauth_state:"


class SlackOAuthStateOut(BaseModel):
    state: str
    expires_in: int


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class OAuthStateStore:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def issue(self, subject: str) -> SlackOAuthStateOut:
        state = secrets.token_urlsafe(32)
        await self.redis.set(_KEY_PREFIX + _digest(state), _digest(subject), ex=STATE_TTL_SECONDS)
        return SlackOAuthStateOut(state=state, expires_in=STATE_TTL_SECONDS)

    async def consume(self, state: str | None, subject: str) -> bool:
        """True only for an unexpired state issued to ``subject`` and not used before."""
        if not state or len(state) > MAX_STATE_LENGTH:
            return False
        key = _KEY_PREFIX + _digest(state)
        bound_subject = await self.redis.get(key)
        if not bound_subject or not await self.redis.delete(key):
            return False
        return hmac.compare_digest(bound_subject, _digest(subject))


def get_oauth_state_store(redis: Redis = Depends(get_redis)) -> OAuthStateStore:
    return OAuthStateStore(redis)
