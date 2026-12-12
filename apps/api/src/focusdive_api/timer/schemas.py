from __future__ import annotations

from typing import Literal, TypedDict

TimerMode = Literal["focus", "break"]


class TimerState(TypedDict):
    isRunning: bool
    endsAt: int | None
    mode: TimerMode
    remainingTime: int | None
    # Set by the server on every write (A15); 0 for a timer never written with one.
    version: int
    updatedAt: int | None  # server clock, ms since the epoch


DEFAULT_TIMER: TimerState = {
    "isRunning": False,
    "endsAt": None,
    "mode": "focus",
    "remainingTime": None,
    "version": 0,
    "updatedAt": None,
}
