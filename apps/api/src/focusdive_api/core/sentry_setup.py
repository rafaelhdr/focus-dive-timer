"""Sentry initialisation (sentry-sdk 3).

sentry-sdk 3 removed ``enable_logs`` (logs are on by default) and renamed
``LoggingIntegration(sentry_logs_level=...)`` to ``level=...``. Passing an option
the SDK does not know makes ``sentry_sdk.init`` raise at startup, so the options
live here where a test can exercise them.
"""

import logging
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from focusdive_api.core.logging_scrub import sentry_before_send, sentry_before_send_log


def sentry_options(
    *,
    dsn: str,
    environment: str,
    traces_sample_rate: float,
    profile_session_sample_rate: float,
) -> dict[str, Any]:
    def traces_sampler(ctx: dict) -> float:
        if ctx.get("transaction_context", {}).get("name") == "GET /health":
            return 0
        return traces_sample_rate

    return {
        "dsn": dsn,
        "environment": environment,
        "traces_sampler": traces_sampler,
        "profile_session_sample_rate": profile_session_sample_rate,
        "profile_lifecycle": "trace",
        "before_send": sentry_before_send,
        "before_send_log": sentry_before_send_log,
        "integrations": [LoggingIntegration(level=logging.INFO)],
    }


def init_sentry(**kwargs: Any) -> None:
    sentry_sdk.init(**sentry_options(**kwargs))
