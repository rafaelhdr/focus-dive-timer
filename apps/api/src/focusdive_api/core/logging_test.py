import io
import json
import logging

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from pydantic import ValidationError

from focusdive_api.core.logging import (
    REQUEST_ID_HEADER,
    TEXT_FORMAT,
    UVICORN_LOGGERS,
    DropClientAddressFilter,
    JsonFormatter,
    RequestIdFilter,
    RequestIdMiddleware,
    _prepare,
    configure_logging,
    json_logs_enabled,
    request_id_var,
)
from focusdive_api.core.logging_scrub import ScrubFilter
from focusdive_api.core.settings import Settings

log = logging.getLogger("focusdive_api.test_request_id")


@pytest.fixture
def stream() -> io.StringIO:
    """A handler set up like production's: request ID, scrubbing, JSON."""
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.addFilter(RequestIdFilter())
    handler.addFilter(ScrubFilter())
    handler.setFormatter(JsonFormatter())
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    yield out
    log.removeHandler(handler)


def _lines(stream: io.StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/work")
    async def work() -> dict:
        log.info("handling work")
        return {"request_id": request_id_var.get()}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_json({"request_id": request_id_var.get()})
        await websocket.close()

    return TestClient(app)


def test_each_request_gets_an_id_in_header_and_logs(client, stream) -> None:
    first = client.get("/work")
    second = client.get("/work")

    first_id = first.headers[REQUEST_ID_HEADER]
    assert first.json() == {"request_id": first_id}
    assert second.headers[REQUEST_ID_HEADER] != first_id
    assert [line["request_id"] for line in _lines(stream)] == [
        first_id,
        second.headers[REQUEST_ID_HEADER],
    ]


def test_well_formed_incoming_id_is_reused(client) -> None:
    res = client.get("/work", headers={REQUEST_ID_HEADER: "proxy-abc-12345"})
    assert res.headers[REQUEST_ID_HEADER] == "proxy-abc-12345"


@pytest.mark.parametrize("bad", ["short", "x" * 65, 'evil" injected', "a b c d e f g h"])
def test_malformed_incoming_id_is_replaced(client, bad) -> None:
    res = client.get("/work", headers={REQUEST_ID_HEADER: bad})
    assert res.headers[REQUEST_ID_HEADER] != bad
    assert len(res.headers[REQUEST_ID_HEADER]) == 32


def test_websocket_connection_gets_an_id(client) -> None:
    with client.websocket_connect("/ws") as ws:
        assert len(ws.receive_json()["request_id"]) == 32


def test_id_is_reset_after_the_request(client) -> None:
    client.get("/work")
    assert request_id_var.get() == "-"


def test_json_line_has_fixed_fields_and_no_secrets(stream) -> None:
    log.info("slack token %s from %s", "xoxp-123-abc", "Bearer eyJa.eyJb.sig")

    (line,) = _lines(stream)
    assert set(line) == {"ts", "level", "logger", "request_id", "message"}
    assert line["level"] == "INFO"
    assert line["request_id"] == "-"
    assert "xoxp-123" not in line["message"]
    assert "eyJ" not in line["message"]


def test_json_traceback_is_scrubbed(stream) -> None:
    try:
        raise ValueError("bad token xoxb-999-secret")
    except ValueError:
        log.exception("failed")

    (line,) = _lines(stream)
    assert "ValueError" in line["exc"]
    assert "xoxb-999" not in line["exc"]


@pytest.fixture
def bare_root() -> logging.Logger:
    """A stand-in for the root logger as uvicorn leaves it: no handlers."""
    return logging.Logger("stand-in-root", level=logging.WARNING)


def test_configure_logging_adds_one_own_handler(bare_root) -> None:
    configure_logging(json_logs=False, root=bare_root)
    configure_logging(json_logs=True, root=bare_root)

    (handler,) = bare_root.handlers
    assert bare_root.level == logging.INFO
    assert isinstance(handler.formatter, JsonFormatter)
    assert any(isinstance(f, ScrubFilter) for f in handler.filters)
    assert any(isinstance(f, RequestIdFilter) for f in handler.filters)

    configure_logging(json_logs=False, root=bare_root)
    assert handler.formatter._fmt == TEXT_FORMAT


def test_configure_logging_leaves_foreign_root_handlers_alone(bare_root) -> None:
    foreign = logging.NullHandler()
    bare_root.addHandler(foreign)

    configure_logging(json_logs=True, root=bare_root)

    assert bare_root.handlers == [foreign]
    assert foreign.formatter is None


def test_configure_logging_formats_uvicorn_handlers_in_json_mode(bare_root) -> None:
    access = logging.getLogger("uvicorn.access")
    handler = logging.StreamHandler(io.StringIO())
    access.addHandler(handler)
    try:
        configure_logging(json_logs=True, extra_loggers=UVICORN_LOGGERS, root=bare_root)
        assert isinstance(handler.formatter, JsonFormatter)
        assert any(isinstance(f, ScrubFilter) for f in handler.filters)
    finally:
        access.removeHandler(handler)


def test_main_app_returns_request_id() -> None:
    from focusdive_api.main import app

    res = TestClient(app).get("/health")
    assert res.status_code == 200
    assert len(res.headers[REQUEST_ID_HEADER]) == 32


@pytest.mark.parametrize(
    ("log_format", "debug", "expected"),
    [("auto", False, True), ("auto", True, False), ("json", True, True), ("text", False, False)],
)
def test_json_logs_enabled(log_format, debug, expected) -> None:
    assert json_logs_enabled(log_format, debug=debug) is expected


def test_unknown_log_format_fails_settings_validation() -> None:
    with pytest.raises(ValidationError, match="log_format"):
        Settings(log_format="yaml")


def _access_record(msg: str, args: tuple) -> logging.LogRecord:
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, msg, args, None)


def test_access_log_has_no_client_ip_or_port() -> None:
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    _prepare(handler, JsonFormatter())

    args = ("203.0.113.7:51234", "GET", "/ws/timer?token=eyJa.eyJb.sig", "1.1", 200)
    handler.handle(_access_record('%s - "%s %s HTTP/%s" %d', args))

    message = json.loads(out.getvalue())["message"]
    assert message == '- - "GET /ws/timer?token=[REDACTED] HTTP/1.1" 200'
    assert "203.0.113.7" not in out.getvalue()
    assert "51234" not in out.getvalue()


def test_client_address_filter_only_touches_access_records() -> None:
    record = logging.LogRecord("focusdive_api.x", logging.INFO, __file__, 1, "%s", ("keep",), None)
    DropClientAddressFilter().filter(record)
    assert record.args == ("keep",)
