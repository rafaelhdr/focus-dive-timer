from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    # Worker threads for blocking Mongo calls (A21). Keep it at or below PyMongo's
    # maxPoolSize (100): extra threads would only wait for a pooled connection.
    mongo_max_threads: int = 16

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
