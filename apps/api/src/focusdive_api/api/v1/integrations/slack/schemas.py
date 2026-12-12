from typing import Literal

from pydantic import BaseModel, Field


class SlackConnectIn(BaseModel):
    code: str


class SlackConnectOut(BaseModel):
    status: str


class SlackDisconnectOut(BaseModel):
    status: str


class SlackStatusOut(BaseModel):
    is_connected: bool


class SlackTestIn(BaseModel):
    action: Literal["start", "stop"]
    dnd_text: str | None = None
    dnd_emoji: str | None = None


class SlackTestOut(BaseModel):
    success: bool
    message: str | None = None


# Slack limits: status_text is at most 100 characters; status_emoji is a ":shortcode:".
# An empty value is allowed and means "use the default" (see services/slack/schemas.py).
SLACK_STATUS_TEXT_MAX_LENGTH = 100
SLACK_EMOJI_PATTERN = r"^(:[a-z0-9_+'-]+:)?$"


class SlackPreferencesOut(BaseModel):
    # Unconstrained on purpose: values saved before validation existed must still load.
    slack_enabled: bool
    slack_dnd_emoji: str
    slack_dnd_text: str


class SlackPreferencesIn(SlackPreferencesOut):
    slack_dnd_emoji: str = Field(max_length=100, pattern=SLACK_EMOJI_PATTERN)
    slack_dnd_text: str = Field(max_length=SLACK_STATUS_TEXT_MAX_LENGTH)
