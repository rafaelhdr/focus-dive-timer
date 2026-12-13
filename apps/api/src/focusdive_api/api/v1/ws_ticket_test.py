import logging

import pytest
from fastapi.websockets import WebSocketDisconnect

from focusdive_api.core import auth
from focusdive_api.core.ws_ticket import KEY_PREFIX

USER = "user_123"


def _ticket(ctx) -> str:
    token = ctx.tokens.create_access_token(user_id=USER)
    res = ctx.client.post("/v1/users/ws-ticket", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["expires_in"] == 30
    return body["ticket"]


def _assert_rejected(ctx, url: str, **kwargs) -> None:
    with pytest.raises(WebSocketDisconnect) as exc, ctx.client.websocket_connect(url, **kwargs):
        pass
    assert exc.value.code == 4401


def _assert_connects(ctx, url: str, **kwargs) -> None:
    with ctx.client.websocket_connect(url, **kwargs) as ws:
        ws.send_json({"event": "ping"})
        assert ws.receive_json()["event"] == "pong"


def test_ticket_requires_auth(ctx) -> None:
    assert ctx.client.post("/v1/users/ws-ticket").status_code in (401, 403)


def test_ticket_is_stored_hashed_with_ttl_and_bound_to_user(ctx) -> None:
    ticket = _ticket(ctx)

    [key] = [k for k in ctx.redis.data if k.startswith(KEY_PREFIX)]
    assert ticket not in key
    assert ctx.redis.data[key] == USER
    assert ctx.redis.expirations[key] == 30


def test_ticket_works_once(ctx) -> None:
    ticket = _ticket(ctx)

    _assert_connects(ctx, f"/ws/timer?ticket={ticket}")
    _assert_rejected(ctx, f"/ws/timer?ticket={ticket}")


def test_expired_or_unknown_ticket_is_rejected(ctx) -> None:
    ticket = _ticket(ctx)
    ctx.redis.data.clear()  # what Redis does once the 30 s TTL passes

    _assert_rejected(ctx, f"/ws/timer?ticket={ticket}")
    _assert_rejected(ctx, "/ws/timer?ticket=made-up")


def test_missing_credentials_are_rejected(ctx) -> None:
    _assert_rejected(ctx, "/ws/timer")


def test_bearer_header_still_works(ctx) -> None:
    token = ctx.tokens.create_access_token(user_id=USER)
    _assert_connects(ctx, "/ws/timer", headers={"Authorization": f"Bearer {token}"})


def test_deprecated_token_query_works_and_is_logged_without_the_token(ctx, caplog) -> None:
    token = ctx.tokens.create_access_token(user_id=USER)

    with caplog.at_level(logging.WARNING, logger=auth.__name__):
        _assert_connects(ctx, f"/ws/timer?token={token}")

    [record] = [r for r in caplog.records if r.name == auth.__name__]
    assert "deprecated ?token=" in record.getMessage()
    assert token not in record.getMessage()


def test_token_query_is_rejected_when_disabled(ctx, monkeypatch) -> None:
    monkeypatch.setattr(auth.settings, "ws_allow_token_query", False)
    token = ctx.tokens.create_access_token(user_id=USER)

    _assert_rejected(ctx, f"/ws/timer?token={token}")
