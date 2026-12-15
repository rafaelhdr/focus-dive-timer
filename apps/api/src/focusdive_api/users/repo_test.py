"""MongoUserRepo contract tests, with the mongoengine ``MongoUser`` replaced by an in-memory stub."""

import asyncio
from types import SimpleNamespace

import pytest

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

    @staticmethod
    def _value(doc: SimpleNamespace, path: str):
        """``timer__version`` -> doc.timer["version"]; a missing key reads as None (like Mongo)."""
        attr, *keys = path.split("__")
        value = getattr(doc, attr)
        for key in keys:
            value = (value or {}).get(key)
        return value

    def _matches(self, filters: dict) -> list[SimpleNamespace]:
        def ok(doc: SimpleNamespace, key: str, want) -> bool:
            if key.endswith("__in"):
                return self._value(doc, key.removesuffix("__in")) in want
            return self._value(doc, key) == want

        return [d for d in self.docs if all(ok(d, k, v) for k, v in filters.items())]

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

    def update(self, **changes) -> int:
        matched = self._matches(self._filter)
        for doc in matched:
            for key, value in changes.items():
                setattr(doc, key.removeprefix("set__"), value)
        return len(matched)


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
    assert updated.timer == {**CAMEL_TIMER, "version": 1, "updatedAt": updated.timer["updatedAt"]}
    assert isinstance(updated.timer["updatedAt"], int)


def test_get_user_reads_legacy_snake_case_timer_as_camel_case(stub_objects) -> None:
    stub_objects.docs[0].timer = {
        "is_running": True,
        "ends_at": 1_700_000_000_000,
        "mode": "break",
        "remaining_time": None,
    }

    user = asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))

    assert user is not None
    assert user.timer == {**CAMEL_TIMER, "version": 0, "updatedAt": None}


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


def _write(repo: MongoUserRepo, base_version: int | None) -> User | None:
    user = asyncio.run(repo.get_user("a@focusdive.app"))
    assert user is not None
    return asyncio.run(repo.update_timer(user, CAMEL_TIMER, base_version=base_version))


class TestTimerVersioning:
    """A15: the server assigns versions; a stale baseVersion is rejected atomically."""

    def test_legacy_timer_without_version_accepts_base_version_0(self, stub_objects) -> None:
        stub_objects.docs[0].timer = {"isRunning": False, "mode": "focus"}

        updated = _write(MongoUserRepo(), base_version=0)

        assert updated is not None
        assert updated.timer["version"] == 1

    def test_matching_base_version_applies_and_increments(self, stub_objects) -> None:
        repo = MongoUserRepo()
        _write(repo, base_version=None)

        updated = _write(repo, base_version=1)

        assert updated is not None
        assert updated.timer["version"] == 2

    def test_concurrent_writers_with_the_same_base_version(self, stub_objects) -> None:
        repo = MongoUserRepo()

        first = _write(repo, base_version=0)
        second = _write(repo, base_version=0)  # wrote from the same state as `first`

        assert first is not None
        assert second is None  # conflict: nothing written
        assert stub_objects.docs[0].timer["version"] == 1

    def test_stale_base_version_changes_nothing(self, stub_objects) -> None:
        stub_objects.docs[0].timer = {**CAMEL_TIMER, "mode": "focus", "version": 5}

        assert _write(MongoUserRepo(), base_version=4) is None
        assert stub_objects.docs[0].timer == {**CAMEL_TIMER, "mode": "focus", "version": 5}

    def test_write_without_base_version_retries_when_another_writer_slips_in(
        self, stub_objects, monkeypatch
    ) -> None:
        real_update = stub_objects.update
        raced = []

        def racing_update(**changes) -> int:
            if not raced:  # another device writes between our read and our write
                raced.append(True)
                stub_objects.docs[0].timer = {**CAMEL_TIMER, "version": 7}
            return real_update(**changes)

        monkeypatch.setattr(stub_objects, "update", racing_update)

        updated = _write(MongoUserRepo(), base_version=None)

        assert updated is not None
        assert updated.timer["version"] == 8  # applied on top of the other write

    def test_write_without_base_version_never_conflicts_under_contention(
        self, stub_objects, monkeypatch
    ) -> None:
        # Old clients send no base_version and expect last-write-wins, never a 409.
        real_update = stub_objects.update
        version = [10]

        def always_racing_update(**changes) -> int:
            if "timer__version__in" in stub_objects._filter:
                version[0] += 1  # another device wins every compare-and-set
                stub_objects.docs[0].timer = {**CAMEL_TIMER, "version": version[0]}
            return real_update(**changes)

        monkeypatch.setattr(stub_objects, "update", always_racing_update)

        updated = _write(MongoUserRepo(), base_version=None)

        assert updated is not None
        assert updated.timer["mode"] == CAMEL_TIMER["mode"]
        assert updated.timer["version"] == version[0] + 1

    def test_invalid_stored_timer_keeps_its_version_so_writes_can_succeed(
        self, stub_objects
    ) -> None:
        stub_objects.docs[0].timer = {"mode": "nap", "version": 4}
        user = asyncio.run(MongoUserRepo().get_user("a@focusdive.app"))
        assert user is not None and user.timer["version"] == 4

        updated = _write(MongoUserRepo(), base_version=4)

        assert updated is not None
        assert updated.timer["version"] == 5
