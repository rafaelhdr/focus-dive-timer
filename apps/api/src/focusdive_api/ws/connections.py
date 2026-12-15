import asyncio
import contextlib
import json
import logging
import random
import secrets
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis
from starlette.websockets import WebSocketState

from focusdive_api.timer.models import now_ms

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "timer:"
# A send that takes longer than this means the client is stalled; drop it.
SEND_TIMEOUT_SECONDS = 2.0
# Messages queued per socket before a slow client is dropped.
OUTBOX_SIZE = 32


class _Outbox:
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        # Opaque id for task names and logs: the room is the user's email (PII).
        self.id = secrets.token_hex(4)
        self.queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=OUTBOX_SIZE)
        self.writer: asyncio.Task | None = None


class TimerConnections:
    """WebSocket rooms (one per user) with fan-out across API processes (A23).

    Each process keeps its own sockets. ``broadcast`` publishes to the Redis channel
    ``timer:{room}``, and every process's subscriber delivers the message to its local
    sockets, so devices connected to different workers or replicas stay in sync.
    Each socket has a bounded outbox drained by its own writer task, so a slow client
    never delays other sockets or the subscriber.
    While the subscriber is not connected (Redis down, or not started, as in some tests)
    ``broadcast`` delivers to local sockets directly, so a single process keeps working.
    """

    def __init__(
        self,
        *,
        backoff_initial: float = 0.5,
        backoff_max: float = 30.0,
        send_timeout: float = SEND_TIMEOUT_SECONDS,
    ) -> None:
        self._by_room: dict[str, dict[WebSocket, _Outbox]] = {}
        self._lock = asyncio.Lock()
        self._redis: Redis | None = None
        self._task: asyncio.Task | None = None
        self._subscribed = False
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max
        self._send_timeout = send_timeout
        self._closing: set[asyncio.Task] = set()

    async def connect(self, ws: WebSocket, room: str) -> None:
        await ws.accept()
        outbox = _Outbox(ws)
        outbox.writer = asyncio.create_task(
            self._write(room, outbox), name=f"ws-writer:{outbox.id}"
        )
        async with self._lock:
            self._by_room.setdefault(room, {})[ws] = outbox

    async def disconnect(self, ws: WebSocket, room: str) -> None:
        async with self._lock:
            outbox = self._remove(ws, room)
        if outbox is not None and outbox.writer is not None:
            outbox.writer.cancel()

    def _remove(self, ws: WebSocket, room: str) -> _Outbox | None:
        conns = self._by_room.get(room)
        if not conns:
            return None
        outbox = conns.pop(ws, None)
        if not conns:
            self._by_room.pop(room, None)
        return outbox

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
        """Queue a message for each local socket in ``room``; never waits on a socket.

        Each socket has its own bounded outbox and writer task, so one slow client cannot
        delay others (or the shared Redis subscriber). A client whose outbox is full is
        too far behind and is dropped; it re-syncs with ``get_timer`` on reconnect.
        """
        # serverNow is stamped by the process that owns the socket (clients correct skew).
        msg = {"event": event, "data": payload, "serverNow": now_ms()}
        async with self._lock:
            outboxes = list(self._by_room.get(room, {}).values())
        for outbox in outboxes:
            try:
                outbox.queue.put_nowait(msg)
            except asyncio.QueueFull:
                logger.warning("Dropping WS client %s: too slow to keep up", outbox.id)
                await self._drop(room, outbox)

    async def _write(self, room: str, outbox: _Outbox) -> None:
        ws = outbox.ws
        while True:
            msg = await outbox.queue.get()
            try:
                if ws.application_state != WebSocketState.CONNECTED:
                    continue
                await asyncio.wait_for(ws.send_json(msg), self._send_timeout)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.info(
                    "Dropping WS client %s after failed send (%s)", outbox.id, type(exc).__name__
                )
                await self._drop(room, outbox)
                return

    async def _drop(self, room: str, outbox: _Outbox) -> None:
        async with self._lock:
            if self._by_room.get(room, {}).get(outbox.ws) is outbox:
                self._remove(outbox.ws, room)
        writer = outbox.writer
        if writer is not None and writer is not asyncio.current_task():
            writer.cancel()
        # In the background: a stalled client may not finish the close handshake either,
        # and the caller (possibly the shared subscriber) must not wait for it.
        task = asyncio.create_task(self._close(outbox.ws), name="ws-close-slow-client")
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _close(self, ws: WebSocket) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(ws.close(code=1013), self._send_timeout)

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
        async with self._lock:
            writers = [o.writer for room in self._by_room.values() for o in room.values()]
        tasks = [t for t in (task, *writers, *self._closing) if t is not None]
        for t in tasks:
            t.cancel()
        # Wait for them to finish; their CancelledErrors are expected and swallowed.
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _run_subscriber(self) -> None:
        delay = self._backoff_initial
        while self._redis is not None:
            pubsub = self._redis.pubsub()
            try:
                await pubsub.psubscribe(CHANNEL_PREFIX + "*")
                async for message in pubsub.listen():
                    kind = message.get("type")
                    if kind == "pmessage":
                        await self._handle(message.get("channel"), message.get("data"))
                    elif kind == "psubscribe":
                        # Only now has Redis confirmed the subscription; until then
                        # broadcast() keeps delivering locally.
                        self._subscribed = True
                        delay = self._backoff_initial
                        logger.info("Timer fan-out subscribed")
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

    async def _handle(self, channel: Any, raw: Any) -> None:
        # One malformed message must not stop the subscriber.
        try:
            msg = json.loads(raw)
            room = msg["room"]
            if not isinstance(room, str) or channel != CHANNEL_PREFIX + room:
                raise ValueError("room does not match channel")
            await self.deliver_local(room, msg["event"], msg["data"])
        except Exception:
            logger.exception("Dropped malformed timer fan-out message")


manager = TimerConnections()
