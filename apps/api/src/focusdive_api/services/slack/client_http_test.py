"""SlackClient against a fake Slack Web API (httpx.MockTransport): no network, real requests."""

import asyncio
import json

import httpx
import pytest

from focusdive_api.core.settings import settings
from focusdive_api.services.slack import client as client_module
from focusdive_api.services.slack.client import SlackClient


class FakeSlackApi:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status_code = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status_code, json={"ok": self.status_code == 200})

    def by_method(self, method: str) -> httpx.Request:
        return next(r for r in self.requests if r.url.path == f"/api/{method}")


@pytest.fixture
def slack_api(monkeypatch) -> FakeSlackApi:
    api = FakeSlackApi()
    real_async_client = httpx.AsyncClient

    def async_client(*args, **kwargs) -> httpx.AsyncClient:
        return real_async_client(*args, transport=httpx.MockTransport(api), **kwargs)

    monkeypatch.setattr(client_module.httpx, "AsyncClient", async_client)
    monkeypatch.setattr(settings, "debug", False)
    return api


def _start(**overrides) -> bool:
    kwargs = {
        "user_reference": "u1",
        "duration_minutes": 25,
        "user_token": "xoxp-1",
        "dnd_text": "Deep work",
        "dnd_emoji": ":brain:",
    } | overrides
    return asyncio.run(SlackClient().dnd_start(**kwargs))


def test_dnd_start_sets_status_and_snoozes(slack_api) -> None:
    assert _start() is True

    profile = slack_api.by_method("users.profile.set")
    assert profile.headers["authorization"] == "Bearer xoxp-1"
    assert json.loads(profile.content)["profile"] == {
        "status_text": "Deep work",
        "status_emoji": ":brain:",
        "status_expiration": 0,
    }

    snooze = slack_api.by_method("dnd.setSnooze")
    assert snooze.headers["authorization"] == "Bearer xoxp-1"
    assert snooze.content == b"num_minutes=25"


def test_dnd_end_clears_status_and_ends_dnd(slack_api) -> None:
    assert asyncio.run(SlackClient().dnd_end(user_reference="u1", user_token="xoxp-1")) is True

    profile = slack_api.by_method("users.profile.set")
    assert json.loads(profile.content)["profile"] == {
        "status_text": "",
        "status_emoji": "",
        "status_expiration": 0,
    }
    assert slack_api.by_method("dnd.endDnd").headers["authorization"] == "Bearer xoxp-1"


def test_http_error_returns_false(slack_api) -> None:
    slack_api.status_code = 500

    assert _start() is False
    assert asyncio.run(SlackClient().dnd_end(user_reference="u1", user_token="xoxp-1")) is False


def test_debug_mode_makes_no_requests(slack_api, monkeypatch) -> None:
    monkeypatch.setattr(settings, "debug", True)

    assert _start() is True
    assert asyncio.run(SlackClient().dnd_end(user_reference="u1", user_token="xoxp-1")) is True
    assert slack_api.requests == []
