"""Shared pytest fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        debug=False,
        log_level="WARNING",
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://smart_retail:test@localhost:5432/smart_retail_test",
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    with TestClient(app) as test_client:
        yield test_client
