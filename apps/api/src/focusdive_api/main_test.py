import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from focusdive_api.core.settings import Settings, settings
from focusdive_api.main import create_app

STAGING = "https://staging.focusdive.app"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "cors_origins", ["https://focusdive.app", STAGING])
    # No lifespan (no `with`), so no Mongo connection is attempted.
    return TestClient(create_app())


def preflight(client: TestClient, origin: str):
    return client.options(
        "/v1/users/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )


@pytest.mark.parametrize("origin", [STAGING, "chrome-extension://abcdefghijklmnop"])
def test_preflight_from_allowed_origin(client, origin):
    response = preflight(client, origin)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers


def test_disallowed_origin_gets_no_cors_headers(client):
    assert "access-control-allow-origin" not in preflight(client, "https://evil.example").headers

    response = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_simple_request_is_not_credentialed_and_exposes_retry_after(client):
    response = client.get("/health", headers={"Origin": STAGING})

    assert response.headers["access-control-allow-origin"] == STAGING
    assert "access-control-allow-credentials" not in response.headers
    assert response.headers["access-control-expose-headers"] == "Retry-After"


def test_cors_origins_env_is_comma_separated(monkeypatch):
    monkeypatch.setenv("FOCUSDIVE_CORS_ORIGINS", f"https://focusdive.app/, {STAGING}")

    assert Settings().cors_origins == ["https://focusdive.app", STAGING]  # type: ignore[call-arg]


@pytest.mark.parametrize("raw", ["", " , "])
def test_empty_cors_origins_env_is_rejected(monkeypatch, raw):
    monkeypatch.setenv("FOCUSDIVE_CORS_ORIGINS", raw)

    with pytest.raises(ValidationError, match="cors_origins is empty"):
        Settings()  # type: ignore[call-arg]
