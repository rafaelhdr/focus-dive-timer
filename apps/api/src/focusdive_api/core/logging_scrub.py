"""Redact secrets from log lines and Sentry payloads.

This is a safety net: code should not log secrets in the first place. It catches
Slack tokens (``xoxp-``, ``xoxb-``, ...) and ``Bearer`` credentials that slip into a
message, a formatted argument, an exception message or a Sentry log attribute.
"""

import logging
import re
from typing import Any

REDACTED = "[REDACTED]"

_PATTERNS = (
    # Slack tokens: xoxa-, xoxb-, xoxp-, xoxr-, xoxs-, xoxe.xoxp-, ...
    re.compile(r"xox[a-z](?:\.xox[a-z])?-[A-Za-z0-9-]+"),
    # Authorization header values
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
)


def scrub(text: str) -> str:
    for pattern in _PATTERNS:
        text = pattern.sub(
            lambda m: (m.group(1) if m.groups() else "") + REDACTED,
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
    """Handler filter that redacts secrets from the fully formatted message."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        scrubbed = scrub(message)
        if scrubbed != message:
            record.msg = scrubbed
            record.args = None
        return True


def install_log_scrubber() -> None:
    """Attach ``ScrubFilter`` to every handler on the root logger."""
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, ScrubFilter) for f in handler.filters):
            handler.addFilter(ScrubFilter())


def sentry_before_send_log(log: dict, _hint: dict) -> dict:
    log["body"] = scrub(log.get("body") or "")
    if log.get("attributes"):
        log["attributes"] = _scrub_value(log["attributes"])
    return log


def sentry_before_send(event: dict, _hint: dict) -> dict:
    return _scrub_value(event)
