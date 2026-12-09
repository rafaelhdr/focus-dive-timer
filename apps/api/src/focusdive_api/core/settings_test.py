import logging

import pytest
from pydantic import ValidationError

from focusdive_api.core.settings import MIN_JWT_SECRET_BYTES, Settings


def test_short_jwt_secret_logs_a_warning(caplog) -> None:
    with caplog.at_level(logging.WARNING, logger="focusdive_api.core.settings"):
        Settings(jwt_secret="short")
    assert "FOCUSDIVE_JWT_SECRET is 5 bytes" in caplog.text


def test_long_jwt_secret_does_not_warn(caplog) -> None:
    with caplog.at_level(logging.WARNING, logger="focusdive_api.core.settings"):
        Settings(jwt_secret="k" * MIN_JWT_SECRET_BYTES)
    assert "FOCUSDIVE_JWT_SECRET" not in caplog.text


@pytest.mark.parametrize("algorithm", ["RS256", "none", "hs256"])
def test_non_hmac_jwt_algorithm_is_rejected_at_startup(algorithm) -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="k" * MIN_JWT_SECRET_BYTES, jwt_algorithm=algorithm)
