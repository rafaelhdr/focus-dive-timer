import logging
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# RFC 7518 section 3.2: an HMAC key should be at least as long as the hash output.
MIN_JWT_SECRET_BYTES = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FOCUSDIVE_", env_file=".env")

    debug: bool = False

    slack_client_id: str
    slack_client_secret: SecretStr
    slack_redirect_uri: str

    jwt_secret: SecretStr
    # HMAC only: the secret is a shared key, so an asymmetric alg (e.g. RS256) can never work.
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_access_exp_minutes: int = 15
    jwt_refresh_exp_days: int = 15

    mongo_uri: str
    mongo_db: str

    smtp_user: str | None = None
    smtp_pass: SecretStr | None = None
    smtp_from: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_tls: bool = False
    smtp_ssl: bool = False

    redis_url: str = "redis://redis:6379/0"
    login_code_ttl_seconds: int = 300

    sentry_dsn: str | None = None

    @field_validator("jwt_secret")
    @classmethod
    def _warn_on_short_jwt_secret(cls, value: SecretStr) -> SecretStr:
        # Only a warning for now: rejecting a short secret would stop the API from starting,
        # and rotating it logs everyone out. Make it an error once prod is known to be safe.
        length = len(value.get_secret_value().encode())
        if length < MIN_JWT_SECRET_BYTES:
            logger.warning(
                "FOCUSDIVE_JWT_SECRET is %d bytes; use at least %d random bytes",
                length,
                MIN_JWT_SECRET_BYTES,
            )
        return value


settings = Settings()  # type: ignore[call-arg]
