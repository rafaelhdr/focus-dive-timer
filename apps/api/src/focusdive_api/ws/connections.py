import asyncio
import logging
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState

logger = logging.getLogger(__name__)


class TimerConnections:
    def __init__(self) -> None:
        self._by_room: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, room: str) -> None:
        await ws.accept()
        async with self._lock:
            self._by_room.setdefault(room, set()).add(ws)
            rooms, connections = self._counts()
        # Counts only: a room name is the user's email.
        logger.info("ws connected (rooms=%d, connections=%d)", rooms, connections)

    async def disconnect(self, ws: WebSocket, room: str) -> None:
        async with self._lock:
            conns = self._by_room.get(room)
            if not conns:
                return
            conns.discard(ws)
            if not conns:
                self._by_room.pop(room, None)
            rooms, connections = self._counts()
        logger.info("ws disconnected (rooms=%d, connections=%d)", rooms, connections)

    async def broadcast(self, room: str, event: str, payload: Any) -> None:
        msg = {"event": event, "data": payload}
        async with self._lock:
            conns = list(self._by_room.get(room, set()))
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                if ws.application_state == WebSocketState.CONNECTED:
                    await ws.send_json(msg)
            except Exception as exc:
                # The exception type only: its message can echo the payload.
                logger.warning("ws broadcast failed (%s); dropping connection", type(exc).__name__)
                dead.append(ws)
        if dead:
            async with self._lock:
                room_conns = self._by_room.get(room, set())
                for ws in dead:
                    room_conns.discard(ws)

    def _counts(self) -> tuple[int, int]:
        """(rooms, connections). Call with ``_lock`` held."""
        return len(self._by_room), sum(len(c) for c in self._by_room.values())

    async def stats(self) -> dict[str, int]:
        async with self._lock:
            rooms, connections = self._counts()
        return {"rooms": rooms, "connections": connections}


manager = TimerConnections()
