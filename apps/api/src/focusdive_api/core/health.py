"""Readiness probe (`/health/ready`); liveness (`/health`) lives in main.py.

`/health` only says the process serves HTTP; the Docker HEALTHCHECK uses it so
a Mongo or Redis outage does not get the API container restarted in a loop.
`/health/ready` also pings Mongo and Redis, for a deploy platform's readiness
check or for debugging.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from mongoengine.connection import get_db
from redis.asyncio import Redis

from focusdive_api.core.redis import get_redis

logger = logging.getLogger(__name__)

PING_TIMEOUT_SECONDS = 2.0

router = APIRouter(prefix="/health", tags=["health"])

Ping = Callable[[], Awaitable[object]]


def get_mongo_ping() -> Ping:
    async def ping() -> object:
        # pymongo is sync here; keep it off the event loop.
        return await asyncio.to_thread(get_db().command, "ping")

    return ping


async def _check(name: str, ping: Ping) -> bool:
    try:
        await asyncio.wait_for(ping(), timeout=PING_TIMEOUT_SECONDS)
        return True
    except Exception as e:
        logger.warning("Readiness check failed for %s: %s", name, type(e).__name__)
        return False


@router.get("/ready")
async def ready(
    redis: Redis = Depends(get_redis),
    mongo_ping: Ping = Depends(get_mongo_ping),
) -> JSONResponse:
    mongo_ok, redis_ok = await asyncio.gather(
        _check("mongo", mongo_ping),
        _check("redis", redis.ping),
    )
    ok = mongo_ok and redis_ok
    return JSONResponse(
        status_code=200 if ok else 503,
        content={
            "ok": ok,
            "mongo": "ok" if mongo_ok else "error",
            "redis": "ok" if redis_ok else "error",
        },
    )
