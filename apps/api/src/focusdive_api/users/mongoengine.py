from datetime import UTC, datetime

from mongoengine import (
    BooleanField,
    DateTimeField,
    DictField,
    Document,
    EmailField,
    StringField,
)

from .utils_crypto import decrypt_token


def _utcnow() -> datetime:
    return datetime.now(UTC)


class User(Document):
    # Existing documents still carry fields removed here (stripe_customer_id,
    # spotify_*, slack_team_id, slack_user_id). Without strict=False, loading such a
    # document raises FieldDoesNotExist. The data stays in Mongo untouched.
    meta = {"strict": False}

    email = EmailField(required=True, unique=True)
    created = DateTimeField(default=_utcnow)
    updated = DateTimeField(default=_utcnow)
    is_beta_user = BooleanField(default=False)

    timer = DictField(default=dict)
    integrations = DictField(default=dict)
    preferences = DictField(default=dict)

    # Encrypted at rest; MongoUserRepo writes it with encrypt_token.
    _slack_token = StringField(db_field="slack_token")

    @property
    def slack_token(self):
        return decrypt_token(self._slack_token) if self._slack_token else None
