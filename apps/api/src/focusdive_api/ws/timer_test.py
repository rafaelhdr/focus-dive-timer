import logging
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from focusdive_api.testing.fakes import without_clock
from focusdive_api.ws import timer as ws_timer

CAMEL = {"isRunning": True, "endsAt": 1_700_000_000_000, "mode": "focus", "remainingTime": None}
STORED = {**CAMEL, "version": 3, "updatedAt": 1_700_000_000_000}


def _url(ctx) -> str:
    return f"/ws/timer?token={ctx.tokens.create_access_token(user_id='user_123')}"


@pytest.fixture
def triggers(monkeypatch) -> list[dict]:
    """Record Slack DND triggers instead of calling the real Slack service."""
    calls: list[dict] = []

    async def fake_on_trigger(**kwargs) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(ws_timer, "on_trigger", fake_on_trigger)
    return calls


class TestTimerWebSocket:
    def test_ws_get_timer_returns_timer_state(self, ctx, monkeypatch) -> None:
        sentinel = {**CAMEL, "remainingTime": 42}

        async def fake_load_timer(_):
            return sentinel

        # Patch the name ws/timer.py actually calls (patching timer_service was a no-op).
        monkeypatch.setattr(ws_timer, "load_timer", fake_load_timer)

        with ctx.client.websocket_connect(_url(ctx)) as ws:
            ws.send_json({"event": "get_timer"})
            msg = ws.receive_json()

        assert without_clock(msg) == {"event": "timer_state", "data": sentinel}

    def test_ws_rejects_refresh_token(self, ctx) -> None:
        token = ctx.tokens.create_refresh_token(user_id="user_123")

        with (
            pytest.raises(WebSocketDisconnect) as exc,
            ctx.client.websocket_connect(f"/ws/timer?token={token}"),
        ):
            pass

        assert exc.value.code == 4401

    def test_valid_update_is_broadcast_to_a_second_client(self, ctx, triggers) -> None:
        with (
            ctx.client.websocket_connect(_url(ctx)) as sender,
            ctx.client.websocket_connect(_url(ctx)) as other,
        ):
            sender.send_json({"event": "timer_data", "data": CAMEL})

            expected = {"event": "timer_updated", "data": {**STORED, "version": 1}}
            assert without_clock(other.receive_json()) == expected
            assert without_clock(sender.receive_json()) == expected

        assert ctx.user_repo.timer == {**STORED, "version": 1}

    def test_get_timer_returns_the_latest_stored_timer(self, ctx, triggers) -> None:
        with ctx.client.websocket_connect(_url(ctx)) as ws:
            ws.send_json({"event": "timer_data", "data": CAMEL})
            assert ws.receive_json()["event"] == "timer_updated"
            ws.send_json({"event": "get_timer"})
            state = ws.receive_json()

        # Not the timer loaded at connect time (A16): that would revert the running timer.
        assert without_clock(state) == {"event": "timer_state", "data": {**STORED, "version": 1}}

    def test_get_timer_for_deleted_user_closes_with_4401(self, ctx) -> None:
        with ctx.client.websocket_connect(_url(ctx)) as ws:
            ctx.user_repo.exists = False
            ws.send_json({"event": "get_timer"})
            closed = ws.receive()

        assert closed["type"] == "websocket.close"
        assert closed["code"] == 4401

    def test_ping_gets_pong_without_logging(self, ctx, caplog) -> None:
        caplog.set_level(logging.DEBUG, logger=ws_timer.logger.name)
        with ctx.client.websocket_connect(_url(ctx)) as ws:
            caplog.clear()  # ignore the connect log
            ws.send_json({"event": "ping"})
            assert without_clock(ws.receive_json()) == {"event": "pong"}
            ws.send_json({"event": "get_timer"})  # the socket still works
            assert ws.receive_json()["event"] == "timer_state"

        assert [r for r in caplog.records if r.name == ws_timer.logger.name] == []


