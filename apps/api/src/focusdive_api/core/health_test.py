import asyncio

import pytest
from fastapi.testclient import TestClient

from focusdive_api.core import health
from focusdive_api.core.health import get_mongo_ping
from focusdive_api.core.redis import get_redis
from focusdive_api.main import app


class PingRedis:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok

    async def ping(self) -> bool:
        if not self.ok:
            raise ConnectionError("redis down")
        return True


def mongo_ping(ok: bool = True, hang: bool = False):
    async def ping() -> dict:
        if hang:
            await asyncio.sleep(10)
        if not ok:
            raise ConnectionError("mongo down")
        return {"ok": 1}

    return ping


@pytest.fixture
def client():
    # No `with`: the lifespan (real Mongo connection) does not run.
    yield TestClient(app)
    app.dependency_overrides.clear()


def override(redis_ok=True, mongo_ok=True, mongo_hang=False):
    app.dependency_overrides[get_redis] = lambda: PingRedis(redis_ok)
    app.dependency_overrides[get_mongo_ping] = lambda: mongo_ping(mongo_ok, mongo_hang)


def test_liveness_does_not_touch_dependencies(client):
    override(redis_ok=False, mongo_ok=False)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_ready_when_mongo_and_redis_answer(client):
    override()

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "mongo": "ok", "redis": "ok"}


@pytest.mark.parametrize(
    ("redis_ok", "mongo_ok", "expected"),
    [
        (False, True, {"ok": False, "mongo": "ok", "redis": "error"}),
        (True, False, {"ok": False, "mongo": "error", "redis": "ok"}),
    ],
)
def test_not_ready_when_a_dependency_fails(client, redis_ok, mongo_ok, expected):
    override(redis_ok=redis_ok, mongo_ok=mongo_ok)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == expected


def test_hanging_dependency_times_out(client, monkeypatch):
    monkeypatch.setattr(health, "PING_TIMEOUT_SECONDS", 0.05)
    override(mongo_hang=True)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["mongo"] == "error"


def test_mongo_ping_without_connection_is_not_ready(client):
    # Real get_mongo_ping, no mongoengine connection registered in tests.
    app.dependency_overrides[get_redis] = lambda: PingRedis()

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["mongo"] == "error"
