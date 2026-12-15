import asyncio
import json

from starlette.websockets import WebSocketState

from focusdive_api.testing.fakes import FakeRedis
from focusdive_api.ws.connections import TimerConnections

ROOM = "test@focusdive.app"


class FakeWebSocket:
    application_state = WebSocketState.CONNECTED

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def accept(self) -> None:
        pass

    async def send_json(self, msg: dict) -> None:
        self.sent.append(msg)


def _manager() -> TimerConnections:
    return TimerConnections(backoff_initial=0.001, backoff_max=0.01)


async def _until(condition, *, timeout: float = 1.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.001)


async def _started(manager: TimerConnections, redis: FakeRedis) -> None:
    manager.start(redis)
    await _until(lambda: manager._subscribed)


def _events(ws: FakeWebSocket) -> list:
    return [m["data"] for m in ws.sent]


def test_two_processes_see_each_others_broadcasts_once() -> None:
    async def run() -> None:
        redis = FakeRedis()
        worker_a, worker_b = _manager(), _manager()
        ws_a, ws_b = FakeWebSocket(), FakeWebSocket()
        await worker_a.connect(ws_a, ROOM)
        await worker_b.connect(ws_b, ROOM)
        await _started(worker_a, redis)
        await _started(worker_b, redis)

        await worker_a.broadcast(ROOM, "timer_updated", {"v": 1})
        await _until(lambda: ws_a.sent and ws_b.sent)
        await asyncio.sleep(0.01)  # a duplicate would arrive by now

        assert _events(ws_a) == _events(ws_b) == [{"v": 1}]
        assert ws_a.sent[0]["event"] == "timer_updated"
        assert isinstance(ws_a.sent[0]["serverNow"], int)
        assert [c for c, _ in redis.published] == [f"timer:{ROOM}"]
        await worker_a.stop()
        await worker_b.stop()

    asyncio.run(run())


def test_without_redis_delivers_locally() -> None:
    async def run() -> None:
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)

        await manager.broadcast(ROOM, "timer_updated", {"v": 1})

        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]

    asyncio.run(run())


def test_redis_down_at_start_delivers_locally_then_reconnects() -> None:
    async def run() -> None:
        redis = FakeRedis()
        redis.subscribe_failures = 3
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        manager.start(redis)

        await manager.broadcast(ROOM, "timer_updated", {"v": 1})
        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]

        await _until(lambda: manager._subscribed)  # after backoff retries
        await manager.broadcast(ROOM, "timer_updated", {"v": 2})
        await _until(lambda: len(ws.sent) == 2)
        assert _events(ws) == [{"v": 1}, {"v": 2}]
        await manager.stop()

    asyncio.run(run())


def test_publish_failure_falls_back_to_local_delivery() -> None:
    async def run() -> None:
        redis = FakeRedis()
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        await _started(manager, redis)
        redis.publish_error = ConnectionError("fake")

        await manager.broadcast(ROOM, "timer_updated", {"v": 1})

        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]
        await manager.stop()

    asyncio.run(run())


def test_bad_message_does_not_stop_the_subscriber() -> None:
    async def run() -> None:
        redis = FakeRedis()
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        await _started(manager, redis)
        [pubsub] = redis.pubsubs

        channel = f"timer:{ROOM}"
        pubsub.push({"type": "pmessage", "channel": channel, "data": "not json"})
        pubsub.push({"type": "pmessage", "channel": channel, "data": json.dumps({"room": ROOM})})
        # A room that does not match its channel is rejected.
        other = json.dumps({"room": ROOM, "event": "timer_updated", "data": {"v": 0}})
        pubsub.push({"type": "pmessage", "channel": "timer:someone-else", "data": other})
        await manager.broadcast(ROOM, "timer_updated", {"v": 1})

        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]
        assert redis.pubsubs == [pubsub]  # same subscription, no reconnect
        await manager.stop()

    asyncio.run(run())


def test_lost_connection_resubscribes() -> None:
    async def run() -> None:
        redis = FakeRedis()
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        await _started(manager, redis)
        [first] = redis.pubsubs

        first.push(ConnectionError("fake: connection reset"))
        await _until(lambda: redis.pubsubs and redis.pubsubs[0] is not first)
        assert first.closed

        await manager.broadcast(ROOM, "timer_updated", {"v": 1})
        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]
        await manager.stop()

    asyncio.run(run())


