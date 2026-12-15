import asyncio
import contextlib
import json
import logging
import random
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis
from starlette.websockets import WebSocketState

from focusdive_api.timer.models import now_ms

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "timer:"


class TimerConnections:
    """WebSocket rooms (one per user) with fan-out across API processes (A23).

    Each process keeps its own sockets. ``broadcast`` publishes to the Redis channel
    ``timer:{room}``, and every process's subscriber delivers the message to its local
    sockets, so devices connected to different workers or replicas stay in sync.
    While the subscriber is not connected (Redis down, or not started, as in some tests)
    ``broadcast`` delivers to local sockets directly, so a single process keeps working.
    """

    def __init__(self, *, backoff_initial: float = 0.5, backoff_max: float = 30.0) -> None:
        self._by_room: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()
        self._redis: Redis | None = None
        self._task: asyncio.Task | None = None
        self._subscribed = False
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max

    async def connect(self, ws: WebSocket, room: str) -> None:
        await ws.accept()
        async with self._lock:
            self._by_room.setdefault(room, set()).add(ws)

    async def disconnect(self, ws: WebSocket, room: str) -> None:
        async with self._lock:
            conns = self._by_room.get(room)
            if not conns:
                return
            conns.discard(ws)
            if not conns:
                self._by_room.pop(room, None)

    async def broadcast(self, room: str, event: str, payload: Any) -> None:
        if self._redis is not None:
            message = json.dumps({"room": room, "event": event, "data": payload})
            try:
                await self._redis.publish(CHANNEL_PREFIX + room, message)
            except Exception:
                logger.warning("Timer fan-out publish failed; delivering locally only")
            else:
                if self._subscribed:
                    return  # Our own subscriber delivers it, like every other process's.
        await self.deliver_local(room, event, payload)

    async def deliver_local(self, room: str, event: str, payload: Any) -> None:
        # serverNow is stamped by the process that owns the socket (clients correct skew).
        msg = {"event": event, "data": payload, "serverNow": now_ms()}
        async with self._lock:
            conns = list(self._by_room.get(room, set()))
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                if ws.application_state == WebSocketState.CONNECTED:
                    await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                room_conns = self._by_room.get(room, set())
                for ws in dead:
                    room_conns.discard(ws)

    # --- Redis subscriber -------------------------------------------------------------

    def start(self, redis: Redis) -> None:
        """Start publishing to and subscribing from Redis (call from the app lifespan)."""
        self._redis = redis
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run_subscriber(), name="timer-fanout")

    async def stop(self) -> None:
        task, self._task = self._task, None
        self._redis = None
        self._subscribed = False
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _run_subscriber(self) -> None:
        delay = self._backoff_initial
        while self._redis is not None:
            pubsub = self._redis.pubsub()
            try:
                await pubsub.psubscribe(CHANNEL_PREFIX + "*")
                self._subscribed = True
                delay = self._backoff_initial
                logger.info("Timer fan-out subscribed")
                async for message in pubsub.listen():
                    if message.get("type") == "pmessage":
                        await self._handle(message.get("data"))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Timer fan-out subscriber lost Redis (%s); retrying in %.1fs",
                    type(exc).__name__,
                    delay,
                )
            finally:
                self._subscribed = False
                with contextlib.suppress(Exception):
                    await pubsub.aclose()
            # Jitter so replicas do not reconnect in lockstep.
            await asyncio.sleep(delay * random.uniform(0.5, 1.0))
            delay = min(delay * 2, self._backoff_max)

    async def _handle(self, raw: Any) -> None:
        # One malformed message (or a failing send) must not stop the subscriber.
        try:
            msg = json.loads(raw)
            await self.deliver_local(msg["room"], msg["event"], msg["data"])
        except Exception:
            logger.exception("Dropped malformed timer fan-out message")


manager = TimerConnections()
