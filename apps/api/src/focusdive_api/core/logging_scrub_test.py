import io
import logging

from focusdive_api.core.logging_scrub import (
    REDACTED,
    ScrubFilter,
    scrub,
    sentry_before_send,
    sentry_before_send_log,
)

USER_TOKEN = "xoxp-fake-user-token-for-tests"


def test_scrub_redacts_slack_tokens() -> None:
    for token in (USER_TOKEN, "xoxb-fake-bot-token", "xoxe.xoxp-fake-rotating-token"):
        out = scrub(f'{{"access_token": "{token}"}}')
        assert token not in out
        assert REDACTED in out


def test_scrub_redacts_bearer_credentials() -> None:
    out = scrub("headers: Authorization: Bearer eyJhbGciOi.payload.sig")
    assert "eyJhbGciOi" not in out
    assert out.endswith(f"Bearer {REDACTED}")


def test_scrub_leaves_normal_text_alone() -> None:
    text = "Slack OAuth token exchange: ok=True error=None team_id=T123"
    assert scrub(text) == text


def test_scrub_filter_redacts_formatted_args() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(ScrubFilter())
    log = logging.getLogger("focusdive_api.test_scrub_filter")
    log.addHandler(handler)
    log.propagate = False
    try:
        log.warning("Slack said %s", {"authed_user": {"access_token": USER_TOKEN}})
    finally:
        log.removeHandler(handler)

    assert USER_TOKEN not in stream.getvalue()
    assert REDACTED in stream.getvalue()


def test_sentry_before_send_log_scrubs_body_and_attributes() -> None:
    log = {
        "body": f"response {USER_TOKEN}",
        "attributes": {
            "sentry.message.template": "response %s",
            "sentry.message.parameter.0": USER_TOKEN,
            "count": 1,
        },
    }
    out = sentry_before_send_log(log, {})

    assert USER_TOKEN not in str(out)
    assert out["attributes"]["count"] == 1


def test_sentry_before_send_scrubs_nested_event() -> None:
    event = {
        "logentry": {"message": "x", "params": [USER_TOKEN]},
        "breadcrumbs": {"values": [{"message": f"Bearer {USER_TOKEN}"}]},
        "exception": {"values": [{"value": f"bad token {USER_TOKEN}"}]},
    }
    out = sentry_before_send(event, {})

    assert USER_TOKEN not in str(out)
