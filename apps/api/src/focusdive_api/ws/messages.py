"""Validated client -> server WebSocket messages (finding A17).

Clients send ``{"event": ..., "data": ...}`` text frames. Anything else is rejected
with an error code the handler sends back as ``{"event": "error", ...}``, keeping
the socket open, instead of raising out of the receive loop.
"""

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from focusdive_api.timer.models import TimerWrite


class PingMessage(BaseModel):
    """Client heartbeat; answered with ``{"event": "pong"}``."""

    model_config = ConfigDict(extra="ignore")

    event: Literal["ping"]


class GetTimerMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event: Literal["get_timer"]


class TimerDataMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event: Literal["timer_data"]
    # Required: a missing or empty ``data`` is rejected, never read as "reset the timer".
    data: TimerWrite


AnyClientMessage = PingMessage | GetTimerMessage | TimerDataMessage
ClientMessage = Annotated[AnyClientMessage, Field(discriminator="event")]

_client_message = TypeAdapter[AnyClientMessage](ClientMessage)


class InvalidMessageError(Exception):
    """A client frame that cannot be handled. ``code`` goes back to the client."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def parse_client_message(raw: str | None) -> AnyClientMessage:
    if raw is None:  # a binary frame
        raise InvalidMessageError("invalid_message")
    try:
        msg: Any = json.loads(raw)
    except ValueError:
        raise InvalidMessageError("invalid_json") from None
    if not isinstance(msg, dict):
        raise InvalidMessageError("invalid_message")
    try:
        return _client_message.validate_python(msg)
    except ValidationError:
        if msg.get("event") == "timer_data":
            raise InvalidMessageError("invalid_timer") from None
        raise InvalidMessageError("unknown_event") from None
