import logging

import httpx

from .client import SLACK_API_BASE_URL, _all_ok


def _response(method: str, **kwargs) -> httpx.Response:
    request = httpx.Request("POST", f"{SLACK_API_BASE_URL}/{method}")
    return httpx.Response(200, request=request, **kwargs)


def test_ok_responses_pass() -> None:
    assert _all_ok("u1", "start", _response("users.profile.set", json={"ok": True}))


def test_ok_false_with_http_200_is_a_failure_and_logged(caplog) -> None:
    profile = _response(
        "users.profile.set",
        json={"ok": False, "error": "profile_status_set_failed_not_valid_emoji"},
    )
    snooze = _response("dnd.setSnooze", json={"ok": True})

    with caplog.at_level(logging.WARNING):
        assert not _all_ok("u1", "start", profile, snooze)

    assert "users.profile.set=profile_status_set_failed_not_valid_emoji" in caplog.text
    assert "dnd.setSnooze" not in caplog.text


def test_non_json_body_is_a_failure(caplog) -> None:
    with caplog.at_level(logging.WARNING):
        assert not _all_ok("u1", "end", _response("dnd.endDnd", text="<html>"))
    assert "dnd.endDnd=invalid_json" in caplog.text


def test_log_does_not_echo_the_response_body(caplog) -> None:
    body = {"ok": False, "error": "invalid_auth", "secret_detail": "should-not-be-logged"}
    with caplog.at_level(logging.WARNING):
        _all_ok("u1", "start", _response("users.profile.set", json=body))
    assert "should-not-be-logged" not in caplog.text
