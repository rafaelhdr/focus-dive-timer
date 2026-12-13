from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FOCUSDIVE_", env_file=".env")

    debug: bool = False

    slack_client_id: str
    slack_client_secret: SecretStr
    slack_redirect_uri: str

    ws_ticket_ttl_seconds: int = 30
    # Deprecated: accept the access token in the WebSocket URL (`?token=`) so clients
    # released before WS tickets keep working. Turn off once they have updated (A5).
    ws_allow_token_query: bool = True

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


settings = Settings()  # type: ignore[call-arg]