def test_unconfirmed_subscribe_keeps_local_delivery() -> None:
    async def run() -> None:
        redis = FakeRedis()
        redis.confirm_subscribes = False
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        manager.start(redis)
        await _until(lambda: redis.subscribe_attempts)

        await manager.broadcast(ROOM, "timer_updated", {"v": 1})

        assert not manager._subscribed
        await _until(lambda: ws.sent)
        assert _events(ws) == [{"v": 1}]
        await manager.stop()

    asyncio.run(run())


class SlowWebSocket(FakeWebSocket):
    def __init__(self) -> None:
        super().__init__()
        self.closed_with: int | None = None

    async def send_json(self, msg: dict) -> None:
        await asyncio.sleep(10)

    async def close(self, code: int = 1000) -> None:
        self.closed_with = code


def test_slow_socket_does_not_delay_other_rooms_or_the_subscriber() -> None:
    async def run() -> None:
        redis = FakeRedis()
        manager = TimerConnections(backoff_initial=0.001, send_timeout=0.05)
        slow, fast_same_room, other_room = SlowWebSocket(), FakeWebSocket(), FakeWebSocket()
        await manager.connect(slow, ROOM)
        await manager.connect(fast_same_room, ROOM)
        await manager.connect(other_room, "other@focusdive.app")
        await _started(manager, redis)
        loop = asyncio.get_running_loop()

        started = loop.time()
        await manager.broadcast(ROOM, "timer_updated", {"v": 1})
        await manager.broadcast("other@focusdive.app", "timer_updated", {"v": 2})
        await _until(lambda: fast_same_room.sent and other_room.sent)

        assert loop.time() - started < 0.04  # not held up by the slow send
        assert _events(fast_same_room) == [{"v": 1}]
        assert _events(other_room) == [{"v": 2}]
        # The stalled client is dropped (and asked to close) after the send timeout.
        await _until(lambda: slow.closed_with is not None)
        assert slow.closed_with == 1013
        assert slow not in manager._by_room[ROOM]
        await manager.stop()

    asyncio.run(run())


def test_client_that_falls_too_far_behind_is_dropped() -> None:
    async def run() -> None:
        manager = TimerConnections(send_timeout=10)
        slow = SlowWebSocket()
        await manager.connect(slow, ROOM)

        for i in range(40):  # more than the outbox holds
            await manager.deliver_local(ROOM, "timer_updated", {"v": i})

        assert ROOM not in manager._by_room
        await _until(lambda: slow.closed_with is not None)
        assert slow.closed_with == 1013

    asyncio.run(run())


def test_writer_tasks_are_named_without_the_room_and_stopped_on_shutdown() -> None:
    async def run() -> None:
        manager, ws = _manager(), FakeWebSocket()
        await manager.connect(ws, ROOM)
        [outbox] = manager._by_room[ROOM].values()
        writer = outbox.writer
        assert writer is not None
        assert ROOM not in writer.get_name()

        await manager.stop()

        assert writer.cancelled()

    asyncio.run(run())


def test_stop_cancels_the_subscriber_and_closes_pubsub() -> None:
    async def run() -> None:
        redis = FakeRedis()
        manager = _manager()
        await _started(manager, redis)
        [pubsub] = redis.pubsubs
        task = manager._task

        await manager.stop()

        assert task is not None and task.cancelled()
        assert pubsub.closed
        assert not manager._subscribed
        await manager.stop()  # idempotent

    asyncio.run(run())


def test_app_lifespan_runs_fanout_through_redis(ctx) -> None:
    token = ctx.tokens.create_access_token(user_id="user_123")
    headers = {"Authorization": f"Bearer {token}"}

    res = ctx.client.put(
        "/v1/timer",
        json={"isRunning": False, "endsAt": None, "mode": "focus", "remainingTime": 60},
        headers=headers,
    )

    assert res.status_code == 200
    assert [c for c, _ in ctx.redis.published] == ["timer:test@focusdive.app"]
