"""The one validated timer shape shared by REST, WebSocket and storage (finding A11).

The canonical wire and storage form is camelCase (:class:`TimerState`), which is what
the web app and extension read. Input may be camelCase or legacy snake_case: older
documents and the REST ``PUT /v1/timer`` body use snake_case.
"""

import logging
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel

from .schemas import DEFAULT_TIMER, TimerMode, TimerState

logger = logging.getLogger(__name__)


class Timer(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_alias=True,
        validate_by_name=True,
        extra="ignore",
    )

    is_running: bool
    mode: TimerMode
    ends_at: int | None = None
    remaining_time: int | None = None

    def to_state(self) -> TimerState:
        """The canonical camelCase dict that is stored and broadcast."""
        return cast(TimerState, self.model_dump(by_alias=True))


def normalize_timer(raw: Any) -> TimerState:
    """Read a stored timer of either shape as canonical camelCase.

    An empty or unreadable document yields :data:`DEFAULT_TIMER` instead of failing
    the request, so one bad write cannot lock a user out of their timer.
    """
    if not raw:
        return DEFAULT_TIMER
    try:
        return Timer.model_validate(raw).to_state()
    except ValidationError:
        logger.warning("Stored timer is invalid; using the default timer")
        return DEFAULT_TIMER
