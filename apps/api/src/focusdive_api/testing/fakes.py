from dataclasses import dataclass
from typing import Any

from jose import JWTError

from focusdive_api.emails.deps import Mailer
from focusdive_api.users.repo import (
    DEFAULT_PREFERENCES,
    Integrations,
    SlackIntegration,
    User,
    UserRepo,
)


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


class FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.expirations: dict[str, int] = {}
        self._attempts: dict[str, int] = {}

    async def set(
        self, key: str, value: str, ex: int | None = None, nx: bool = False
    ) -> bool | None:
        # Like redis-py: with nx=True, returns None when the key already exists.
        # Keys never expire on their own here; tests delete them to "wait".
        if nx and key in self.data:
            return None
        self.data[key] = value
        if ex is not None:
            self.expirations[key] = ex
        return True

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def getdel(self, key: str) -> str | None:
        self.expirations.pop(key, None)
        return self.data.pop(key, None)

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            if key in self.data:
                deleted += 1
            self.data.pop(key, None)
            self.expirations.pop(key, None)
            self._attempts.pop(key, None)
        return deleted

    async def incr(self, key):
        self._attempts[key] = int(self.data.get(key, 0)) + 1
        self.data[key] = str(self._attempts[key])
        return self._attempts[key]

    async def ttl(self, key):
        return self.expirations.get(key, -1)

    async def expire(self, key, ttl):
        self.expirations[key] = ttl
        return True


class FakeMailer(Mailer):
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_login_code(self, email: str, code: str) -> None:
        self.sent.append({"email": email, "code": code})


class FakeUserRepo(UserRepo):
    """In-memory stand-in for ``MongoUserRepo`` holding a single user.

    It follows the same contract as the real repo: ``get_user`` returns ``None``
    when the user does not exist (set ``exists = False`` to simulate a deleted
    user), and writes are visible to later reads.
    """

    def __init__(
        self,
        email: str,
        slack_token: str = "",
        slack_enabled: bool = True,
        slack_dnd_emoji: str = ":no_bell:",
        slack_dnd_text: str = "Focus time!",
        *,
        exists: bool = True,
    ) -> None:
        self.upserted = []
        self.email = email
        self.exists = exists
        self.preferences: dict = dict(DEFAULT_PREFERENCES)
        self.timer: dict = {}
        self.now_ms = 1_700_000_000_000  # updatedAt stamp
        self.slack_token = slack_token
        self.slack_enabled = slack_enabled
        self.slack_dnd_emoji = slack_dnd_emoji
        self.slack_dnd_text = slack_dnd_text

    def _integrations(self) -> Integrations:
        slack = None
        if self.slack_token:
            slack = SlackIntegration(
                slack_token=self.slack_token,
                enabled=self.slack_enabled,
                dnd_emoji=self.slack_dnd_emoji,
                dnd_text=self.slack_dnd_text,
            )
        return Integrations(slack=slack)

    def _user(self, user_id: str) -> User:
        return User(
            id=user_id,
            email=self.email,
            is_beta_user=False,
            preferences=self.preferences,
            integrations=self._integrations(),
            timer=self.timer,
        )

    async def get_user(self, subject: str) -> User | None:
        if not self.exists:
            return None
        return self._user(subject)

    async def upsert_by_email(self, email: str) -> User:
        self.upserted.append(email)
        self.email = email
        self.exists = True
        return self._user("user_123")

    async def update_preferences(self, user: User, new_prefs: dict) -> User:
        self.preferences = new_prefs
        return self._user(user.id)

    async def update_timer(
        self, user: User, new_timer: dict, *, base_version: int | None = None
    ) -> User | None:
        current = self.timer.get("version", 0)
        if base_version is not None and base_version != current:
            return None
        self.timer = {**new_timer, "version": current + 1, "updatedAt": self.now_ms}
        return self._user(user.id)

    async def update_slack_connection(
        self,
        user: User,
        slack_token: str,
    ) -> User:
        self.slack_token = slack_token
        return self._user(user.id)

    async def update_slack_preferences(
        self,
        user: User,
        *,
        slack_enabled: bool,
        slack_dnd_emoji: str,
        slack_dnd_text: str,
    ) -> User:
        self.slack_enabled = slack_enabled
        self.slack_dnd_emoji = slack_dnd_emoji
        self.slack_dnd_text = slack_dnd_text
        return self._user(user.id)


def without_clock(msg: dict, key: str = "serverNow") -> dict:
    """Check ``msg`` carries an int server clock under ``key``; return it without."""
    msg = dict(msg)
    assert isinstance(msg.pop(key), int)
    return msg


class FakeTokenService:
    def create_access_token(self, *, user_id: str) -> str:
        return f"access:{user_id}"

    def create_refresh_token(self, *, user_id: str) -> str:
        return f"refresh:{user_id}"

    def decode_token(self, token: str, *, expected_type: str) -> dict:
        """Tokens look like ``<type>:<sub>``; the type must match, like the real service."""
        token_type, _, subject = token.partition(":")
        if token_type not in ("access", "refresh") or not subject:
            raise JWTError("Invalid token")
        if token_type != expected_type:
            raise JWTError("Unexpected token type")
        return {"sub": subject, "type": token_type}

    def issue_token_pair(self, *, user_id: str):
        return TokenPair(access_token=f"access:{user_id}", refresh_token=f"refresh:{user_id}")


class FakeSlackService:
    connected_for_user_id: dict[str, bool] = {}

    def __init__(self):
        self.connected_for_user_id = {}
        self.start_calls = []
        self.stop_calls = []
        self.exchange_calls = []
        self.exchange_response = {
            "ok": True,
            "team": {"id": "T123"},
            "authed_user": {
                "id": "U123",
                "access_token": "xoxp-user-token",
            },
        }

    async def exchange_code_for_token(self, code: str) -> dict:
        self.exchange_calls.append(code)
        return self.exchange_response

    async def get_is_connected(self, user) -> bool:
        return self.connected_for_user_id.get(user.email, False)

    async def start_focus(self, **kwargs) -> bool:
        self.start_calls.append(kwargs)
        return True

    async def stop_focus(self, **kwargs) -> bool:
        self.stop_calls.append(kwargs)
        return True
