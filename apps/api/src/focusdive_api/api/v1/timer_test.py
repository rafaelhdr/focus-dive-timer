from focusdive_api.testing.fakes import without_clock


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

        data = without_clock(res.json(), key="server_now")
        assert data == {**timer_data, "version": 1, "updated_at": ctx.user_repo.now_ms}


SNAKE = {"is_running": True, "ends_at": 1_700_000_000_000, "mode": "break", "remaining_time": None}
CAMEL = {"isRunning": True, "endsAt": 1_700_000_000_000, "mode": "break", "remainingTime": None}
NOW = 1_700_000_000_000  # FakeUserRepo.now_ms
STORED = {**CAMEL, "version": 1, "updatedAt": NOW}
SNAKE_OUT = {**SNAKE, "version": 1, "updated_at": NOW}


def _token(ctx) -> str:
    return ctx.tokens.create_access_token(user_id="user_123")


def _auth(ctx) -> dict:
    return {"Authorization": f"Bearer {_token(ctx)}"}


class TestTimerSchemaInterop:
    """REST and WS share one canonical camelCase timer (finding A11)."""

    def test_rest_snake_case_write_is_stored_camel_case_and_read_by_ws(self, ctx) -> None:
        res = ctx.client.put("/v1/timer", headers=_auth(ctx), json=SNAKE)

        assert res.status_code == 200
        assert without_clock(res.json(), key="server_now") == SNAKE_OUT
        assert ctx.user_repo.timer == STORED

        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "get_timer"})
            assert without_clock(ws.receive_json()) == {"event": "timer_state", "data": STORED}

    def test_rest_write_is_broadcast_camel_case(self, ctx) -> None:
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ctx.client.put("/v1/timer", headers=_auth(ctx), json=SNAKE)
            assert without_clock(ws.receive_json()) == {"event": "timer_updated", "data": STORED}

    def test_rest_accepts_camel_case_and_answers_snake_case(self, ctx) -> None:
        res = ctx.client.put("/v1/timer", headers=_auth(ctx), json=CAMEL)

        assert res.status_code == 200
        assert without_clock(res.json(), key="server_now") == SNAKE_OUT
        assert ctx.user_repo.timer == STORED

    def test_ws_write_is_stored_and_broadcast_camel_case(self, ctx) -> None:
        focus = {**STORED, "mode": "focus"}
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "timer_data", "data": {**SNAKE, "mode": "focus"}})
            msg = ws.receive_json()

        assert without_clock(msg) == {"event": "timer_updated", "data": focus}
        assert ctx.user_repo.timer == focus

    def test_ws_invalid_timer_is_rejected_and_socket_stays_open(self, ctx) -> None:
        ctx.user_repo.timer = STORED
        with ctx.client.websocket_connect(f"/ws/timer?token={_token(ctx)}") as ws:
            ws.send_json({"event": "timer_data", "data": {"isRunning": True, "mode": "nap"}})
            error = ws.receive_json()
            ws.send_json({"event": "get_timer"})
            state = ws.receive_json()

        assert without_clock(error) == {"event": "error", "data": {"message": "invalid_timer"}}
        assert without_clock(state) == {"event": "timer_state", "data": STORED}
        assert ctx.user_repo.timer == STORED


class TestRestTimerVersions:
    def test_stale_base_version_gets_409_with_current_state(self, ctx) -> None:
        ctx.user_repo.timer = {**STORED, "version": 2}

        res = ctx.client.put(
            "/v1/timer", headers=_auth(ctx), json={**SNAKE, "mode": "focus", "base_version": 1}
        )

        assert res.status_code == 409
        detail = res.json()["detail"]
        assert detail["message"] == "timer_conflict"
        assert without_clock(detail["timer"], key="server_now") == {**SNAKE_OUT, "version": 2}
        assert ctx.user_repo.timer == {**STORED, "version": 2}

    def test_current_base_version_applies(self, ctx) -> None:
        ctx.user_repo.timer = {**STORED, "version": 2}

        res = ctx.client.put("/v1/timer", headers=_auth(ctx), json={**SNAKE, "baseVersion": 2})

        assert res.status_code == 200
        assert res.json()["version"] == 3
