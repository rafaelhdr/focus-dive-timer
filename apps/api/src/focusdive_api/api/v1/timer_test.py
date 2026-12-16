class TestUpdateTimer:
    def test_update_timer_requires_auth(self, ctx) -> None:
        client = ctx.client

        res = client.put(
            "/v1/timer",
            json={
                "is_running": True,
                "ends_at": None,
                "mode": "focus",
                "remaining_time": 300,
            },
        )
        assert res.status_code in (401, 403)

    def test_update_timer_returns_ok_with_valid_token(self, ctx) -> None:
        client = ctx.client
        fake_tokens = ctx.tokens

        timer_data = {
            "is_running": True,
            "ends_at": None,
            "mode": "focus",
            "remaining_time": 300,
        }
        token = fake_tokens.create_access_token(user_id="user_123")

        res = client.put(
            "/v1/timer",
            headers={"Authorization": f"Bearer {token}"},
            json=timer_data,
        )
        assert res.status_code == 200

        data = res.json()
        assert data == timer_data


SNAKE = {"is_running": True, "ends_at": 1_700_000_000_000, "mode": "break", "remaining_time": None}
CAMEL = {"isRunning": True, "endsAt": 1_700_000_000_000, "mode": "break", "remainingTime": None}


def _token(ctx) -> str:
    return ctx.tokens.create_access_token(user_id="user_123")


def _auth(ctx) -> dict:
    return {"Authorization": f"Bearer {_token(ctx)}"}


class TestTimerSchemaInterop:
    """REST and WS share one canonical camelCase timer (finding A11)."""

    def test_rest_snake_case_write_is_stored_camel_case_and_read_by_ws(self, ctx) -> None:
        res = ctx.client.put("/v1/timer", headers=_auth(ctx), json=SNAKE)

        assert res.status_code == 200
        assert res.json() == SNAKE
        assert ctx.user_repo.timer == CAMEL

        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "get_timer"})
            assert ws.receive_json() == {"event": "timer_state", "data": CAMEL}

    def test_rest_write_is_broadcast_camel_case(self, ctx) -> None:
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ctx.client.put("/v1/timer", headers=_auth(ctx), json=SNAKE)
            assert ws.receive_json() == {"event": "timer_updated", "data": CAMEL}

    def test_rest_accepts_camel_case_and_answers_snake_case(self, ctx) -> None:
        res = ctx.client.put("/v1/timer", headers=_auth(ctx), json=CAMEL)

        assert res.status_code == 200
        assert res.json() == SNAKE
        assert ctx.user_repo.timer == CAMEL

    def test_ws_write_is_stored_and_broadcast_camel_case(self, ctx) -> None:
        focus = {**CAMEL, "mode": "focus"}
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "timer_data", "data": {**SNAKE, "mode": "focus"}})
            msg = ws.receive_json()

        assert msg == {"event": "timer_updated", "data": focus}
        assert ctx.user_repo.timer == focus

    def test_ws_invalid_timer_is_rejected_and_socket_stays_open(self, ctx) -> None:
        ctx.user_repo.timer = CAMEL
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "timer_data", "data": {"isRunning": True, "mode": "nap"}})
            error = ws.receive_json()
            ws.send_json({"event": "get_timer"})
            state = ws.receive_json()

        assert error == {"event": "error", "data": {"message": "invalid_timer"}}
        assert state == {"event": "timer_state", "data": CAMEL}
        assert ctx.user_repo.timer == CAMEL
