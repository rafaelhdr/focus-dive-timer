from fastapi import Depends, HTTPException, WebSocket, WebSocketException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from focusdive_api.core.jwt import TokenService, TokenType, get_token_service

bearer = HTTPBearer(auto_error=True)


def _subject_from(tokens: TokenService, token: str, expected_type: TokenType) -> str:
    try:
        payload = tokens.decode_token(token, expected_type=expected_type)
    except InvalidTokenError:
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


async def get_current_subject_ws(
    websocket: WebSocket,
    tokens: TokenService = Depends(get_token_service),
) -> str:
    token = websocket.query_params.get("token")

    if not token:
        auth = websocket.headers.get("authorization")
        if auth and auth.lower().startswith("bearer "):
            token = auth.split(" ", 1)[1]

    if not token:
        raise WebSocketException(code=4401, reason="Missing token")

    try:
        payload = tokens.decode_token(token, expected_type="access")
    except InvalidTokenError:
        raise WebSocketException(code=4401, reason="Invalid token") from None

    subject = payload.get("sub")
    if not subject:
        raise WebSocketException(code=4401, reason="Invalid token")
    return str(subject)
