"""A valid token whose user no longer exists must get 404, not 500 (finding A22)."""

import pytest
from starlette.websockets import WebSocketDisconnect

from focusdive_api.api.v1.schemas import UserPreferencesInOut
from focusdive_api.users.repo import DEFAULT_PREFERENCES

TIMER = {"is_running": False, "ends_at": None, "mode": "focus", "remaining_time": 1500}
SLACK_PREFS = {"slack_enabled": True, "slack_dnd_emoji": ":x:", "slack_dnd_text": "Busy"}

ROUTES = [
    ("GET", "/v1/users/me", None),
    ("GET", "/v1/preferences", None),
    ("PUT", "/v1/preferences", DEFAULT_PREFERENCES),
    ("PUT", "/v1/timer", TIMER),
    ("POST", "/v1/integrations/slack/connect", {"code": "abc"}),
    ("POST", "/v1/integrations/slack/disconnect", None),
    ("GET", "/v1/integrations/slack/status", None),
    ("GET", "/v1/integrations/slack/preferences", None),
    ("PUT", "/v1/integrations/slack/preferences", SLACK_PREFS),
    ("POST", "/v1/integrations/slack/test", {"action": "stop"}),
]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_missing_user_returns_404(ctx, method, path, body) -> None:
    ctx.user_repo.exists = False
    token = ctx.tokens.create_access_token(user_id="deleted@focusdive.app")

    res = ctx.client.request(method, path, json=body, headers={"Authorization": f"Bearer {token}"})

    assert res.status_code == 404
    assert res.json() == {"detail": "User not found"}
    assert ctx.slack.exchange_calls == []


def test_ws_missing_user_is_closed_with_4401(ctx) -> None:
    ctx.user_repo.exists = False
    token = ctx.tokens.create_access_token(user_id="deleted@focusdive.app")

    with (
        pytest.raises(WebSocketDisconnect) as exc,
        ctx.client.websocket_connect(f"/ws/timer?token={token}"),
    ):
        pass

    assert exc.value.code == 4401


def test_refresh_token_for_missing_user_returns_401(ctx) -> None:
    ctx.user_repo.exists = False
    token = ctx.tokens.create_refresh_token(user_id="deleted@focusdive.app")

    res = ctx.client.post("/v1/users/refresh-token", headers={"Authorization": f"Bearer {token}"})

    assert res.status_code == 401
    assert "access_token" not in res.json()


def test_refresh_token_for_existing_user_still_works(ctx) -> None:
    token = ctx.tokens.create_refresh_token(user_id="user_123")

    res = ctx.client.post("/v1/users/refresh-token", headers={"Authorization": f"Bearer {token}"})

    assert res.status_code == 200
    assert res.json()["access_token"]


def test_preferences_update_is_visible_on_next_read(ctx) -> None:
    headers = {"Authorization": f"Bearer {ctx.tokens.create_access_token(user_id='user_123')}"}
    new_prefs = {**DEFAULT_PREFERENCES, "focus_beep_volume": 30}

    assert ctx.client.put("/v1/preferences", json=new_prefs, headers=headers).status_code == 200

    assert ctx.client.get("/v1/preferences", headers=headers).json() == new_prefs


def test_schema_defaults_match_repo_defaults() -> None:
    assert UserPreferencesInOut().model_dump() == DEFAULT_PREFERENCES
