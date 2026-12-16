import base64
import hashlib
import hmac
import json
import time

import jwt
import pytest
from jwt import InvalidTokenError
from pydantic import SecretStr

from focusdive_api.core.jwt import LEEWAY_SECONDS, JwtTokenService
from focusdive_api.core.settings import settings

# 64 bytes: long enough for HS512, so PyJWT emits no InsecureKeyLengthWarning here.
TEST_SECRET = "test-only-jwt-secret-" + "x" * 43
assert len(TEST_SECRET) == 64


@pytest.fixture(autouse=True)
def _long_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "jwt_secret", SecretStr(TEST_SECRET))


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
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


def test_access_token_is_rejected_as_refresh(service) -> None:
    token = service.create_access_token(user_id="a@b.c")
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="refresh")


def test_token_without_type_is_rejected(service) -> None:
    now = int(time.time())
    token = _encode({"sub": "a@b.c", "iat": now, "exp": now + 60})
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


@pytest.mark.parametrize("missing", ["exp", "iat", "sub"])
def test_required_claims(service, missing) -> None:
    now = int(time.time())
    payload = {"type": "access", "sub": "a@b.c", "iat": now, "exp": now + 60}
    del payload[missing]
    with pytest.raises(InvalidTokenError):
        service.decode_token(_encode(payload), expected_type="access")


def test_expired_token_is_rejected(service) -> None:
    now = int(time.time())
    token = _encode({"type": "access", "sub": "a@b.c", "iat": now - 120, "exp": now - 60})
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _legacy_jose_token(payload: dict, secret: str) -> str:
    """Build a token byte-for-byte the way python-jose 3.x did (``jws._encode_header`` /
    ``_encode_payload``): header keys sorted, compact JSON, HMAC-SHA256 signature.

    python-jose is no longer installed, so the format is reproduced here with the stdlib.
    """
    header = _b64url(
        json.dumps({"typ": "JWT", "alg": "HS256"}, separators=(",", ":"), sort_keys=True).encode()
    )
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{header}.{body}".encode()
    signature = _b64url(hmac.new(secret.encode(), signing_input, hashlib.sha256).digest())
    return f"{header}.{body}.{signature}"


@pytest.mark.parametrize("token_type", ["access", "refresh"])
def test_tokens_issued_by_python_jose_still_decode(service, token_type) -> None:
    now = int(time.time())
    payload = {"type": token_type, "sub": "a@b.c", "iat": now, "exp": now + 60}
    token = _legacy_jose_token(payload, settings.jwt_secret.get_secret_value())
    assert service.decode_token(token, expected_type=token_type) == payload


def test_new_tokens_match_legacy_jose_format(service) -> None:
    """Tokens we issue now are interchangeable with the ones python-jose issued."""
    token = service.create_access_token(user_id="a@b.c")
    payload = jwt.decode(token, options={"verify_signature": False})
    assert token == _legacy_jose_token(payload, settings.jwt_secret.get_secret_value())


def test_wrong_secret_is_rejected(service) -> None:
    now = int(time.time())
    payload = {"type": "access", "sub": "a@b.c", "iat": now, "exp": now + 60}
    token = jwt.encode(payload, "a-different-secret-" + "y" * 45, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


@pytest.mark.parametrize("algorithm", ["HS384", "HS512"])
def test_other_algorithms_are_rejected(service, algorithm) -> None:
    now = int(time.time())
    payload = {"type": "access", "sub": "a@b.c", "iat": now, "exp": now + 60}
    token = jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=algorithm)
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


def test_unsigned_token_is_rejected(service) -> None:
    now = int(time.time())
    payload = {"type": "access", "sub": "a@b.c", "iat": now, "exp": now + 60}
    token = jwt.encode(payload, None, algorithm="none")
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")


def test_small_clock_skew_on_iat_is_tolerated(service) -> None:
    """PyJWT rejects a future ``iat``; a few seconds of drift between hosts must not."""
    now = int(time.time())
    iat = now + LEEWAY_SECONDS // 2
    token = _encode({"type": "access", "sub": "a@b.c", "iat": iat, "exp": now + 60})
    assert service.decode_token(token, expected_type="access")["sub"] == "a@b.c"


def test_iat_far_in_the_future_is_rejected(service) -> None:
    now = int(time.time())
    token = _encode({"type": "access", "sub": "a@b.c", "iat": now + 3600, "exp": now + 7200})
    with pytest.raises(InvalidTokenError):
        service.decode_token(token, expected_type="access")
