"""Tests for Stage 10 hardening: decimal parsing, security headers, audit redaction, re-auth."""

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.errors import ErrorCode
from app.core.parsing import parse_decimal, parse_factor, parse_money, parse_quantity
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.audit.service import record_audit_event
from app.modules.catalogue import service as catalogue_service
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import UserRole
from app.modules.identity.security import create_reauth_token
from tests.ops_helpers import FakeSession, make_auth


# --------------------------------------------------------------------------- #
# Exact decimal parsing
# --------------------------------------------------------------------------- #
def test_parse_decimal_rejects_floats_bool_non_finite_and_garbage() -> None:
    assert parse_decimal("12.5", field="amount") == Decimal("12.5")
    assert parse_decimal(3, field="amount") == Decimal("3")
    assert parse_decimal(Decimal("1.25"), field="amount") == Decimal("1.25")
    for bad in (1.5, True, None, "abc", float("nan"), "NaN", "Infinity"):
        with pytest.raises(ValueError):
            parse_decimal(bad, field="amount")


def test_parse_money_quantity_factor_enforce_quantum_and_reject_floats() -> None:
    assert parse_money("15500.50", field="amount") == Decimal("15500.50")
    with pytest.raises(ValueError):
        parse_money("1.234", field="amount")
    with pytest.raises(ValueError):
        parse_money(10.5, field="amount")

    assert parse_quantity("2.5", field="quantity") == Decimal("2.5000")
    with pytest.raises(ValueError):
        parse_quantity("1.23456", field="quantity")
    with pytest.raises(ValueError):
        parse_quantity(1.5, field="quantity")

    assert parse_factor("24", field="factor_to_base") == Decimal("24.000000")
    with pytest.raises(ValueError):
        parse_factor("1.1234567", field="factor_to_base")
    with pytest.raises(ValueError):
        parse_factor(24.0, field="factor_to_base")


# --------------------------------------------------------------------------- #
# Security headers
# --------------------------------------------------------------------------- #
def test_security_headers_on_api_and_docs(test_settings: Settings) -> None:
    app = create_app(test_settings)
    with TestClient(app) as client:
        api = client.get("/health")
        docs = client.get("/docs")
        openapi = client.get("/api/v1/openapi.json")
        missing = client.get("/api/v1/does-not-exist")

    for response in (api, docs, openapi, missing):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["permissions-policy"] == "geolocation=(), microphone=(), camera=()"
        assert response.headers["cross-origin-opener-policy"] == "same-origin"
        assert "content-security-policy" in response.headers
        assert "strict-transport-security" not in response.headers
        assert response.headers.get("x-correlation-id")

    assert "cdn.jsdelivr.net" in docs.headers["content-security-policy"]
    assert "cdn.jsdelivr.net" in openapi.headers["content-security-policy"]
    assert "default-src 'none'" in api.headers["content-security-policy"]
    assert "default-src 'none'" in missing.headers["content-security-policy"]


def test_hsts_enabled_only_in_production_like_env() -> None:
    production = Settings(
        app_env="production",
        debug=False,
        secret_key="production-secret-key-that-is-long-enough-1234567890",
        database_url="postgresql+psycopg://u:p@localhost/db",
        scheduler_enabled=False,
    )
    app = create_app(production)
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert "content-security-policy" in response.headers


# --------------------------------------------------------------------------- #
# Audit redaction
# --------------------------------------------------------------------------- #
def test_record_audit_event_redacts_secrets_and_captures_context() -> None:
    db = FakeSession()
    actor_id = uuid.uuid4()
    entry = record_audit_event(
        db,  # type: ignore[arg-type]
        action="security.test",
        entity_type="user",
        entity_id=actor_id,
        actor_id=actor_id,
        before_data={"password": "old-secret", "username": "owner"},
        after_data={
            "password": "new-secret",
            "nested": {"access_token": "abc", "refresh_token": "def"},
            "items": [{"secret_key": "k", "safe": 1}],
        },
        reason="Rotation",
    )
    assert entry.before_data == {"password": "[REDACTED]", "username": "owner"}
    assert entry.after_data == {
        "password": "[REDACTED]",
        "nested": {"access_token": "[REDACTED]", "refresh_token": "[REDACTED]"},
        "items": [{"secret_key": "[REDACTED]", "safe": 1}],
    }
    assert db.added == [entry]


# --------------------------------------------------------------------------- #
# Catalogue price changes require re-authentication
# --------------------------------------------------------------------------- #
def _conversion_payload(product_id: uuid.UUID, unit_id: uuid.UUID):
    now = utc_now()
    return SimpleNamespace(
        id=uuid.uuid4(),
        product_id=product_id,
        unit_id=unit_id,
        unit={
            "id": unit_id,
            "name": "Carton",
            "symbol": "ctn",
            "unit_kind": "pack",
        },
        factor_to_base=Decimal("24.000000"),
        selling_price=Decimal("18500.00"),
        is_default_sale_unit=False,
        created_at=now,
        updated_at=now,
    )


def test_pack_selling_price_and_factor_changes_require_reauth(
    test_settings: Settings,
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings
    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner

    product_id = uuid.uuid4()
    conversion_id = uuid.uuid4()
    unit_id = uuid.uuid4()
    conversion = _conversion_payload(product_id, unit_id)

    with (
        patch.object(
            catalogue_service, "create_unit_conversion", return_value=conversion
        ) as create_conversion,
        patch.object(
            catalogue_service, "update_unit_conversion", return_value=conversion
        ) as update_conversion,
        TestClient(app) as client,
    ):
        # Creating a conversion without an explicit pack price is not a price change.
        created_plain = client.post(
            f"/api/v1/products/{product_id}/unit-conversions",
            json={"unit_id": str(unit_id), "factor_to_base": "24"},
        )
        assert created_plain.status_code == 201
        create_conversion.assert_called_once()

        # Explicit pack selling price requires re-authentication.
        blocked_create = client.post(
            f"/api/v1/products/{product_id}/unit-conversions",
            json={
                "unit_id": str(unit_id),
                "factor_to_base": "24",
                "selling_price": "18500.00",
            },
        )
        assert blocked_create.status_code == 403
        assert blocked_create.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        assert create_conversion.call_count == 1

        # Factor changes also require re-authentication on update.
        blocked_update = client.patch(
            f"/api/v1/products/{product_id}/unit-conversions/{conversion_id}",
            json={"factor_to_base": "12"},
        )
        assert blocked_update.status_code == 403
        assert blocked_update.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        update_conversion.assert_not_called()

        # Non-price updates do not require re-authentication.
        default_update = client.patch(
            f"/api/v1/products/{product_id}/unit-conversions/{conversion_id}",
            json={"is_default_sale_unit": True},
        )
        assert default_update.status_code == 200
        update_conversion.assert_called_once()

        token, _ = create_reauth_token(
            user_id=owner.user.id, session_id=owner.session_id, settings=test_settings
        )
        allowed_price = client.post(
            f"/api/v1/products/{product_id}/unit-conversions",
            json={
                "unit_id": str(unit_id),
                "factor_to_base": "24",
                "selling_price": "18500.00",
            },
            headers={"X-Reauth-Token": token},
        )
        assert allowed_price.status_code == 201
        assert allowed_price.json()["selling_price"] == "18500.00"
        assert create_conversion.call_count == 2

        allowed_update = client.patch(
            f"/api/v1/products/{product_id}/unit-conversions/{conversion_id}",
            json={"selling_price": "18000.00"},
            headers={"X-Reauth-Token": token},
        )
        assert allowed_update.status_code == 200
        assert update_conversion.call_count == 2
