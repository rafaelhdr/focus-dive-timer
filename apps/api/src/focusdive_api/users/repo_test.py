"""MongoUserRepo contract tests, with the mongoengine ``MongoUser`` replaced by an in-memory stub."""

import asyncio
import contextvars
import threading
import time
from types import SimpleNamespace

import pytest

from focusdive_api.core import mongo
from focusdive_api.timer.schemas import DEFAULT_TIMER
from focusdive_api.users import repo as repo_module
from focusdive_api.users.repo import DEFAULT_PREFERENCES, MongoUserRepo, User

MongoUser = repo_module.MongoUser

CAMEL_TIMER = {
    "isRunning": True,
    "mode": "break",
    "endsAt": 1_700_000_000_000,
    "remainingTime": None,
}


class _StubObjects:
    """The small slice of the mongoengine QuerySet API that MongoUserRepo uses."""

    def __init__(self, *docs: SimpleNamespace) -> None:
        self.docs = list(docs)
        self._filter: dict = {}

    def _matches(self, filters: dict) -> list[SimpleNamespace]:
        return [d for d in self.docs if all(getattr(d, k) == v for k, v in filters.items())]

    def get(self, **filters) -> SimpleNamespace:
        found = self._matches(filters)
        if not found:
            raise MongoUser.DoesNotExist
        return found[0]

    def __call__(self, **filters) -> _StubObjects:
        self._filter = filters
        return self

    def modify(self, *, new: bool, upsert: bool, **changes) -> SimpleNamespace:
        assert new and upsert
        found = self._matches(self._filter)
        if found:
            doc = found[0]
        else:
            doc = _doc(email=self._filter["email"])
            doc.id = f"new-{len(self.docs)}"
            for key, value in changes.items():
                if key.startswith("set_on_insert__"):
                    setattr(doc, key.removeprefix("set_on_insert__"), value)
            self.docs.append(doc)
        return doc

    def update(self, **changes) -> None:
        for doc in self._matches(self._filter):
            for key, value in changes.items():
                setattr(doc, key.removeprefix("set__"), value)


def _doc(email: str = "a@focusdive.app") -> SimpleNamespace:
    return SimpleNamespace(
        id="64b000000000000000000001",
        email=email,
        is_beta_user=False,
        preferences={"focus_beep_volume": 100},
        timer={},
        integrations={},
        slack_token=None,
    )


@pytest.fixture
def stub_objects(monkeypatch) -> _StubObjects:
    objects = _StubObjects(_doc())
    # Patch the module global: touching the real ``MongoUser.objects`` needs a connection.
    stub = SimpleNamespace(objects=objects, DoesNotExist=MongoUser.DoesNotExist)
    monkeypatch.setattr(repo_module, "MongoUser", stub)
    return objects


def test_get_user_returns_none_for_unknown_subject(stub_objects) -> None:
    assert asyncio.run(MongoUserRepo().get_user("missing@focusdive.app")) is None


def test_get_user_returns_domain_user(stub_objects) -> None:
    user = asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))

    assert isinstance(user, User)
    assert user.id == "64b000000000000000000001"
    assert user.email == "a@focusdive.app"


def test_update_preferences_returns_domain_user(stub_objects) -> None:
    repo = MongoUserRepo()
    user = asyncio.run(repo.get_user("a@focusdive.app"))
    assert user is not None

    updated = asyncio.run(repo.update_preferences(user, {"focus_beep_volume": 40}))

    assert isinstance(updated, User)
    assert updated.preferences == {"focus_beep_volume": 40}


def test_update_timer_returns_domain_user(stub_objects) -> None:
    repo = MongoUserRepo()
    user = asyncio.run(repo.get_user("a@focusdive.app"))
    assert user is not None

    updated = asyncio.run(repo.update_timer(user, CAMEL_TIMER))

    assert isinstance(updated, User)
    assert updated.timer == CAMEL_TIMER


