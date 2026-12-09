from typing import Annotated

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FOCUSDIVE_", env_file=".env")

    debug: bool = False

    slack_client_id: str
    slack_client_secret: SecretStr
    slack_redirect_uri: str

    jwt_secret: SecretStr
    jwt_algorithm: str = "HS256"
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


settings = Settings()  # type: ignore[call-arg]
