"""Sentry initialisation that works on sentry-sdk 2.x and 3.x.

sentry-sdk 3 removed ``enable_logs`` (logs are on by default) and renamed
``LoggingIntegration(sentry_logs_level=...)`` to ``level=...``. Passing an option
the installed SDK does not know makes ``sentry_sdk.init`` raise at startup, so we
only pass what the installed version accepts.
"""

import inspect
import logging
from typing import Any

import sentry_sdk
from sentry_sdk.consts import ClientConstructor
from sentry_sdk.integrations.logging import LoggingIntegration

from focusdive_api.core.logging_scrub import sentry_before_send, sentry_before_send_log


def _accepted(callable_: Any) -> set[str]:
    return set(inspect.signature(callable_).parameters)


def _logging_integration() -> LoggingIntegration:
    params = _accepted(LoggingIntegration.__init__)
    if "sentry_logs_level" in params:  # sentry-sdk 2.x
        return LoggingIntegration(sentry_logs_level=logging.INFO)
    return LoggingIntegration(level=logging.INFO)  # sentry-sdk 3.x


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

    wanted: dict[str, Any] = {
        "dsn": dsn,
        "environment": environment,
        "traces_sampler": traces_sampler,
        "profile_session_sample_rate": profile_session_sample_rate,
        "profile_lifecycle": "trace",
        "enable_logs": True,  # sentry-sdk 2.x only
        "before_send": sentry_before_send,
        "before_send_log": sentry_before_send_log,
        # Transactions carry request.query_string (e.g. ?token=) - sdk 2.x only.
        "before_send_transaction": sentry_before_send,
        "integrations": [_logging_integration()],
    }
    accepted = _accepted(ClientConstructor.__init__)
    return {k: v for k, v in wanted.items() if k in accepted}


def init_sentry(**kwargs: Any) -> None:
    sentry_sdk.init(**sentry_options(**kwargs))
