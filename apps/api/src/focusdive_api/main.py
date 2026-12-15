import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from focusdive_api.api.v1.router import router as v1_router
from focusdive_api.core.logging_scrub import install_log_scrubber
from focusdive_api.core.mongo import connect_mongo, disconnect_mongo
from focusdive_api.core.redis import get_redis
from focusdive_api.core.sentry_setup import init_sentry
from focusdive_api.core.settings import settings
from focusdive_api.ws.connections import manager as timer_connections
from focusdive_api.ws.router import router as ws_router

if settings.sentry_dsn:
    init_sentry(
        dsn=settings.sentry_dsn,
        environment="development" if settings.debug else "production",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        profile_session_sample_rate=settings.sentry_profile_session_sample_rate,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # uvicorn/fastapi-cli set up their handlers after import; cover them too.
    install_log_scrubber()
    connect_mongo()
    # Honour test overrides of get_redis so tests run the fan-out against a fake.
    timer_connections.start(app.dependency_overrides.get(get_redis, get_redis)())
    yield
    await timer_connections.stop()
    disconnect_mongo()


def create_app() -> FastAPI:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    install_log_scrubber()
    app = FastAPI(
        title="FocusDive API",
        lifespan=lifespan,
    )

    app.include_router(v1_router)
    app.include_router(ws_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=settings.cors_origin_regex,
        allow_origins=settings.cors_origins,
        # Auth is a bearer header, not cookies, so no credentialed CORS.
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        # Let the web app and extension read the 429 back-off.
        expose_headers=["Retry-After"],
    )

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
