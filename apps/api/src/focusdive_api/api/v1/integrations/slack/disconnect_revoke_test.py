"""Disconnect when Slack is unreachable: revoke fails, the local disconnect still succeeds."""

import asyncio

import httpx

from focusdive_api.core.settings import settings
from focusdive_api.main import app
from focusdive_api.services.slack import client as client_module
from focusdive_api.services.slack.client import SlackClient
from focusdive_api.services.slack.service import SlackService, get_slack_service


def test_disconnect_succeeds_locally_when_revoke_raises_connect_error(ctx, monkeypatch) -> None:
    calls: list[httpx.Request] = []
    real_async_client = httpx.AsyncClient

    def unreachable(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("slack unreachable", request=request)

    def async_client(*args, **kwargs) -> httpx.AsyncClient:
        return real_async_client(*args, transport=httpx.MockTransport(unreachable), **kwargs)

    monkeypatch.setattr(client_module.httpx, "AsyncClient", async_client)
    monkeypatch.setattr(settings, "debug", False)
    # The real service and client, so the network error goes through the real code path.
    app.dependency_overrides[get_slack_service] = lambda: SlackService(
        slack_client=SlackClient(),
        http_client=None,  # type: ignore[arg-type]
    )
    token = ctx.tokens.create_access_token(user_id="user_123")

    res = ctx.client.post(
        "/v1/integrations/slack/disconnect",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert res.status_code == 200
    assert res.json() == {"status": "ok", "revoked": False}
    assert [r.url.path for r in calls] == ["/api/auth.revoke"]
    assert not asyncio.run(ctx.user_repo.get_user("user_123")).integrations.slack
