"""Tests for Stage 6 Payments: schemas, HMAC callbacks, reconciliation, reversals, visibility."""

import json
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.identity.security import create_reauth_token
from app.modules.payments import service
from app.modules.payments.models import PaymentMethod, PaymentStatus
from app.modules.payments.schemas import (
    PaymentAttemptRequest,
    PaymentAttemptResponse,
    PaymentResponse,
    ProviderCallbackRequest,
    ReconcilePaymentRequest,
)
from tests.ops_helpers import (
    FakeSession,
    make_auth,
    make_payment_response,
)


def _settings(**overrides: object) -> Settings:
    base = {
        "app_env": "test",
        "debug": False,
        "secret_key": "test-secret-key-for-unit-tests-only-12345",
        "database_url": "postgresql+psycopg://u:p@localhost/db",
    }
    return Settings(**{**base, **overrides})


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #
def test_payment_attempt_schema_requires_cash_tendered_and_rejects_floats() -> None:
    cash = PaymentAttemptRequest(
        method=PaymentMethod.CASH, amount="15500.00", amount_tendered="20000.00"
    )
    assert cash.amount == Decimal("15500.00")
    assert cash.amount_tendered == Decimal("20000.00")

    electronic = PaymentAttemptRequest(method=PaymentMethod.MPESA, amount="15500.00")
    assert electronic.amount_tendered is None

    with pytest.raises(ValidationError):
        PaymentAttemptRequest(method=PaymentMethod.CASH, amount="15500.00")
    with pytest.raises(ValidationError):
        PaymentAttemptRequest(
            method=PaymentMethod.MPESA, amount="15500.00", amount_tendered="20000.00"
        )
    with pytest.raises(ValidationError):
        PaymentAttemptRequest(method=PaymentMethod.CASH, amount=15500.5, amount_tendered="20000.00")
    with pytest.raises(ValidationError):
        PaymentAttemptRequest(method=PaymentMethod.CASH, amount="0.00", amount_tendered="0.00")


def test_callback_and_reconcile_schema_validation() -> None:
    callback = ProviderCallbackRequest(
        provider_reference="MPESA-ABC123",
        status="confirmed",
        amount="15500.00",
    )
    assert callback.status == "confirmed"
    assert callback.amount == Decimal("15500.00")
    with pytest.raises(ValidationError):
        ProviderCallbackRequest(provider_reference="X", status="pending", amount="1.00")
    with pytest.raises(ValidationError):
        ProviderCallbackRequest(provider_reference="X", status="confirmed", amount=1.5)

    reconcile = ReconcilePaymentRequest(status="confirmed", note="Verified on statement")
    assert reconcile.status == "confirmed"
    with pytest.raises(ValidationError):
        ReconcilePaymentRequest(status="pending")


# --------------------------------------------------------------------------- #
# Pure payment helpers
# --------------------------------------------------------------------------- #
def test_confirmed_payment_total_counts_only_confirmed() -> None:
    payments = [
        SimpleNamespace(amount=Decimal("1000.00"), status=PaymentStatus.CONFIRMED),
        SimpleNamespace(amount=Decimal("500.00"), status=PaymentStatus.PENDING),
        SimpleNamespace(amount=Decimal("200.00"), status=PaymentStatus.FAILED),
        SimpleNamespace(amount=Decimal("300.00"), status=PaymentStatus.CONFIRMED),
    ]
    assert service.confirmed_payment_total(payments) == Decimal("1300.00")  # type: ignore[arg-type]


def test_provider_signature_uses_secret_fallback_and_rejects_tampering() -> None:
    body = b'{"provider_reference":"MPESA-ABC123","status":"confirmed","amount":"15500.00"}'
    fallback_settings = _settings(payment_callback_secret=None)
    signature = service.sign_provider_payload(body, fallback_settings)
    assert len(signature) == 64
    service.verify_provider_signature(body, signature, fallback_settings)
    # Uppercase and surrounding whitespace are tolerated.
    service.verify_provider_signature(body, f"  {signature.upper()}  ", fallback_settings)

    explicit_settings = _settings(payment_callback_secret="provider-secret-value-1234567890")
    explicit_signature = service.sign_provider_payload(body, explicit_settings)
    assert explicit_signature != signature
    with pytest.raises(Exception) as exc:
        service.verify_provider_signature(body, signature, explicit_settings)
    assert getattr(exc.value, "code", None) == ErrorCode.UNAUTHORIZED
    with pytest.raises(Exception) as missing:
        service.verify_provider_signature(body, None, fallback_settings)
    assert getattr(missing.value, "code", None) == ErrorCode.UNAUTHORIZED
    with pytest.raises(Exception) as tampered:
        service.verify_provider_signature(body + b" ", signature, fallback_settings)
    assert getattr(tampered.value, "code", None) == ErrorCode.UNAUTHORIZED


