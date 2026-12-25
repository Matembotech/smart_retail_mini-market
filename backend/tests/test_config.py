"""Tests for environment configuration safety rules (SDD §13.2)."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_development_allows_defaults() -> None:
    settings = Settings(app_env="development", _env_file=None)
    assert settings.docs_enabled is True
    assert settings.is_production_like is False


def test_staging_rejects_debug_mode() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be False"):
        Settings(
            app_env="staging",
            debug=True,
            secret_key="a" * 40,
            _env_file=None,
        )


def test_staging_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be set"):
        Settings(
            app_env="staging",
            debug=False,
            secret_key="change-me",
            _env_file=None,
        )


def test_production_disables_docs_and_accepts_strong_config() -> None:
    settings = Settings(
        app_env="production",
        debug=False,
        db_echo=False,
        secret_key="x" * 48,
        _env_file=None,
    )
    assert settings.docs_enabled is False
    assert settings.is_production_like is True


def test_database_url_normalizes_postgres_scheme() -> None:
    aiven_url = "postgres://user:pass@host.aivencloud.com:12466/defaultdb?sslmode=require"
    settings = Settings(database_url=aiven_url, _env_file=None)
    assert settings.database_url == (
        "postgresql+psycopg://user:pass@host.aivencloud.com:12466/defaultdb?sslmode=require"
    )

    pg_url = "postgresql://user:pass@host:5432/db?sslmode=require"
    settings2 = Settings(database_url=pg_url, _env_file=None)
    assert settings2.database_url == "postgresql+psycopg://user:pass@host:5432/db?sslmode=require"


def test_cors_origins_parses_csv_and_json() -> None:
    s1 = Settings(cors_origins="http://localhost:3000, http://127.0.0.1:3000", _env_file=None)
    assert s1.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]

    s2 = Settings(cors_origins='["https://shop.example.com"]', _env_file=None)
    assert s2.cors_origins == ["https://shop.example.com"]

    s3 = Settings(cors_origins="", _env_file=None)
    assert s3.cors_origins == []
