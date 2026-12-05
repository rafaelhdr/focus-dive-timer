import time

import pytest
from jose import JWTError, jwt

from focusdive_api.core.jwt import JwtTokenService
from focusdive_api.core.settings import settings


def _encode(payload: dict) -> str:
    return jwt.encode(
        payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )


@pytest.fixture
def service() -> JwtTokenService:
    return JwtTokenService()


def test_access_token_decodes_as_access(service) -> None:
    token = service.create_access_token(user_id="a@b.c")
    payload = service.decode_token(token, expected_type="access")
    assert payload["sub"] == "a@b.c"
    assert payload["type"] == "access"


def test_refresh_token_decodes_as_refresh(service) -> None:
    token = service.create_refresh_token(user_id="a@b.c")
    assert service.decode_token(token, expected_type="refresh")["sub"] == "a@b.c"


def test_refresh_token_is_rejected_as_access(service) -> None:
    token = service.create_refresh_token(user_id="a@b.c")
    with pytest.raises(JWTError):
        service.decode_token(token, expected_type="access")


def test_access_token_is_rejected_as_refresh(service) -> None:
    token = service.create_access_token(user_id="a@b.c")
    with pytest.raises(JWTError):
        service.decode_token(token, expected_type="refresh")


def test_token_without_type_is_rejected(service) -> None:
    now = int(time.time())
    token = _encode({"sub": "a@b.c", "iat": now, "exp": now + 60})
    with pytest.raises(JWTError):
        service.decode_token(token, expected_type="access")


@pytest.mark.parametrize("missing", ["exp", "iat", "sub"])
def test_required_claims(service, missing) -> None:
    now = int(time.time())
    payload = {"type": "access", "sub": "a@b.c", "iat": now, "exp": now + 60}
    del payload[missing]
    with pytest.raises(JWTError):
        service.decode_token(_encode(payload), expected_type="access")


def test_expired_token_is_rejected(service) -> None:
    now = int(time.time())
    token = _encode({"type": "access", "sub": "a@b.c", "iat": now - 120, "exp": now - 60})
    with pytest.raises(JWTError):
        service.decode_token(token, expected_type="access")
