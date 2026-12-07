import io
import logging

from jose import jwt as jose_jwt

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


def _capture(log: logging.Logger) -> tuple[io.StringIO, logging.Handler]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(ScrubFilter())
    log.addHandler(handler)
    log.propagate = False
    return stream, handler


def test_scrub_filter_redacts_tracebacks() -> None:
    log = logging.getLogger("focusdive_api.test_scrub_traceback")
    stream, handler = _capture(log)
    try:
        try:
            raise RuntimeError(f"boom {USER_TOKEN}")
        except RuntimeError:
            log.exception("failed")
        log.warning("with stack", stack_info=True, extra={"x": 1})
    finally:
        log.removeHandler(handler)

    out = stream.getvalue()
    assert "RuntimeError: boom" in out
    assert USER_TOKEN not in out
    assert REDACTED in out


def test_scrub_filter_never_raises_on_bad_format_args() -> None:
    log = logging.getLogger("focusdive_api.test_scrub_bad_args")
    stream, handler = _capture(log)
    try:
        # Too few args for the template: must not raise into the caller.
        log.warning("bad %s %s " + USER_TOKEN, "one")
    finally:
        log.removeHandler(handler)

    out = stream.getvalue()
    assert "bad %s %s" in out
    assert USER_TOKEN not in out


def test_scrub_redacts_token_query_params_and_jwts() -> None:
    # Mint a real HS256 token with a throwaway test key.
    jwt = jose_jwt.encode({"sub": "a@b.c"}, "test-only-key", algorithm="HS256")
    line = f'127.0.0.1 - "WebSocket /ws/timer?token={jwt}" 403'
    out = scrub(line)
    assert jwt not in out
    assert "eyJ" not in out
    assert out == f'127.0.0.1 - "WebSocket /ws/timer?token={REDACTED}" 403'

    assert scrub("/x?a=1&ticket=abc123&b=2") == f"/x?a=1&ticket={REDACTED}&b=2"
    assert jwt not in scrub(f"payload {jwt} end")


def test_scrub_pattern_variants() -> None:
    for token in ("XOXP-fake-upper", "xapp-1-fake-app-token", "xoxd-abc%2Fdef%3D"):
        out = scrub(f"t={token} ok")
        assert token not in out, token
        assert out.endswith(" ok")


def test_install_log_scrubber_covers_uvicorn_handlers() -> None:
    from focusdive_api.core.logging_scrub import install_log_scrubber

    uvicorn_access = logging.getLogger("uvicorn.access")
    handler = logging.StreamHandler(io.StringIO())
    uvicorn_access.addHandler(handler)
    try:
        install_log_scrubber()
        install_log_scrubber()  # idempotent
        assert sum(isinstance(f, ScrubFilter) for f in handler.filters) == 1
    finally:
        uvicorn_access.removeHandler(handler)


def test_sentry_before_send_log_tolerates_non_string_body() -> None:
    out = sentry_before_send_log({"body": 123, "attributes": None}, {})
    assert out["body"] == "123"
