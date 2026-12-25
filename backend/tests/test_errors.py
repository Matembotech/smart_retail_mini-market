"""Tests for SDD §10.5 error contract, correlation ID middleware, and log redaction."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.logging import redact_sensitive
from app.core.middleware import CORRELATION_ID_HEADER
from app.main import create_app


def test_not_found_uses_sdd_error_contract(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist", headers={CORRELATION_ID_HEADER: "req-abc-123"})
    assert response.status_code == 404
    assert response.headers[CORRELATION_ID_HEADER] == "req-abc-123"
    body = response.json()
    assert body["error"]["code"] == ErrorCode.NOT_FOUND
    assert body["error"]["correlation_id"] == "req-abc-123"
    assert body["error"]["message"]


def test_app_error_preserves_domain_code(test_settings: Settings) -> None:
    app = create_app(test_settings)

    @app.get("/api/v1/_test-error")
    def trigger_error() -> None:
        raise AppError(
            code=ErrorCode.INSUFFICIENT_STOCK,
            message="Not enough bottles in stock.",
            status_code=409,
            details={"available": 2, "requested": 5},
        )

    with TestClient(app) as client:
        response = client.get("/api/v1/_test-error")

    assert response.status_code == 409
    assert CORRELATION_ID_HEADER in response.headers
    body = response.json()
    assert body["error"]["code"] == "INSUFFICIENT_STOCK"
    assert body["error"]["message"] == "Not enough bottles in stock."
    assert body["error"]["details"] == {"available": 2, "requested": 5}
    assert body["error"]["correlation_id"] == response.headers[CORRELATION_ID_HEADER]


def test_redact_sensitive_masks_secrets() -> None:
    raw = {
        "user": "owner",
        "password": "my-secret-password",
        "nested": {"access_token": "jwt-value", "safe": 42},
    }
    cleaned = redact_sensitive(raw)
    assert cleaned["user"] == "owner"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["access_token"] == "[REDACTED]"
    assert cleaned["nested"]["safe"] == 42
