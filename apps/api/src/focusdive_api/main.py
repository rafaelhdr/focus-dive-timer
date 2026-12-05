import logging
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sentry_sdk.integrations.logging import LoggingIntegration

from focusdive_api.api.v1.router import router as v1_router
from focusdive_api.core.logging_scrub import (
    install_log_scrubber,
    sentry_before_send,
    sentry_before_send_log,
)
from focusdive_api.core.mongo import connect_mongo, disconnect_mongo
from focusdive_api.core.settings import settings
from focusdive_api.ws.router import router as ws_router

if settings.sentry_dsn:

    def _traces_sampler(ctx: dict) -> float:
        if ctx.get("transaction_context", {}).get("name") == "GET /health":
            return 0
        return settings.sentry_traces_sample_rate

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment="development" if settings.debug else "production",
        traces_sampler=_traces_sampler,
        profile_session_sample_rate=settings.sentry_profile_session_sample_rate,
        profile_lifecycle="trace",
        enable_logs=True,
        before_send=sentry_before_send,
        before_send_log=sentry_before_send_log,
        integrations=[
            LoggingIntegration(sentry_logs_level=logging.INFO),
        ],
    )

origins = [
    "https://focusdive.app",
    "http://localhost:8080",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    connect_mongo()
    yield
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
        allow_origin_regex=r"^(chrome-extension|moz-extension)://[a-z0-9-]+$",
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
