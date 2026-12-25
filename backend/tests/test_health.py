"""Tests for liveness, readiness, and /api/v1/status endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient


def test_liveness_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "Smart Retail Management API"
    assert "timestamp" in body


def test_readiness_returns_ready_when_db_ok(client: TestClient) -> None:
    with patch("app.api.health.check_database_connection", return_value=(True, None)):
        response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == {"status": "ok", "detail": None}


def test_readiness_returns_503_when_db_unavailable(client: TestClient) -> None:
    with patch(
        "app.api.health.check_database_connection",
        return_value=(False, "Database connection failed"),
    ):
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "error"


def test_api_v1_status_exposes_modules_and_locale(client: TestClient) -> None:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    assert body["api_version"] == "v1"
    assert body["timezone"] == "Africa/Dar_es_Salaam"
    assert body["currency"] == "TZS"
    assert set(body["supported_languages"]) == {"en", "sw"}
    assert "identity" in body["modules"]
    assert "catalogue" in body["modules"]
    assert "pos" in body["modules"]
    assert "sync" in body["modules"]
