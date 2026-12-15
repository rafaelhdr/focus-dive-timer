import logging

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

from focusdive_api.core.sentry_setup import init_sentry, sentry_options

DSN = "https://public@o1.ingest.de.sentry.io/1"
FAKE_TOKEN = "xoxp-fake-user-token-for-tests"
FAKE_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.abcDEFsig"
TICKET = "TICKETSECRET123"


class CaptureTransport(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)


@pytest.fixture
def sentry_client():
    yield
    sentry_sdk.get_client().close()
    sentry_sdk.init()  # back to a no-op client


def _opts():
    return {
        "dsn": DSN,
        "environment": "test",
        "traces_sample_rate": 0.1,
        "profile_session_sample_rate": 0.0,
    }


def test_init_sentry_accepts_options_of_installed_sdk(sentry_client) -> None:
    # A crash here means main.py passes an option this sentry-sdk version rejects
    # (e.g. enable_logs on sentry-sdk 3) - the API would fail at startup with a DSN.
    init_sentry(**_opts())

    options = sentry_sdk.get_client().options
    assert options["dsn"] == DSN
    assert options["before_send"] is not None
    assert options["before_send_log"] is not None


def test_sentry_options_only_contains_supported_keys() -> None:
    opts = sentry_options(**_opts())
    assert {"dsn", "before_send", "before_send_log", "before_send_span"} <= opts.keys()


def _payload(transport: CaptureTransport) -> bytes:
    return b"".join(item.payload.get_bytes() for env in transport.envelopes for item in env.items)


def test_real_requests_skip_health_and_scrub_spans(sentry_client) -> None:
    # Drive real requests through the SDK's FastAPI/ASGI integration, so the
    # sampler sees the transaction names sentry-sdk 3 actually produces.
    transport = CaptureTransport()
    opts = sentry_options(**{**_opts(), "traces_sample_rate": 1.0})
    span_names: list[str] = []
    scrub_span = opts["before_send_span"]

    def record_span(span: dict, hint: dict) -> dict:
        span = scrub_span(span, hint)
        span_names.append(span["name"])
        return span

    opts["before_send_span"] = record_span
    sentry_sdk.init(**opts, transport=transport)

    app = FastAPI()

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/health/ready")
    def ready() -> dict:
        return {"ok": True}

    @app.get("/v1/echo/{value}")
    def echo(value: str) -> dict:
        return {"ok": True}

    client = TestClient(app)
    client.get("/health")
    client.get("/health/ready")
    client.get(
        f"/v1/echo/{FAKE_JWT}?token={FAKE_JWT}&ticket={TICKET}",
        headers={"Authorization": f"Bearer {FAKE_JWT}"},
    )
    sentry_sdk.get_client().flush()

    assert span_names, "no span reached before_send_span"
    assert not [n for n in span_names if "/health" in n]
    payload = _payload(transport)
    assert payload, "nothing reached the transport"
    assert b"/health" not in payload
    assert FAKE_JWT.encode() not in payload
    assert TICKET.encode() not in payload


def test_logs_and_errors_sent_to_sentry_are_scrubbed(sentry_client) -> None:
    transport = CaptureTransport()
    sentry_sdk.init(**sentry_options(**_opts()), transport=transport)

    log = logging.getLogger("focusdive_api.test_sentry_scrub")
    log.info("slack said %s", FAKE_TOKEN)
    try:
        raise RuntimeError(f"bad {FAKE_TOKEN}")
    except RuntimeError:
        log.exception("failed")
    sentry_sdk.get_client().flush()

    payload = _payload(transport)
    assert payload, "nothing reached the transport"
    assert FAKE_TOKEN.encode() not in payload
