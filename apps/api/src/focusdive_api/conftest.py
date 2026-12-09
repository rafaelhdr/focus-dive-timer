import os

# `settings = Settings()` runs at import time and requires these variables.
# Provide dummy values so `uv run pytest` works without exporting anything.
# Tests use fakes for Mongo, Redis, Slack and JWT; real values are never needed.
for _key, _value in {
    "FOCUSDIVE_JWT_SECRET": "test-jwt-secret",
    "FOCUSDIVE_MONGO_URI": "mongodb://localhost:27017",
    "FOCUSDIVE_MONGO_DB": "focusdive_test",
    "FOCUSDIVE_SLACK_CLIENT_ID": "test-slack-client-id",
    "FOCUSDIVE_SLACK_CLIENT_SECRET": "test-slack-client-secret",
    "FOCUSDIVE_SLACK_REDIRECT_URI": "http://localhost:8080/slack/connect",
}.items():
    os.environ.setdefault(_key, _value)

from dataclasses import dataclass  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from focusdive_api.core.jwt import get_token_service  # noqa: E402
from focusdive_api.core.redis import get_redis  # noqa: E402
from focusdive_api.emails.deps import get_mailer  # noqa: E402
from focusdive_api.main import app  # noqa: E402
from focusdive_api.services.slack.service import get_slack_service  # noqa: E402
from focusdive_api.testing.fakes import (  # noqa: E402
    FakeMailer,
    FakeRedis,
    FakeSlackService,
    FakeTokenService,
    FakeUserRepo,
)
from focusdive_api.users.repo import get_user_repo  # noqa: E402

EMAIL = "test@focusdive.app"
SLACK_TOKEN = "xoxp-fake-token-for-testing"


@pytest.fixture
def email():
    return EMAIL


@dataclass
class TestContext:
    client: TestClient
    redis: FakeRedis
    mailer: FakeMailer
    tokens: FakeTokenService
    slack: FakeSlackService
    user_repo: FakeUserRepo


@pytest.fixture
def ctx():
    fake_redis = FakeRedis()
    fake_mailer = FakeMailer()
    fake_tokens = FakeTokenService()
    fake_slack = FakeSlackService()
    fake_user_repo = FakeUserRepo(EMAIL, SLACK_TOKEN)

    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.dependency_overrides[get_mailer] = lambda: fake_mailer
    app.dependency_overrides[get_token_service] = lambda: fake_tokens
    app.dependency_overrides[get_slack_service] = lambda: fake_slack
    app.dependency_overrides[get_user_repo] = lambda: fake_user_repo

    with TestClient(app) as c:
        yield TestContext(
            client=c,
            redis=fake_redis,
            mailer=fake_mailer,
            tokens=fake_tokens,
            slack=fake_slack,
            user_repo=fake_user_repo,
        )

    app.dependency_overrides.clear()
