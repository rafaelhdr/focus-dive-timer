from typing import Literal

from pydantic import BaseModel


class SlackConnectIn(BaseModel):
    code: str
    # From POST /oauth-state, echoed back by Slack. Optional in the schema so an old client
    # gets a clear 400 "Invalid OAuth state" (after the usual 404 for a missing user).
    state: str | None = None


class SlackConnectOut(BaseModel):
    status: str


class SlackDisconnectOut(BaseModel):
    status: str
    # False when Slack could not revoke the token: it was cleared here, but the user
    # should also remove the app in Slack to cut access there.
    revoked: bool = True


class SlackStatusOut(BaseModel):
    is_connected: bool


class SlackTestIn(BaseModel):
    action: Literal["start", "stop"]
    dnd_text: str | None = None
    dnd_emoji: str | None = None


class SlackTestOut(BaseModel):
    success: bool
    message: str | None = None


class SlackPreferencesInOut(BaseModel):
    slack_enabled: bool
    slack_dnd_emoji: str
    slack_dnd_text: str
