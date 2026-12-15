import logging

from fastapi import Depends, HTTPException, WebSocket, WebSocketException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from redis.asyncio import Redis

from focusdive_api.core.jwt import TokenService, TokenType, get_token_service
from focusdive_api.core.redis import get_redis
from focusdive_api.core.settings import settings
from focusdive_api.core.ws_ticket import consume_ticket

logger = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=True)

WS_UNAUTHORIZED = 4401


def _subject_from(tokens: TokenService, token: str, expected_type: TokenType) -> str:
    try:
        payload = tokens.decode_token(token, expected_type=expected_type)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token") from None

    subject = payload.get("sub")
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid token")

    return str(subject)


async def get_current_subject(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    tokens: TokenService = Depends(get_token_service),
) -> str:
    """Subject of a valid **access** token. Refresh tokens are rejected."""
    return _subject_from(tokens, creds.credentials, "access")


async def get_refresh_subject(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    tokens: TokenService = Depends(get_token_service),
) -> str:
    """Subject of a valid **refresh** token. Only for ``/refresh-token``."""
    return _subject_from(tokens, creds.credentials, "refresh")


def _ws_unauthorized(reason: str) -> WebSocketException:
    return WebSocketException(code=WS_UNAUTHORIZED, reason=reason)


async def get_current_subject_ws(
    websocket: WebSocket,
    tokens: TokenService = Depends(get_token_service),
    redis: Redis = Depends(get_redis),
) -> str:
    """Authenticate a WebSocket handshake.

    In order of preference: ``?ticket=`` (single use, see ``core.ws_ticket``), an
    ``Authorization: Bearer`` header (non-browser clients), and the deprecated
    ``?token=`` while ``ws_allow_token_query`` is on.
    """
    ticket = websocket.query_params.get("ticket")
    if ticket:
        subject = await consume_ticket(redis, ticket)
        if not subject:
            raise _ws_unauthorized("Invalid ticket")
        return subject

    token = None
    auth = websocket.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        token = auth.split(" ", 1)[1]
    elif query_token := websocket.query_params.get("token"):
        if not settings.ws_allow_token_query:
            raise _ws_unauthorized("Token in URL is no longer accepted; use a ticket")
        # Never log the token itself; this tracks how many clients still use the old path.
        logger.warning("WS authenticated with deprecated ?token= query parameter")
        token = query_token

    if not token:
        raise _ws_unauthorized("Missing credentials")

    try:
        payload = tokens.decode_token(token, expected_type="access")
    except JWTError:
        raise _ws_unauthorized("Invalid token") from None
    subject = payload.get("sub")
    if not subject:
        raise _ws_unauthorized("Invalid token")
    return str(subject)
