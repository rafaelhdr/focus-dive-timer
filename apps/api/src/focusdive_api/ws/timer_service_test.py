import asyncio
import time

import pytest

from focusdive_api.services.slack.schemas import DEFAULT_DND_EMOJI, DEFAULT_DND_TEXT
from focusdive_api.services.slack.service import SlackService
from focusdive_api.users.repo import Integrations, SlackIntegration, User

from .timer_service import on_trigger


class RecordingSlackClient:
    """Stands in for the Slack Web API; the real ``SlackService`` logic runs on top."""

    def __init__(self) -> None:
        self.start_calls: list[dict] = []
        self.end_calls: list[dict] = []

    async def dnd_start(self, **kwargs) -> bool:
        self.start_calls.append(kwargs)
        return True

    async def dnd_end(self, **kwargs) -> bool:
        self.end_calls.append(kwargs)
        return True


@pytest.fixture
def client() -> RecordingSlackClient:
    return RecordingSlackClient()


@pytest.fixture
def service(client) -> SlackService:
    return SlackService(slack_client=client, http_client=None)  # type: ignore[arg-type]


def _user(slack: SlackIntegration | None) -> User:
    return User(
        id="u1",
        email="a@b.c",
        is_beta_user=False,
        preferences={},
        timer={},
        integrations=Integrations(slack=slack),
    )


def _focus(user: User, service: SlackService, minutes: int = 25) -> None:
    ends_at = int(time.time() * 1000) + minutes * 60 * 1000
    asyncio.run(on_trigger(user=user, ends_at=ends_at, mode="focus", slack_service=service))


def test_saved_text_and_emoji_are_sent_to_slack(client, service) -> None:
    user = _user(SlackIntegration(slack_token="xoxp-1", dnd_text="Deep work", dnd_emoji=":brain:"))

    _focus(user, service)

    assert len(client.start_calls) == 1
    call = client.start_calls[0]
    assert call["dnd_text"] == "Deep work"
    assert call["dnd_emoji"] == ":brain:"
    assert call["user_token"] == "xoxp-1"
    assert call["duration_minutes"] == 25


def test_disabled_integration_makes_no_slack_call(client, service) -> None:
    user = _user(SlackIntegration(slack_token="xoxp-1", enabled=False))

    _focus(user, service)
    asyncio.run(on_trigger(user=user, ends_at=None, mode="break", slack_service=service))

    assert client.start_calls == []
    assert client.end_calls == []


def test_not_connected_makes_no_slack_call(client, service) -> None:
    _focus(_user(None), service)
    _focus(_user(SlackIntegration(slack_token="")), service)

    assert client.start_calls == []


def test_unsaved_preferences_use_the_shared_defaults(client, service) -> None:
    _focus(_user(SlackIntegration(slack_token="xoxp-1")), service)

    call = client.start_calls[0]
    assert (call["dnd_text"], call["dnd_emoji"]) == (DEFAULT_DND_TEXT, DEFAULT_DND_EMOJI)


def test_empty_saved_values_fall_back_to_defaults(client, service) -> None:
    _focus(_user(SlackIntegration(slack_token="xoxp-1", dnd_text="", dnd_emoji="")), service)

    call = client.start_calls[0]
    assert (call["dnd_text"], call["dnd_emoji"]) == (DEFAULT_DND_TEXT, DEFAULT_DND_EMOJI)


def test_break_ends_dnd(client, service) -> None:
    user = _user(SlackIntegration(slack_token="xoxp-1"))

    asyncio.run(on_trigger(user=user, ends_at=None, mode="break", slack_service=service))

    assert client.start_calls == []
    assert [c["user_token"] for c in client.end_calls] == ["xoxp-1"]
