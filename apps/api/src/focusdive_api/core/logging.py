"""Request IDs and log formatting.

- ``RequestIdMiddleware`` gives every HTTP request and WebSocket connection an ID, kept in
  a context variable so every log line written while handling it carries ``request_id``.
  The ID is returned in the ``X-Request-ID`` response header so a user report can be
  matched to server logs. A well-formed incoming ``X-Request-ID`` (from a proxy) is reused.
- ``JsonFormatter`` writes one JSON object per line for log aggregation in production.

Nothing here adds data to a log line beyond the timestamp, level, logger name, request ID
and the (already scrubbed) message: no headers or emails. uvicorn's own access line keeps
method, path and query (credentials scrubbed); ``DropClientAddressFilter`` replaces its
client IP and port with ``-``.
"""

import json
import logging
import re
import uuid
from collections.abc import Iterable
from contextvars import ContextVar
from datetime import UTC, datetime

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from focusdive_api.core.logging_scrub import ScrubFilter, scrub

REQUEST_ID_HEADER = "X-Request-ID"
# Loggers that uvicorn / fastapi-cli give their own handlers.
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")
_NO_REQUEST = "-"
# Only short opaque IDs are accepted from clients, so a header cannot inject text into logs.
_VALID_INCOMING_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

TEXT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(request_id)s | %(message)s"

_OWN_HANDLER = "_focusdive_handler"

request_id_var: ContextVar[str] = ContextVar("request_id", default=_NO_REQUEST)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class DropClientAddressFilter(logging.Filter):
    """Remove the client IP and port from uvicorn's access log line.

    Client IPs are personal data, and the request ID is enough to correlate a request.
    uvicorn logs ``'%s - "%s %s HTTP/%s" %d'`` with ``client_addr`` as the first argument.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "uvicorn.access" and isinstance(record.args, tuple) and record.args:
            record.args = ("-", *record.args[1:])
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", _NO_REQUEST),
            "message": record.getMessage(),
        }
        # ScrubFilter has already formatted and scrubbed the traceback into exc_text.
        exc_text = record.exc_text or (
            self.formatException(record.exc_info) if record.exc_info else None
        )
        if exc_text:
            entry["exc"] = exc_text
        if record.stack_info:
            entry["stack"] = record.stack_info
        # Defence in depth: the line is scrubbed again as a whole.
        return scrub(json.dumps(entry, ensure_ascii=False))


def json_logs_enabled(log_format: str, *, debug: bool) -> bool:
    """``FOCUSDIVE_LOG_FORMAT`` (validated by Settings): "json", "text", or "auto" (JSON unless debug)."""
    return log_format == "json" or (log_format == "auto" and not debug)


def _prepare(handler: logging.Handler, formatter: logging.Formatter | None) -> None:
    if not any(isinstance(f, DropClientAddressFilter) for f in handler.filters):
        # First, so it sees uvicorn's raw args before ScrubFilter formats the message.
        handler.filters.insert(0, DropClientAddressFilter())
    if not any(isinstance(f, RequestIdFilter) for f in handler.filters):
        handler.addFilter(RequestIdFilter())
    if not any(isinstance(f, ScrubFilter) for f in handler.filters):
        handler.addFilter(ScrubFilter())
    if formatter is not None:
        handler.setFormatter(formatter)


def configure_logging(
    *,
    json_logs: bool,
    extra_loggers: Iterable[str] = (),
    root: logging.Logger | None = None,
) -> None:
    """Root logging: one stream handler, request IDs, secret scrubbing, text or JSON.

    ``extra_loggers`` (uvicorn's) get the same filters; in JSON mode also the JSON
    formatter, so access logs are machine-readable too. Safe to call more than once.
    """
    formatter = JsonFormatter() if json_logs else logging.Formatter(TEXT_FORMAT)
    root = root or logging.getLogger()
    # Our own handler, found again on later calls.
    own = next((h for h in root.handlers if getattr(h, _OWN_HANDLER, False)), None)
    if own is None and not root.handlers:
        # Like logging.basicConfig: only when nobody else (e.g. pytest) owns root logging.
        root.setLevel(logging.INFO)
        own = logging.StreamHandler()
        setattr(own, _OWN_HANDLER, True)
        root.addHandler(own)
    if own is not None:
        _prepare(own, formatter)

    for name in extra_loggers:
        for handler in logging.getLogger(name).handlers:
            _prepare(handler, formatter if json_logs else None)


def _incoming_request_id(scope: Scope) -> str | None:
    for key, value in scope.get("headers") or ():
        if key.lower() == REQUEST_ID_HEADER.lower().encode():
            candidate = value.decode("latin-1")
            return candidate if _VALID_INCOMING_ID.match(candidate) else None
    return None


class RequestIdMiddleware:
    """Pure ASGI middleware, so it also covers WebSocket connections."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid.uuid4().hex
        token = request_id_var.set(request_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            request_id_var.reset(token)
