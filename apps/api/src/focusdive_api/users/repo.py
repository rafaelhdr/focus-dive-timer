import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from focusdive_api.timer.models import normalize_timer, now_ms

from .mongoengine import User as MongoUser
from .utils_crypto import InvalidToken, encrypt_token

logger = logging.getLogger(__name__)

# User ids already warned about an undecryptable Slack token in this process.
_undecryptable_token_users: set[str] = set()

DEFAULT_PREFERENCES = {
    "focus_beep_enabled": True,
    "focus_beep_volume": 100,
    "alarm_sound": "minimalistic",
    "autostart_break": True,
    "autostart_focus": True,
    "default_focus_duration": 25,
    "default_break_duration": 5,
}


DEFAULT_SLACK_INTEGRATION = {
    "slack_enabled": True,
    "slack_dnd_emoji": ":no_bell:",
    "slack_dnd_text": "Focus time!",
}


@dataclass(frozen=True)
class SlackIntegration:
    slack_token: str
    enabled: bool = True
    dnd_emoji: str = ":no_bell:"
    dnd_text: str = "Focus time!"


@dataclass(frozen=True)
class Integrations:
    slack: SlackIntegration | None = None


@dataclass(frozen=True)
class User:
    id: str
    email: str
    is_beta_user: bool
    preferences: dict
    timer: dict
    integrations: Integrations = Integrations()


class UserRepo(Protocol):
    async def get_user(self, subject: str) -> User | None: ...

    async def upsert_by_email(self, email: str) -> User: ...

    async def update_preferences(self, user: User, new_prefs: dict) -> User: ...

    async def update_timer(
        self, user: User, new_timer: dict, *, base_version: int | None = None
    ) -> User | None: ...

    async def update_slack_connection(
        self,
        user: User,
        slack_token: str,
    ) -> User: ...

    async def update_slack_preferences(
        self,
        user: User,
        *,
        slack_enabled: bool,
        slack_dnd_emoji: str,
        slack_dnd_text: str,
    ) -> User: ...


class MongoUserRepo:
    TIMER_WRITE_ATTEMPTS = 3  # for writes without base_version; see update_timer

    def _build_slack_integration(self, doc: MongoUser) -> SlackIntegration:
        raw_integrations = getattr(doc, "integrations", {}) or {}
        try:
            slack_token = doc.slack_token or ""
        except InvalidToken:
            # The stored token was encrypted with a key we no longer have (for
            # example, the JWT secret was rotated before a dedicated encryption
            # key was configured). Treat Slack as disconnected instead of
            # failing every request; reconnecting re-encrypts with the current key.
            # get_user runs on every request: warn once per user per process.
            user_id = str(doc.id)
            level = logging.DEBUG if user_id in _undecryptable_token_users else logging.WARNING
            _undecryptable_token_users.add(user_id)
            logger.log(
                level,
                "Could not decrypt Slack token for user %s; treating Slack as disconnected",
                user_id,
            )
            slack_token = ""

        return SlackIntegration(
            slack_token=slack_token,
            enabled=raw_integrations.get(
                "slack_enabled",
                DEFAULT_SLACK_INTEGRATION["slack_enabled"],
            ),
            dnd_emoji=raw_integrations.get(
                "slack_dnd_emoji",
                DEFAULT_SLACK_INTEGRATION["slack_dnd_emoji"],
            ),
            dnd_text=raw_integrations.get(
                "slack_dnd_text",
                DEFAULT_SLACK_INTEGRATION["slack_dnd_text"],
            ),
        )

    def _to_user(self, doc: MongoUser) -> User:
        return User(
            id=str(doc.id),
            email=doc.email,
            integrations=Integrations(
                slack=self._build_slack_integration(doc),
            ),
            is_beta_user=bool(getattr(doc, "is_beta_user", False)),
            preferences=getattr(doc, "preferences", {}) or {},
            timer=normalize_timer(getattr(doc, "timer", None), owner=str(doc.id)),
        )

    async def _reload(self, user: User) -> User:
        return self._to_user(MongoUser.objects.get(id=user.id))

    async def get_user(self, subject: str) -> User | None:
        try:
            doc = MongoUser.objects.get(email=subject)
            logger.debug(
                "Found user in DB: %s (beta: %s)", doc.id, getattr(doc, "is_beta_user", False)
            )
        except MongoUser.DoesNotExist:
            return None

        return self._to_user(doc)

    async def upsert_by_email(self, email: str) -> User:
        now = datetime.now(UTC)
        doc = MongoUser.objects(email=email).modify(
            new=True,
            upsert=True,
            set_on_insert__email=email,
            set_on_insert__is_beta_user=False,
            set_on_insert__created=now,
            set_on_insert__preferences=DEFAULT_PREFERENCES,
            set__updated=now,
        )

        return self._to_user(doc)

    async def update_preferences(self, user: User, new_prefs: dict) -> User:
        MongoUser.objects(id=user.id).update(set__preferences=new_prefs)
        return await self._reload(user)

    async def update_timer(
        self, user: User, new_timer: dict, *, base_version: int | None = None
    ) -> User | None:
        """Store ``new_timer`` as the next version, atomically (A15).

        With ``base_version``, the write only applies while the stored version still
        equals it; otherwise nothing changes and ``None`` is returned (a conflict).
        Without it (old clients), the write always applies (last write wins): it retries
        the compare-and-set if another writer slips in between the read and the write,
        and the final attempt writes unconditionally, so an old client never conflicts.
        """
        attempts = 1 if base_version is not None else self.TIMER_WRITE_ATTEMPTS
        for attempt in range(1, attempts + 1):
            if base_version is not None:
                expected = base_version
            else:
                expected = (await self._reload(user)).timer["version"]
            stored = {**new_timer, "version": expected + 1, "updatedAt": now_ms()}
            filters: dict = {"id": user.id}
            if base_version is not None or attempt < attempts:
                # Timers stored before versioning have no "version": match them as 0.
                allowed = [expected, None] if expected == 0 else [expected]
                filters["timer__version__in"] = allowed
            # Last legacy attempt: unconditional. Under that much contention another
            # writer may store the same version number; its state is still the newer one.
            if MongoUser.objects(**filters).update(set__timer=stored):
                return await self._reload(user)
        return None

    async def update_slack_connection(
        self,
        user: User,
        slack_token: str,
    ) -> User:
        encrypted_token = encrypt_token(slack_token) if slack_token else ""
        MongoUser.objects(id=user.id).update(
            set___slack_token=encrypted_token,
        )
        return await self._reload(user)

    async def update_slack_preferences(
        self,
        user: User,
        *,
        slack_enabled: bool,
        slack_dnd_emoji: str,
        slack_dnd_text: str,
    ) -> User:
        MongoUser.objects(id=user.id).update(
            set__integrations__slack_enabled=slack_enabled,
            set__integrations__slack_dnd_emoji=slack_dnd_emoji,
            set__integrations__slack_dnd_text=slack_dnd_text,
        )
        return await self._reload(user)


def get_user_repo() -> UserRepo:
    return MongoUserRepo()
