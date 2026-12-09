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


settings = Settings()  # type: ignore[call-arg]
