"""Redact secrets from log lines and Sentry payloads.

This is a safety net: code should not log secrets in the first place. It catches
Slack tokens (``xoxp-``, ``xoxb-``, ``xapp-``, ...), JWTs, ``Bearer`` credentials and
``?token=`` / ``?ticket=`` query values that slip into a message, a formatted
argument, a traceback, an access-log line or a Sentry payload.
"""

import logging
import re
from typing import Any

REDACTED = "[REDACTED]"

_PATTERNS = (
    # Slack tokens: xoxa-, xoxb-, xoxp-, xoxr-, xoxs-, xoxe.xoxp-, xapp-, ...
    re.compile(r"(?i)xox[a-z](?:\.xox[a-z])?-[A-Za-z0-9%-]+|xapp-[A-Za-z0-9-]+"),
    # Authorization header values
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    # Credentials in URLs, e.g. the WebSocket's ?token=<jwt> in uvicorn's access log
    re.compile(r"(?i)([?&](?:token|ticket|access_token|refresh_token)=)[^&\s\"']+"),
    # Bare JWTs (header.payload.signature)
    re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]*"),
)

# Loggers that fastapi-cli / uvicorn give their own handlers (not root's).
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def scrub(text: str) -> str:
    for pattern in _PATTERNS:
        text = pattern.sub(
            lambda m: (m.group(1) if m.groups() and m.group(1) else "") + REDACTED,
            text,
        )
    return text


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {k: _scrub_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(_scrub_value(v) for v in value)
    return value


class ScrubFilter(logging.Filter):
    """Handler filter that redacts secrets from the message and any traceback.

    It never raises: a broken log call must not turn into a failed request.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            # Malformed %-args: keep the raw template, scrubbed, and drop the args.
            message = str(record.msg)
            record.args = None
            record.msg = message
        try:
            scrubbed = scrub(message)
            if scrubbed != message:
                record.msg = scrubbed
                record.args = None
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = scrub(record.exc_text)
            if record.stack_info:
                record.stack_info = scrub(record.stack_info)
        except Exception:
            record.msg = REDACTED
            record.args = None
        return True


def _add_filter(handler: logging.Handler) -> None:
    if not any(isinstance(f, ScrubFilter) for f in handler.filters):
        handler.addFilter(ScrubFilter())


def install_log_scrubber() -> None:
    """Attach ``ScrubFilter`` to the root handlers and to uvicorn's own handlers.

    Call it again after the server has configured logging (e.g. at startup), since
    uvicorn/fastapi-cli install their handlers after this module is imported.
    """
    for handler in logging.getLogger().handlers:
        _add_filter(handler)
    for name in _UVICORN_LOGGERS:
        for handler in logging.getLogger(name).handlers:
            _add_filter(handler)


def sentry_before_send_log(log: dict, _hint: dict) -> dict:
    log["body"] = scrub(str(log.get("body") or ""))
    if log.get("attributes"):
        log["attributes"] = _scrub_value(log["attributes"])
    return log


def sentry_before_send(event: dict, _hint: dict) -> dict:
    return _scrub_value(event)


def sentry_before_send_span(span: dict, _hint: dict) -> dict:
    # sentry-sdk 3 streams spans outside before_send. This hook may only change
    # a span's name and attributes (it cannot drop the span).
    span["name"] = scrub(span.get("name") or "")
    if span.get("attributes"):
        span["attributes"] = _scrub_value(span["attributes"])
    return span
