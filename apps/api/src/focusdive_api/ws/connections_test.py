import asyncio
import logging

from starlette.websockets import WebSocketState

from .connections import TimerConnections

EMAIL_ROOM = "person@example.com"


class FakeWebSocket:
    def __init__(self, *, fail_send: bool = False) -> None:
        self.application_state = WebSocketState.CONNECTED
        self.fail_send = fail_send
        self.sent: list[dict] = []

    async def accept(self) -> None:
        pass

    async def send_json(self, msg: dict) -> None:
        if self.fail_send:
            raise RuntimeError(f"socket gone while sending {msg}")
        self.sent.append(msg)


def test_connect_and_disconnect_are_counted_and_logged_without_room(caplog) -> None:
    manager = TimerConnections()
    a, b, c = FakeWebSocket(), FakeWebSocket(), FakeWebSocket()

    async def scenario() -> list[dict]:
        await manager.connect(a, EMAIL_ROOM)
        await manager.connect(b, EMAIL_ROOM)
        await manager.connect(c, "guest:1")
        after_connect = await manager.stats()
        await manager.disconnect(b, EMAIL_ROOM)
        await manager.disconnect(c, "guest:1")
        return [after_connect, await manager.stats()]

    with caplog.at_level(logging.INFO, logger="focusdive_api.ws.connections"):
        after_connect, after_disconnect = asyncio.run(scenario())

    assert after_connect == {"rooms": 2, "connections": 3}
    assert after_disconnect == {"rooms": 1, "connections": 1}
    assert "ws connected (rooms=2, connections=3)" in caplog.text
    assert "ws disconnected (rooms=1, connections=1)" in caplog.text
    assert EMAIL_ROOM not in caplog.text


def test_broadcast_failure_is_logged_and_connection_dropped(caplog) -> None:
    manager = TimerConnections()
    good, bad = FakeWebSocket(), FakeWebSocket(fail_send=True)

    async def scenario() -> dict:
        await manager.connect(good, EMAIL_ROOM)
        await manager.connect(bad, EMAIL_ROOM)
        await manager.broadcast(EMAIL_ROOM, "timer_updated", {"secret": "payload"})
        return await manager.stats()

    with caplog.at_level(logging.WARNING, logger="focusdive_api.ws.connections"):
        stats = asyncio.run(scenario())

    assert good.sent == [{"event": "timer_updated", "data": {"secret": "payload"}}]
    assert stats == {"rooms": 1, "connections": 1}
    assert "ws broadcast failed (RuntimeError)" in caplog.text
    assert "payload" not in caplog.text
    assert EMAIL_ROOM not in caplog.text
