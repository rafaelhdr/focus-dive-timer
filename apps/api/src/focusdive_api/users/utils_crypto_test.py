import logging

import pytest
from bson import ObjectId
from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr, ValidationError

from focusdive_api.core.settings import Settings, settings
from focusdive_api.users.mongoengine import User as MongoUser
from focusdive_api.users.repo import MongoUserRepo
from focusdive_api.users.utils_crypto import decrypt_token, encrypt_token

SLACK_TOKEN = "xoxp-test-token"


@pytest.fixture
def configure(monkeypatch):
    def _configure(*, keys: list[str] | None = None, jwt_secret: str = "jwt-a", legacy=True):
        monkeypatch.setattr(settings, "jwt_secret", SecretStr(jwt_secret))
        monkeypatch.setattr(
            settings,
            "token_encryption_keys",
            SecretStr(",".join(keys)) if keys is not None else None,
        )
        monkeypatch.setattr(settings, "token_encryption_legacy_fallback", legacy)

    return _configure


def test_round_trip_with_dedicated_key_uses_that_key(configure):
    key = Fernet.generate_key().decode()
    configure(keys=[key])

    ciphertext = encrypt_token(SLACK_TOKEN)

    assert decrypt_token(ciphertext) == SLACK_TOKEN
    assert Fernet(key).decrypt(ciphertext.encode()).decode() == SLACK_TOKEN


def test_dedicated_key_survives_jwt_secret_rotation(configure):
    key = Fernet.generate_key().decode()
    configure(keys=[key], jwt_secret="jwt-a")
    ciphertext = encrypt_token(SLACK_TOKEN)

    configure(keys=[key], jwt_secret="jwt-b")

    assert decrypt_token(ciphertext) == SLACK_TOKEN


def test_legacy_ciphertext_still_decrypts_after_adding_a_key(configure):
    configure(keys=None)
    legacy_ciphertext = encrypt_token(SLACK_TOKEN)

    configure(keys=[Fernet.generate_key().decode()])

    assert decrypt_token(legacy_ciphertext) == SLACK_TOKEN


def test_legacy_fallback_can_be_disabled(configure):
    configure(keys=None)
    legacy_ciphertext = encrypt_token(SLACK_TOKEN)

    configure(keys=[Fernet.generate_key().decode()], legacy=False)

    with pytest.raises(InvalidToken):
        decrypt_token(legacy_ciphertext)


def test_rotation_keeps_old_key_for_decrypt(configure):
    old_key = Fernet.generate_key().decode()
    new_key = Fernet.generate_key().decode()
    configure(keys=[old_key])
    old_ciphertext = encrypt_token(SLACK_TOKEN)

    configure(keys=[new_key, old_key])

    assert decrypt_token(old_ciphertext) == SLACK_TOKEN
    assert Fernet(new_key).decrypt(encrypt_token(SLACK_TOKEN).encode()).decode() == SLACK_TOKEN


def test_invalid_key_is_rejected_at_startup():
    with pytest.raises(ValidationError):
        Settings(
            jwt_secret="x",
            mongo_uri="mongodb://localhost",
            mongo_db="t",
            slack_client_id="x",
            slack_client_secret="x",
            slack_redirect_uri="http://x",
            token_encryption_keys="not-a-fernet-key",
        )


def test_undecryptable_slack_token_is_treated_as_disconnected(configure):
    configure(keys=None, jwt_secret="jwt-a")
    doc = MongoUser(email="a@focusdive.app", integrations={"slack_dnd_text": "Deep work"})
    doc._slack_token = encrypt_token(SLACK_TOKEN)

    # The JWT secret is rotated and no dedicated key was ever configured.
    configure(keys=None, jwt_secret="jwt-b")

    slack = MongoUserRepo()._build_slack_integration(doc)

    assert slack.slack_token == ""
    assert slack.dnd_text == "Deep work"


def test_undecryptable_token_warns_once_per_user(configure, caplog):
    configure(keys=None, jwt_secret="jwt-a")
    doc = MongoUser(id=ObjectId(), email="b@focusdive.app")
    doc._slack_token = encrypt_token(SLACK_TOKEN)
    configure(keys=None, jwt_secret="jwt-b")
    repo = MongoUserRepo()

    with caplog.at_level(logging.DEBUG, logger="focusdive_api.users.repo"):
        for _ in range(3):
            repo._build_slack_integration(doc)

    levels = [r.levelno for r in caplog.records if "Could not decrypt" in r.getMessage()]
    assert levels == [logging.WARNING, logging.DEBUG, logging.DEBUG]


def test_disabling_legacy_fallback_requires_a_key():
    with pytest.raises(ValidationError, match="requires token_encryption_keys"):
        Settings(
            jwt_secret="x",
            mongo_uri="mongodb://localhost",
            mongo_db="t",
            slack_client_id="x",
            slack_client_secret="x",
            slack_redirect_uri="http://x",
            token_encryption_keys="",
            token_encryption_legacy_fallback=False,
        )
