"""MongoUserRepo contract tests against an in-memory MongoDB (mongomock).

Real mongoengine queries run here, so the update operators, the ``db_field`` mapping of the
encrypted Slack token and the upsert behaviour are exercised, not a hand-written stub.
"""

import asyncio

import mongomock
import pytest
from mongoengine import connect, disconnect

from focusdive_api.users.mongoengine import User as MongoUser
from focusdive_api.users.repo import (
    DEFAULT_PREFERENCES,
    DEFAULT_SLACK_INTEGRATION,
    MongoUserRepo,
    User,
)
from focusdive_api.users.utils_crypto import decrypt_token

EMAIL = "a@focusdive.app"


@pytest.fixture
def repo():
    disconnect(alias="default")
    connect(
        "focusdive-test",
        host="mongodb://localhost",
        mongo_client_class=mongomock.MongoClient,
        uuidRepresentation="standard",
        alias="default",
    )
    yield MongoUserRepo()
    disconnect(alias="default")


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def user(repo) -> User:
    return _run(repo.upsert_by_email(EMAIL))


def _raw_doc(email: str = EMAIL) -> dict:
    return MongoUser._get_collection().find_one({"email": email})


def test_get_user_returns_none_for_unknown_subject(repo) -> None:
    assert _run(repo.get_user("missing@focusdive.app")) is None


def test_get_user_returns_domain_user(repo, user) -> None:
    found = _run(repo.get_user(EMAIL))

    assert isinstance(found, User)
    assert found.id == user.id
    assert found.email == EMAIL


def test_upsert_by_email_creates_user_with_defaults(repo) -> None:
    created = _run(repo.upsert_by_email("new@focusdive.app"))

    assert isinstance(created, User)
    assert created.email == "new@focusdive.app"
    assert created.is_beta_user is False
    assert created.preferences == DEFAULT_PREFERENCES
    assert created.timer == {}


def test_upsert_by_email_reuses_the_user_and_keeps_its_data(repo, user) -> None:
    _run(repo.update_preferences(user, {"focus_beep_volume": 40}))

    again = _run(repo.upsert_by_email(EMAIL))

    assert again.id == user.id
    assert again.preferences == {"focus_beep_volume": 40}
    assert MongoUser.objects(email=EMAIL).count() == 1


def test_update_preferences_returns_and_persists(repo, user) -> None:
    updated = _run(repo.update_preferences(user, {"focus_beep_volume": 40}))

    assert isinstance(updated, User)
    assert updated.preferences == {"focus_beep_volume": 40}
    assert _run(repo.get_user(EMAIL)).preferences == {"focus_beep_volume": 40}


def test_update_timer_returns_and_persists(repo, user) -> None:
    updated = _run(repo.update_timer(user, {"mode": "focus", "isRunning": True}))

    assert updated.timer == {"mode": "focus", "isRunning": True}
    assert _raw_doc()["timer"] == {"mode": "focus", "isRunning": True}


def test_slack_token_is_encrypted_at_rest_and_decrypted_on_read(repo, user) -> None:
    updated = _run(repo.update_slack_connection(user, slack_token="xoxp-secret"))

    stored = _raw_doc()["slack_token"]
    assert stored != "xoxp-secret"
    assert "xoxp" not in stored
    assert decrypt_token(stored) == "xoxp-secret"

    assert updated.integrations.slack.slack_token == "xoxp-secret"
    assert _run(repo.get_user(EMAIL)).integrations.slack.slack_token == "xoxp-secret"


def test_disconnecting_slack_clears_the_token(repo, user) -> None:
    _run(repo.update_slack_connection(user, slack_token="xoxp-secret"))

    updated = _run(repo.update_slack_connection(user, slack_token=""))

    assert _raw_doc()["slack_token"] == ""
    assert not updated.integrations.slack.slack_token


def test_slack_preferences_default_until_saved(repo, user) -> None:
    slack = user.integrations.slack

    assert slack.enabled == DEFAULT_SLACK_INTEGRATION["slack_enabled"]
    assert slack.dnd_emoji == DEFAULT_SLACK_INTEGRATION["slack_dnd_emoji"]
    assert slack.dnd_text == DEFAULT_SLACK_INTEGRATION["slack_dnd_text"]


def test_update_slack_preferences_persists_under_integrations(repo, user) -> None:
    updated = _run(
        repo.update_slack_preferences(
            user, slack_enabled=False, slack_dnd_emoji=":brain:", slack_dnd_text="Deep work"
        )
    )

    assert (updated.integrations.slack.enabled, updated.integrations.slack.dnd_emoji) == (
        False,
        ":brain:",
    )
    assert updated.integrations.slack.dnd_text == "Deep work"
    assert _raw_doc()["integrations"] == {
        "slack_enabled": False,
        "slack_dnd_emoji": ":brain:",
        "slack_dnd_text": "Deep work",
    }
