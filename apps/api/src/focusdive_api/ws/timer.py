import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, WebSocketException

from focusdive_api.core.auth import get_current_subject_ws
from focusdive_api.timer.models import now_ms
from focusdive_api.users.repo import UserRepo, get_user_repo

from .connections import manager
from .messages import GetTimerMessage, InvalidMessageError, PingMessage, parse_client_message
from .timer_service import load_timer, on_trigger

logger = logging.getLogger(__name__)
router = APIRouter()

# Strong references to fire-and-forget tasks: the event loop only keeps weak ones,
# so an unreferenced task can be garbage-collected before it finishes.
_background_tasks: set[asyncio.Task] = set()


def _log_task_result(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    if not task.cancelled() and (exc := task.exception()) is not None:
        logger.error("WS background task %s failed", task.get_name(), exc_info=exc)


def _spawn(coro: Coroutine[Any, Any, Any], *, name: str) -> None:
    task = asyncio.create_task(coro, name=name)
    _background_tasks.add(task)
    task.add_done_callback(_log_task_result)


async def _send(ws: WebSocket, event: str, data: Any) -> None:
    # Every server message carries the server clock so clients can correct for skew (A15).
    await ws.send_json({"event": event, "data": data, "serverNow": now_ms()})


async def _receive_text_or_none(ws: WebSocket) -> str | None:
    """The next text frame; ``None`` for a binary frame (``receive_text`` would raise)."""
    message = await ws.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000), message.get("reason"))
    return message.get("text")


@router.websocket("/timer")
async def ws_timer(
    ws: WebSocket,
    subject: str = Depends(get_current_subject_ws),
    repo: UserRepo = Depends(get_user_repo),
):
    user = await repo.get_user(subject)
    if user is None:
        # Valid token but the account is gone: reject like REST's 404 / an auth failure.
        raise WebSocketException(code=4401, reason="User not found")
    room = user.email
    await manager.connect(ws, room)
    logger.info("WS connected for user %s", user.id if user else "guest")

    try:
        while True:
            try:
                msg = parse_client_message(await _receive_text_or_none(ws))
            except InvalidMessageError as exc:
                # Bad input from one client must not drop its connection.
                logger.info("Rejected WS message: %s", exc.code)
                await _send(ws, "error", {"message": exc.code})
                continue

            if isinstance(msg, PingMessage):
                # Heartbeat: answer without logging (it arrives every few seconds).
                await ws.send_json({"event": "pong", "serverNow": now_ms()})
                continue

            if isinstance(msg, GetTimerMessage):
                # Re-read: the user loaded at connect time has a stale timer (A16).
                fresh_user = await repo.get_user(subject)
                if fresh_user is None:
                    # Deleted mid-connection: end the session as on connect (4401).
                    await ws.close(code=4401, reason="User not found")
                    return
                await _send(ws, "timer_state", await load_timer(fresh_user))
                continue

            logger.debug("Received timer update from user %s", user.id if user else "guest")
            updated = await repo.update_timer(
                user, msg.data.to_state(), base_version=msg.data.base_version
            )
            if updated is None:
                # Someone wrote since this client's baseVersion: send it the current state.
                current = await load_timer(await repo.get_user(subject))
                await _send(ws, "timer_conflict", current)
                continue

            timer = updated.timer
            await manager.broadcast(room, "timer_updated", timer)

            _spawn(
                on_trigger(user=user, ends_at=timer["endsAt"], mode=timer["mode"]),
                name=f"slack-dnd:{user.id}",
            )

    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(ws, room)