def test_reverse_payments_for_sale_reverses_confirmed_and_fails_pending() -> None:
    sale_id = uuid.uuid4()
    confirmed = SimpleNamespace(
        status=PaymentStatus.CONFIRMED.value,
        reversed_at=None,
        failed_at=None,
        failure_reason=None,
    )
    pending = SimpleNamespace(
        status=PaymentStatus.PENDING.value,
        reversed_at=None,
        failed_at=None,
        failure_reason=None,
    )
    failed = SimpleNamespace(
        status=PaymentStatus.FAILED.value,
        reversed_at=None,
        failed_at=None,
        failure_reason=None,
    )
    db = FakeSession()
    db.scalars_result = [confirmed, pending, failed]
    count = service.reverse_payments_for_sale(
        db,  # type: ignore[arg-type]
        sale_id=sale_id,
        actor_id=uuid.uuid4(),
        reason="Voided at customer request",
    )
    assert count == 1
    assert confirmed.status == PaymentStatus.REVERSED.value
    assert confirmed.reversed_at is not None
    assert pending.status == PaymentStatus.FAILED.value
    assert pending.failure_reason == "Voided at customer request"
    assert failed.status == PaymentStatus.FAILED.value
    assert failed.failed_at is None
    added_actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "payment.reversed_for_sale" in added_actions


def test_apply_payment_status_is_idempotent_for_same_status_and_conflicts_otherwise() -> None:
    same = SimpleNamespace(status=PaymentStatus.CONFIRMED.value, sale=None)
    result = service._apply_payment_status(
        FakeSession(),  # type: ignore[arg-type]
        payment=same,  # type: ignore[arg-type]
        new_status=PaymentStatus.CONFIRMED,
        settings=_settings(),
    )
    assert result is same

    failed = SimpleNamespace(status=PaymentStatus.FAILED.value, sale=None)
    with pytest.raises(Exception) as exc:
        service._apply_payment_status(
            FakeSession(),  # type: ignore[arg-type]
            payment=failed,  # type: ignore[arg-type]
            new_status=PaymentStatus.CONFIRMED,
            settings=_settings(),
        )
    assert getattr(exc.value, "code", None) == ErrorCode.CONFLICT


# --------------------------------------------------------------------------- #
# Payment callback endpoint (HMAC over raw body)
# --------------------------------------------------------------------------- #
def test_provider_callback_rejects_bad_signature_and_accepts_valid(test_settings: Settings) -> None:
    payment = make_payment_response(method=PaymentMethod.MPESA)
    payment_id = payment.id
    body = json.dumps(
        {
            "provider_reference": "MPESA-ABC123",
            "status": "confirmed",
            "amount": "2000.00",
        }
    ).encode("utf-8")
    signature = service.sign_provider_payload(body, test_settings)

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        invalid = client.post(
            f"/api/v1/payments/{payment_id}/provider-callback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Provider-Signature": "0" * 64,
            },
        )
        assert invalid.status_code == 401
        assert invalid.json()["error"]["code"] == ErrorCode.UNAUTHORIZED

        missing_signature = client.post(
            f"/api/v1/payments/{payment_id}/provider-callback",
            content=body,
            headers={"Content-Type": "application/json"},
        )
        assert missing_signature.status_code == 401

        bad_json = b"not-json"
        bad_json_signature = service.sign_provider_payload(bad_json, test_settings)
        malformed = client.post(
            f"/api/v1/payments/{payment_id}/provider-callback",
            content=bad_json,
            headers={
                "Content-Type": "application/json",
                "X-Provider-Signature": bad_json_signature,
            },
        )
        assert malformed.status_code == 422
        assert malformed.json()["error"]["code"] == ErrorCode.VALIDATION_ERROR

    with (
        patch.object(service, "handle_provider_callback", return_value=payment) as handle_callback,
        TestClient(app) as client,
    ):
        accepted = client.post(
            f"/api/v1/payments/{payment_id}/provider-callback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Provider-Signature": signature,
            },
        )
    assert accepted.status_code == 200
    assert accepted.json()["provider_reference"] == "MPESA-ABC123"
    handle_callback.assert_called_once()
    payload = handle_callback.call_args.kwargs["payload"]
    assert payload.status == "confirmed"
    assert payload.amount == Decimal("2000.00")


def test_provider_callback_amount_mismatch_is_rejected() -> None:
    payment = SimpleNamespace(
        id=uuid.uuid4(),
        sale_id=uuid.uuid4(),
        method=PaymentMethod.MPESA.value,
        amount=Decimal("2000.00"),
        status=PaymentStatus.PENDING.value,
        sale=None,
    )
    payload = ProviderCallbackRequest(
        provider_reference="MPESA-ABC123", status="confirmed", amount="1500.00"
    )
    with (
        patch.object(service, "get_payment_or_404", return_value=payment),
        pytest.raises(Exception) as exc,
    ):
        service.handle_provider_callback(
            FakeSession(),  # type: ignore[arg-type]
            payment_id=payment.id,
            payload=payload,
            settings=_settings(),
        )
    assert getattr(exc.value, "code", None) == ErrorCode.VALIDATION_ERROR


