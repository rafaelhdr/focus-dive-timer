"""SlackClient.auth_revoke against a fake Slack Web API (httpx.MockTransport)."""

import asyncio
import logging

import httpx
import pytest

from focusdive_api.core.settings import settings
from focusdive_api.services.slack import client as client_module
from focusdive_api.services.slack.client import SlackClient

TOKEN = "xoxp-revoke-me"


@pytest.fixture
def slack_api(monkeypatch):
    requests: list[httpx.Request] = []
    reply = {"status": 200, "json": {"ok": True, "revoked": True}}
    real_async_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(reply["status"], json=reply["json"])

    def async_client(*args, **kwargs) -> httpx.AsyncClient:
        return real_async_client(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(client_module.httpx, "AsyncClient", async_client)
    monkeypatch.setattr(settings, "debug", False)
    return requests, reply


def _revoke() -> bool:
    return asyncio.run(SlackClient().auth_revoke(user_token=TOKEN))


def test_revoke_calls_auth_revoke_with_the_token(slack_api) -> None:
    requests, _ = slack_api

    assert _revoke() is True
    (request,) = requests
    assert request.url.path == "/api/auth.revoke"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize(
    ("status", "body"),
    [(200, {"ok": False, "error": "invalid_auth"}), (500, {"ok": False})],
)
def test_revoke_failure_returns_false_and_logs_no_token(slack_api, caplog, status, body) -> None:
    _, reply = slack_api
    reply.update(status=status, json=body)

    with caplog.at_level(logging.WARNING):
        assert _revoke() is False

    assert "auth.revoke failed" in caplog.text
    assert TOKEN not in caplog.text


def test_network_error_returns_false_and_logs_no_token(monkeypatch, caplog) -> None:
    real_async_client = httpx.AsyncClient

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("slack unreachable", request=request)

    def async_client(*args, **kwargs) -> httpx.AsyncClient:
        assert kwargs.get("timeout")  # never wait forever on Slack
        return real_async_client(*args, transport=httpx.MockTransport(unreachable), **kwargs)

    monkeypatch.setattr(client_module.httpx, "AsyncClient", async_client)
    monkeypatch.setattr(settings, "debug", False)

    with caplog.at_level(logging.WARNING):
        assert _revoke() is False

    assert "auth.revoke failed: ConnectError" in caplog.text
    assert TOKEN not in caplog.text