def test_get_user_reads_legacy_snake_case_timer_as_camel_case(stub_objects) -> None:
    stub_objects.docs[0].timer = {
        "is_running": True,
        "ends_at": 1_700_000_000_000,
        "mode": "break",
        "remaining_time": None,
    }

    user = asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))

    assert user is not None
    assert user.timer == CAMEL_TIMER


@pytest.mark.parametrize("stored", [None, {}, {"mode": "nap"}, {"isRunning": "maybe"}])
def test_get_user_reads_missing_or_invalid_timer_as_default(stub_objects, stored) -> None:
    stub_objects.docs[0].timer = stored

    user = asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))

    assert user is not None
    assert user.timer == DEFAULT_TIMER
    assert user.timer is not DEFAULT_TIMER  # a copy, never the shared module global


def test_invalid_stored_timer_warning_names_user_and_fields(stub_objects, caplog) -> None:
    stub_objects.docs[0].timer = {"isRunning": True, "mode": "nap", "secret": "x"}

    asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))

    message = caplog.records[-1].getMessage()
    assert "64b000000000000000000001" in message
    assert "['isRunning', 'mode', 'secret']" in message
    assert "mode: literal_error" in message
    assert "a@focusdive.app" not in message
    assert "nap" not in message


def test_upsert_by_email_creates_then_reuses_domain_user(stub_objects) -> None:
    repo = MongoUserRepo()

    created = asyncio.run(repo.upsert_by_email("new@focusdive.app"))
    again = asyncio.run(repo.upsert_by_email("new@focusdive.app"))

    assert isinstance(created, User)
    assert created.email == "new@focusdive.app"
    assert created.preferences == DEFAULT_PREFERENCES
    assert again.id == created.id
    assert len(stub_objects.docs) == 2


def test_repo_calls_do_not_block_the_event_loop(stub_objects, monkeypatch) -> None:
    """A slow Mongo round-trip must not freeze other coroutines (WebSockets) (A21)."""
    fast_get = stub_objects.get

    def slow_get(**filters):
        time.sleep(0.3)  # a blocking PyMongo call
        return fast_get(**filters)

    monkeypatch.setattr(stub_objects, "get", slow_get)

    async def scenario() -> tuple[User | None, int]:
        ticks = 0

        async def ticker() -> None:
            nonlocal ticks
            while True:
                await asyncio.sleep(0.01)
                ticks += 1

        task = asyncio.create_task(ticker())
        user = await MongoUserRepo().get_user("a@focusdive.app")
        task.cancel()
        return user, ticks

    user, ticks = asyncio.run(scenario())

    assert user is not None
    # Blocking the loop would leave the ticker at 0; off the loop it ticks ~30 times.
    assert ticks >= 10


def test_repo_calls_run_on_the_bounded_mongo_pool_with_context(stub_objects, monkeypatch) -> None:
    request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id")
    fast_get = stub_objects.get
    seen: list[tuple[str, str]] = []

    def recording_get(**filters):
        seen.append((threading.current_thread().name, request_id.get("unset")))
        return fast_get(**filters)

    monkeypatch.setattr(stub_objects, "get", recording_get)
    monkeypatch.setattr(mongo.settings, "mongo_max_threads", 2)
    mongo.shutdown_mongo_executor()

    async def scenario() -> None:
        request_id.set("req-1")
        await MongoUserRepo().get_user("a@focusdive.app")

    try:
        asyncio.run(scenario())
        assert mongo.get_mongo_executor()._max_workers == 2
    finally:
        mongo.shutdown_mongo_executor()

    [(thread_name, seen_request_id)] = seen
    assert thread_name.startswith("mongo")
    assert seen_request_id == "req-1"


def test_disconnect_waits_for_in_flight_calls_and_resets_the_pool(monkeypatch) -> None:
    monkeypatch.setattr(mongo, "disconnect", lambda alias: None)
    finished = threading.Event()

    def slow() -> None:
        time.sleep(0.1)
        finished.set()

    mongo.get_mongo_executor().submit(slow)
    mongo.disconnect_mongo()

    assert finished.is_set()
    assert mongo._executor is None
