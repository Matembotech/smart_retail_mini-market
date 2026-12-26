"""Application configuration using Pydantic Settings.

Enforces environment hygiene per SDD §13.2:
- Secrets are loaded from environment variables, never hardcoded in source.
- Staging and production reject debug mode and placeholder secrets.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]

_INSECURE_SECRET_PLACEHOLDERS = {
    "",
    "change-me",
    "changeme",
    "dev-secret-key-change-me",
    "secret",
    "replace-with-strong-random-secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Smart Retail Management API"
    app_version: str = "0.1.0"
    app_env: Environment = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Market / localization defaults (SDD §2, §9.4, §12.2)
    app_timezone: str = "Africa/Dar_es_Salaam"
    default_currency: str = "TZS"
    supported_languages: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["en", "sw"]
    )

    # Business policy defaults (owner-configurable later; SDD §11.4)
    allow_negative_stock: bool = False
    low_stock_default_threshold: int = Field(default=5, ge=0)

    # Operations (stages 6–9)
    payment_callback_secret: str | None = None  # falls back to SECRET_KEY
    report_output_dir: str = "generated_reports"
    email_delivery_mode: Literal["outbox", "smtp"] = "outbox"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "no-reply@smartretail.local"
    smtp_use_tls: bool = True

    # Scheduled background jobs (Stage 9): monthly report generation and outbox retries
    scheduler_enabled: bool = True
    scheduler_run_on_startup: bool = True
    scheduler_poll_interval_seconds: int = Field(default=60, ge=1, le=3600)
    scheduler_report_batch_size: int = Field(default=10, ge=1, le=50)
    scheduler_notification_batch_size: int = Field(default=50, ge=1, le=200)
    scheduler_monthly_report_enabled: bool = True
    scheduler_monthly_report_day: int = Field(default=1, ge=1, le=28)
    scheduler_monthly_report_hour: int = Field(default=1, ge=0, le=23)
    scheduler_monthly_report_minute: int = Field(default=0, ge=0, le=59)

    # Security & Auth (SDD §4.3, §13.1)
    secret_key: str = "dev-secret-key-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    reauth_token_expire_minutes: int = 5
    login_rate_limit_max_attempts: int = 5
    login_rate_limit_window_seconds: int = 60
    # Self-contained temporary-credential handoff: owner receives the generated password
    # once and delivers it out-of-band; the employee must change it before it expires.
    temporary_password_expire_hours: int = Field(default=24, ge=1, le=720)
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # Database (PostgreSQL — system of record, SDD §6.4 / §9.1)
    database_url: str = "postgresql+psycopg://smart_retail:smart_retail@localhost:5432/smart_retail"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_echo: bool = False

    # Optional cache / future worker hooks (SDD §6.6)
    redis_url: str | None = None

    # Cloudinary product image storage (secrets loaded from .env only)
    cloudinary_cloud_name: str | None = None
    cloudinary_api_key: str | None = None
    cloudinary_api_secret: str | None = None
    cloudinary_folder: str = "smart-retail/products"

    @field_validator("database_url", mode="after")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Normalize postgres:// or postgresql:// URLs to SQLAlchemy psycopg v3 driver."""
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @field_validator("cors_origins", "supported_languages", mode="before")
    @classmethod
    def _parse_csv_list(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _validate_non_dev_safety(self) -> "Settings":
        if self.app_env in ("staging", "production"):
            if self.debug:
                raise ValueError(f"DEBUG must be False when APP_ENV={self.app_env}.")
            if self.secret_key.strip().lower() in _INSECURE_SECRET_PLACEHOLDERS:
                raise ValueError(
                    f"SECRET_KEY must be set to a strong secret when APP_ENV={self.app_env}."
                )
            if len(self.secret_key) < 32:
                raise ValueError(
                    f"SECRET_KEY must be at least 32 characters when APP_ENV={self.app_env}."
                )
            if self.db_echo:
                raise ValueError(f"DB_ECHO must be False when APP_ENV={self.app_env}.")
        return self

    @property
    def is_production_like(self) -> bool:
        return self.app_env in ("staging", "production")

    @property
    def docs_enabled(self) -> bool:
        """Expose interactive Swagger/OpenAPI UI in dev/staging, disable in production."""
        return self.app_env != "production"

    @property
    def scheduler_active(self) -> bool:
        """Whether the in-process background scheduler should run for this environment."""
        return self.scheduler_enabled and self.app_env != "test"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
