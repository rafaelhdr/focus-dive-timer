"""The one validated timer shape shared by REST, WebSocket and storage (finding A11).

The canonical wire and storage form is camelCase (:class:`TimerState`), which is what
the web app and extension read. Input may be camelCase or legacy snake_case: older
documents and the REST ``PUT /v1/timer`` body use snake_case.
"""

import logging
import time
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel

from .schemas import DEFAULT_TIMER, TimerMode, TimerState

logger = logging.getLogger(__name__)


def now_ms() -> int:
    """The server clock, in ms since the epoch (the unit of ``endsAt``)."""
    return int(time.time() * 1000)


class _TimerFields(BaseModel):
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


class Timer(_TimerFields):
    """A stored timer. ``version`` and ``updated_at`` are only ever set by the server."""

    version: int = 0
    updated_at: int | None = None

    def to_state(self) -> TimerState:
        """The canonical camelCase dict that is stored and broadcast."""
        return cast(TimerState, self.model_dump(by_alias=True))


class TimerWrite(_TimerFields):
    """A client write. ``base_version`` is the version the client last saw.

    With it, the write only applies if nobody else wrote since (else ``timer_conflict``).
    Without it (clients from before A15), the write applies unconditionally, last write
    wins as before. Any ``version``/``updatedAt`` a client echoes back is ignored.
    """

    base_version: int | None = None

    def to_state(self) -> TimerState:
        """The canonical form without a version yet; the repo assigns it atomically."""
        fields = self.model_dump(by_alias=True, exclude={"base_version"})
        return cast(TimerState, {**fields, "version": 0, "updatedAt": None})


def default_timer() -> TimerState:
    """A fresh copy of :data:`DEFAULT_TIMER`, so callers can't mutate the module global."""
    return cast(TimerState, dict(DEFAULT_TIMER))


def normalize_timer(raw: Any, *, owner: str = "") -> TimerState:
    """Read a stored timer of either shape as canonical camelCase.

    An empty or unreadable document yields the default timer instead of failing
    the request, so one bad write cannot lock a user out of their timer.
    ``owner`` (a user id, never an email) only labels the warning.
    """
    if not raw:
        return default_timer()
    try:
        return Timer.model_validate(raw).to_state()
    except ValidationError as exc:
        # Log keys and failing fields, not values: they would be user data.
        logger.warning(
            "Stored timer for user %s is invalid (keys %s, errors %s); using the default",
            owner or "?",
            sorted(raw) if isinstance(raw, dict) else type(raw).__name__,
            [f"{'.'.join(map(str, e['loc'])) or '<root>'}: {e['type']}" for e in exc.errors()],
        )
        fallback = default_timer()
        # Keep the stored version: reading it as 0 would make every CAS write conflict.
        version = raw.get("version") if isinstance(raw, dict) else None
        if isinstance(version, int) and not isinstance(version, bool) and version >= 0:
            fallback["version"] = version
        return fallback
