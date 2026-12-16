import logging
from typing import Annotated, Literal

from cryptography.fernet import Fernet
from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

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

    # Comma-separated Fernet keys for third-party tokens at rest (the first one
    # encrypts, all of them decrypt). Generate one with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    token_encryption_keys: SecretStr | None = None
    # Also try the legacy key derived from jwt_secret when decrypting. Turn off
    # once every stored token has been re-encrypted with a dedicated key.
    token_encryption_legacy_fallback: bool = True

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

    # OTP abuse limits (fixed windows in Redis). A limit of 0 disables it.
    login_rate_limit_per_email: int = 3  # codes sent per email per window
    login_rate_window_seconds: int = 900
    # Per-IP limit is off by default: behind a load balancer every request has the
    # proxy's IP unless uvicorn trusts X-Forwarded-For (FORWARDED_ALLOW_IPS).
    login_rate_limit_per_ip: int = 0  # codes sent per IP per hour
    # /verify backoff per email: after n wrong codes (across codes), wait
    # min(2^(n-1), max) seconds. The count is forgotten after an hour without failures.
    verify_backoff_max_seconds: int = 900
    verify_failure_window_seconds: int = 3600

    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.1
    sentry_profile_session_sample_rate: float = 0.0

    # Browser origins allowed to call the API, comma-separated in the env var
    # (FOCUSDIVE_CORS_ORIGINS="https://focusdive.app,https://staging.focusdive.app").
    cors_origins: Annotated[list[str], NoDecode] = [
        "https://focusdive.app",
        "http://localhost:8080",
    ]
    # Extension origins (their ids differ per browser and per install).
    cors_origin_regex: str | None = r"^(chrome-extension|moz-extension)://[a-z0-9-]+$"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            value = [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
            if not value:
                # An empty list would silently block every browser origin.
                raise ValueError(
                    "cors_origins is empty: set FOCUSDIVE_CORS_ORIGINS to comma-separated "
                    "origins (e.g. https://focusdive.app) or unset it to use the defaults"
                )
        return value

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

    @field_validator("token_encryption_keys")
    @classmethod
    def _validate_token_encryption_keys(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        for key in _split_keys(value.get_secret_value()):
            try:
                Fernet(key)
            except ValueError as e:
                raise ValueError(
                    "token_encryption_keys must be comma-separated Fernet keys "
                    "(32 url-safe base64-encoded bytes)"
                ) from e
        return value

    @model_validator(mode="after")
    def _require_keys_without_legacy_fallback(self) -> Settings:
        # With no dedicated key the legacy key is the only one, so turning the
        # fallback off would silently do nothing.
        if not self.token_encryption_legacy_fallback and not self.token_encryption_key_list():
            raise ValueError(
                "token_encryption_legacy_fallback=false requires token_encryption_keys"
            )
        return self

    def token_encryption_key_list(self) -> list[str]:
        if self.token_encryption_keys is None:
            return []
        return _split_keys(self.token_encryption_keys.get_secret_value())


def _split_keys(raw: str) -> list[str]:
    return [key.strip() for key in raw.split(",") if key.strip()]


settings = Settings()  # type: ignore[call-arg]
