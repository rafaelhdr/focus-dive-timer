import logging

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from focusdive_api.core.sentry_setup import init_sentry, sentry_options

DSN = "https://public@o1.ingest.de.sentry.io/1"
FAKE_TOKEN = "xoxp-fake-user-token-for-tests"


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
    assert {"dsn", "before_send", "before_send_log", "traces_sampler"} <= opts.keys()
    assert opts["traces_sampler"]({"transaction_context": {"name": "GET /health"}}) == 0
    assert opts["traces_sampler"]({"transaction_context": {"name": "GET /x"}}) == 0.1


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

    payload = b"".join(
        item.payload.get_bytes() for env in transport.envelopes for item in env.items
    )
    assert payload, "nothing reached the transport"
    assert FAKE_TOKEN.encode() not in payload
