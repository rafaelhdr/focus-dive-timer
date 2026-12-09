from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

import jwt
from jwt import InvalidTokenError

from focusdive_api.core.settings import settings

# Clock-skew tolerance for ``exp`` and ``iat``. PyJWT rejects an ``iat`` in the future
# (python-jose did not), so a few seconds of drift between hosts must not log users out.
LEEWAY_SECONDS = 10

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


class TokenService(Protocol):
    def create_access_token(self, *, user_id: str) -> str: ...
    def create_refresh_token(self, *, user_id: str) -> str: ...
    def issue_token_pair(self, *, user_id: str) -> TokenPair: ...
    def decode_token(self, token: str, *, expected_type: TokenType) -> dict: ...


class JwtTokenService:
    def create_access_token(self, *, user_id: str) -> str:
        now = datetime.now(UTC)
        payload = {
            "type": "access",
            "sub": user_id,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=settings.jwt_access_exp_minutes)).timestamp()),
        }
        return jwt.encode(
            payload,
            settings.jwt_secret.get_secret_value(),
            algorithm=settings.jwt_algorithm,
        )

    def create_refresh_token(self, *, user_id: str) -> str:
        now = datetime.now(UTC)
        payload = {
            "type": "refresh",
            "sub": user_id,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(days=settings.jwt_refresh_exp_days)).timestamp()),
        }
        return jwt.encode(
            payload,
            settings.jwt_secret.get_secret_value(),
            algorithm=settings.jwt_algorithm,
        )

    def issue_token_pair(self, *, user_id: str) -> TokenPair:
        return TokenPair(
            access_token=self.create_access_token(user_id=user_id),
            refresh_token=self.create_refresh_token(user_id=user_id),
        )

    def decode_token(self, token: str, *, expected_type: TokenType) -> dict:
        """Verify signature and expiry, and that the token is of ``expected_type``.

        Raises ``InvalidTokenError`` otherwise, so a refresh token can never be used as an
        access token (or the other way round).
        """
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub"]},
            leeway=LEEWAY_SECONDS,
        )
        if payload.get("type") != expected_type:
            raise InvalidTokenError("Unexpected token type")
        return payload


def get_token_service() -> JwtTokenService:
    return JwtTokenService()
