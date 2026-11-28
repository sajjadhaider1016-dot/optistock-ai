"""Application settings (12-factor: everything comes from environment variables)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
                                      env_file_encoding="utf-8", extra="ignore")

    environment: str = Field("development", description="development | test | production")
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'optistock.db').as_posix()}"
    secret_key: str = "dev-insecure-change-me-not-for-production-use"  # noqa: S105 (dev default; prod enforced below)
    access_token_minutes: int = 60 * 12
    cookie_name: str = "optistock_session"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_origins: str = "http://localhost:3000"
    max_upload_mb: int = 25
    datasets_dir: Path = REPO_DIR / "datasets"
    experiments_dir: Path = REPO_DIR / "research" / "experiments"
    auth_rate_limit_per_minute: int = 20
    rate_limits_enabled: bool = True
    max_active_demos: int = 300
    expose_api_docs: bool = False  # /docs and /openapi.json in production
    demo_ttl_hours: int = 24
    # Public URL of the frontend, used in password-reset e-mails
    app_url: str = "http://localhost:3000"
    # Optional SMTP for password-reset e-mails (without it, reset links are only logged in development)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key.startswith("dev-") or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value of ≥32 chars in production.")
    return s