# --------------------------------------------------------------------------- #
# Payment API endpoints
# --------------------------------------------------------------------------- #
def test_payment_attempt_and_list_enforce_visibility(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    cashier = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    other_sale = SimpleNamespace(id=uuid.uuid4(), employee_id=uuid.uuid4())
    app.dependency_overrides[get_auth_context] = lambda: cashier
    with (
        patch("app.modules.pos.service.get_sale_or_404", return_value=other_sale),
        TestClient(app) as client,
    ):
        forbidden = client.post(
            f"/api/v1/sales/{other_sale.id}/payment-attempts",
            json={
                "method": "cash",
                "amount": "2000.00",
                "amount_tendered": "2000.00",
            },
        )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    own_sale = SimpleNamespace(id=uuid.uuid4(), employee_id=cashier.user.id)
    payment = make_payment_response(sale_id=own_sale.id)
    attempt_response = PaymentAttemptResponse(
        payment=payment,
        sale_status="completed",
        amount_due=Decimal("0.00"),
        amount_paid=Decimal("2000.00"),
        sale_completed=True,
    )
    with (
        patch("app.modules.pos.service.get_sale_or_404", return_value=own_sale),
        patch.object(
            service, "create_payment_attempt", return_value=attempt_response
        ) as create_attempt,
        patch.object(service, "list_payments_for_sale", return_value=[payment]),
        TestClient(app) as client,
    ):
        created = client.post(
            f"/api/v1/sales/{own_sale.id}/payment-attempts",
            json={
                "method": "cash",
                "amount": "2000.00",
                "amount_tendered": "2000.00",
            },
        )
        listed = client.get(f"/api/v1/sales/{own_sale.id}/payments")
    assert created.status_code == 201
    assert created.json()["sale_completed"] is True
    create_attempt.assert_called_once()
    assert listed.status_code == 200
    assert listed.json()[0]["amount"] == "2000.00"

    no_perms = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: no_perms
    with TestClient(app) as client:
        denied = client.post(
            f"/api/v1/sales/{own_sale.id}/payment-attempts",
            json={
                "method": "cash",
                "amount": "2000.00",
                "amount_tendered": "2000.00",
            },
        )
    assert denied.status_code == 403


def test_owner_reconcile_requires_reauth_and_owner_role(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    payment = make_payment_response(method=PaymentMethod.MPESA)
    payment_id = payment.id

    employee = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: employee
    with TestClient(app) as client:
        denied = client.post(
            f"/api/v1/payments/{payment_id}/reconcile",
            json={"status": "confirmed", "note": "Verified"},
        )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    with (
        patch.object(service, "reconcile_payment", return_value=payment) as reconcile,
        TestClient(app) as client,
    ):
        blocked = client.post(
            f"/api/v1/payments/{payment_id}/reconcile",
            json={"status": "confirmed", "note": "Verified"},
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        reconcile.assert_not_called()

        token, _ = create_reauth_token(
            user_id=owner.user.id, session_id=owner.session_id, settings=test_settings
        )
        allowed = client.post(
            f"/api/v1/payments/{payment_id}/reconcile",
            json={"status": "confirmed", "provider_reference": "MPESA-ABC123", "note": "Verified"},
            headers={"X-Reauth-Token": token},
        )
        assert allowed.status_code == 200
        assert allowed.json()["status"] == "confirmed"
        reconcile.assert_called_once()


def test_payment_response_validation_and_sale_visibility_helpers() -> None:
    payment = make_payment_response(status=PaymentStatus.PENDING, method=PaymentMethod.MPESA)
    assert isinstance(payment, PaymentResponse)
    assert payment.confirmed_at is None
    assert payment.change_amount is None

    # Visibility helper allows the sale owner, owner role and report-viewing employees.
    from app.modules.payments import router as payments_router

    sale = SimpleNamespace(employee_id=uuid.uuid4(), created_at=utc_now())
    owner = make_auth(role=UserRole.OWNER)
    payments_router._ensure_sale_visible(owner, sale)
    report_viewer = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_DASHBOARD_REPORTS})
    payments_router._ensure_sale_visible(report_viewer, sale)
    sale_owner = make_auth(role=UserRole.EMPLOYEE, perms=set(), user_id=sale.employee_id)
    payments_router._ensure_sale_visible(sale_owner, sale)
    stranger = make_auth(role=UserRole.EMPLOYEE, perms=set())
    with pytest.raises(Exception) as exc:
        payments_router._ensure_sale_visible(stranger, sale)
    assert getattr(exc.value, "code", None) == ErrorCode.PERMISSION_DENIED
