import asyncio
import logging

import httpx

from focusdive_api.services.slack import client as slack_client_module
from focusdive_api.services.slack.client import SlackClient
from focusdive_api.services.slack.service import SlackService

USER_TOKEN = "xoxp-fake-user-token-for-tests"
BOT_TOKEN = "xoxb-fake-bot-token-for-tests"

OAUTH_RESPONSE = {
    "ok": True,
    "access_token": BOT_TOKEN,
    "token_type": "bot",
    "team": {"id": "T123", "name": "Team"},
    "authed_user": {"id": "U123", "access_token": USER_TOKEN, "token_type": "user"},
}


def test_exchange_code_for_token_does_not_log_tokens(caplog) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=OAUTH_RESPONSE))

    async def run():
        async with httpx.AsyncClient(transport=transport) as http_client:
            service = SlackService(slack_client=SlackClient(), http_client=http_client)
            return await service.exchange_code_for_token("code-123")

    with caplog.at_level(logging.DEBUG):
        result = asyncio.run(run())

    assert result["authed_user"]["access_token"] == USER_TOKEN
    assert USER_TOKEN not in caplog.text
    assert BOT_TOKEN not in caplog.text
    assert "team_id=T123" in caplog.text


def test_dnd_failure_logs_status_not_body(caplog, monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # Echo the credential back, as an error page might.
        return httpx.Response(
            400,
            json={"ok": False, "error": "invalid_auth", "echo": request.headers["Authorization"]},
        )

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        slack_client_module.httpx,
        "AsyncClient",
        lambda: real_async_client(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(slack_client_module.settings, "debug", False)

    with caplog.at_level(logging.DEBUG):
        ok = asyncio.run(
            SlackClient().dnd_start(
                user_reference="user_1",
                duration_minutes=5,
                user_token=USER_TOKEN,
                dnd_text="Focus",
                dnd_emoji=":computer:",
            )
        )

    assert ok is False
    assert USER_TOKEN not in caplog.text
    assert "status=400 error=invalid_auth" in caplog.text