class TestMalformedMessagesKeepTheSocketOpen:
    """One bad frame answers with an error and the connection keeps working (A17)."""

    @pytest.mark.parametrize(
        ("send", "code"),
        [
            (lambda ws: ws.send_text("not json"), "invalid_json"),
            (lambda ws: ws.send_text("[1, 2]"), "invalid_message"),
            (lambda ws: ws.send_text('"get_timer"'), "invalid_message"),
            (lambda ws: ws.send_bytes(b'{"event": "get_timer"}'), "invalid_message"),
            (lambda ws: ws.send_json({"data": CAMEL}), "unknown_event"),
            (lambda ws: ws.send_json({"event": "explode"}), "unknown_event"),
            (lambda ws: ws.send_json({"event": "timer_data"}), "invalid_timer"),
            (lambda ws: ws.send_json({"event": "timer_data", "data": None}), "invalid_timer"),
            (lambda ws: ws.send_json({"event": "timer_data", "data": {}}), "invalid_timer"),
            (lambda ws: ws.send_json({"event": "timer_data", "data": [1]}), "invalid_timer"),
            (
                lambda ws: ws.send_json({"event": "timer_data", "data": {**CAMEL, "mode": "nap"}}),
                "invalid_timer",
            ),
        ],
    )
    def test_bad_frame_gets_error_and_nothing_changes(self, ctx, triggers, send, code) -> None:
        ctx.user_repo.timer = STORED

        with ctx.client.websocket_connect(_url(ctx)) as ws:
            send(ws)
            error = ws.receive_json()
            ws.send_json({"event": "get_timer"})
            state = ws.receive_json()

        assert without_clock(error) == {"event": "error", "data": {"message": code}}
        assert without_clock(state) == {"event": "timer_state", "data": STORED}
        # Missing or empty data no longer resets the stored timer to the default.
        assert ctx.user_repo.timer == STORED
        assert triggers == []


class TestBackgroundTasks:
    def test_failing_slack_trigger_is_logged_and_released(self, ctx, monkeypatch, caplog) -> None:
        async def failing_on_trigger(**kwargs) -> None:
            raise RuntimeError("slack is down")

        monkeypatch.setattr(ws_timer, "on_trigger", failing_on_trigger)
        caplog.set_level(logging.ERROR, logger=ws_timer.logger.name)

        with ctx.client.websocket_connect(_url(ctx)) as ws:
            ws.send_json({"event": "timer_data", "data": CAMEL})
            assert ws.receive_json()["event"] == "timer_updated"

            deadline = time.monotonic() + 2
            while not caplog.records and time.monotonic() < deadline:
                time.sleep(0.01)

            # The socket still works after the background failure.
            ws.send_json({"event": "get_timer"})
            assert ws.receive_json()["event"] == "timer_state"

        [record] = caplog.records
        assert "background task slack-dnd:user_123 failed" in record.getMessage()
        assert record.exc_info is not None
        assert "slack is down" in str(record.exc_info[1])
        assert ws_timer._background_tasks == set()


class TestTimerVersions:
    """A15: baseVersion is optional; a stale one gets timer_conflict with the current state."""

    def test_second_writer_with_same_base_version_gets_conflict(self, ctx, triggers) -> None:
        ctx.user_repo.timer = STORED  # version 3
        with (
            ctx.client.websocket_connect(_url(ctx)) as first,
            ctx.client.websocket_connect(_url(ctx)) as second,
        ):
            first.send_json({"event": "timer_data", "data": {**CAMEL, "baseVersion": 3}})
            applied = without_clock(first.receive_json())
            assert without_clock(second.receive_json()) == applied  # the broadcast

            stale = {**CAMEL, "mode": "break", "baseVersion": 3}
            second.send_json({"event": "timer_data", "data": stale})
            conflict = without_clock(second.receive_json())

        assert applied["event"] == "timer_updated"
        assert applied["data"]["version"] == 4
        assert conflict == {"event": "timer_conflict", "data": applied["data"]}
        assert ctx.user_repo.timer == applied["data"]
        assert len(triggers) == 1  # no Slack trigger for the rejected write

    def test_client_without_base_version_still_writes(self, ctx, triggers) -> None:
        ctx.user_repo.timer = STORED
        with ctx.client.websocket_connect(_url(ctx)) as ws:
            # Old clients echo the server's version back inside data: it is ignored.
            ws.send_json({"event": "timer_data", "data": {**CAMEL, "version": 99}})
            msg = without_clock(ws.receive_json())

        assert msg["event"] == "timer_updated"
        assert msg["data"]["version"] == 4
