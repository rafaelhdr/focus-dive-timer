from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field

from focusdive_api.timer.models import now_ms
from focusdive_api.timer.schemas import TimerState


class MeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: EmailStr
    is_beta_user: bool


class LoginIn(BaseModel):
    email: EmailStr


class LoginOut(BaseModel):
    message: str


class VerifyIn(BaseModel):
    token: str = Field(min_length=6, max_length=6)
    email: EmailStr


class VerifyOut(BaseModel):
    access_token: str
    refresh_token: str


class RefreshOut(BaseModel):
    access_token: str
    refresh_token: str


class UserPreferencesInOut(BaseModel):
    alarm_sound: Literal["minimalistic", "wooden", "snappy", "level"] = "minimalistic"
    focus_beep_enabled: bool = True
    focus_beep_volume: int = Field(100, ge=0, le=100)
    autostart_focus: bool = True
    autostart_break: bool = True
    default_focus_duration: int = Field(25, ge=1)
    default_break_duration: int = Field(5, ge=1)


# REST timer body: snake_case on the wire, camelCase also accepted on input. Storage and
# broadcasts use the canonical camelCase form (timer.models.Timer). A comment, not a
# docstring, so the OpenAPI schema (and the generated client) stays unchanged.
class TimerInOut(BaseModel):
    is_running: bool = Field(validation_alias=AliasChoices("is_running", "isRunning"))
    ends_at: int | None = Field(validation_alias=AliasChoices("ends_at", "endsAt"))
    mode: Literal["focus", "break"]
    remaining_time: int | None = Field(
        validation_alias=AliasChoices("remaining_time", "remainingTime")
    )
    # Optional during the transition (A15): without it the write is last-write-wins.
    base_version: int | None = Field(
        None, validation_alias=AliasChoices("base_version", "baseVersion")
    )


class TimerOut(BaseModel):
    is_running: bool
    ends_at: int | None
    mode: Literal["focus", "break"]
    remaining_time: int | None
    version: int
    updated_at: int | None
    server_now: int

    @classmethod
    def from_state(cls, timer: TimerState) -> TimerOut:
        return cls(
            is_running=timer["isRunning"],
            ends_at=timer["endsAt"],
            mode=timer["mode"],
            remaining_time=timer["remainingTime"],
            version=timer["version"],
            updated_at=timer["updatedAt"],
            server_now=now_ms(),
        )
