"""Tests for Stage 7 Offline Sync: schemas, conflict detection, resolution, RBAC/re-auth."""

import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.db.session import get_db
from app.main import create_app
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.identity.security import create_reauth_token
from app.modules.sync import service
from app.modules.sync.models import SyncOperation
from app.modules.sync.schemas import (
    OfflinePaymentInput,
    OfflineSaleItemInput,
    OfflineSaleSubmitRequest,
    SyncOperationListResponse,
    SyncOperationResponse,
    SyncResolveRequest,
    SyncStatus,
    SyncSubmitResponse,
)
from tests.ops_helpers import (
    FakeSession,
    make_auth,
    make_operation_response,
    make_sync_submit_response,
)


def _settings(**overrides: object) -> Settings:
    base = {
        "app_env": "test",
        "debug": False,
        "secret_key": "test-secret-key-for-unit-tests-only-12345",
        "database_url": "postgresql+psycopg://u:p@localhost/db",
    }
    return Settings(**{**base, **overrides})


def _offline_payload(**overrides: object) -> OfflineSaleSubmitRequest:
    base: dict[str, object] = {
        "client_transaction_id": "device-01-0001",
        "device_id": "tablet-01",
        "items": [{"product_id": str(uuid.uuid4()), "quantity": "2"}],
        "payments": [{"method": "cash", "amount": "1600.00", "amount_tendered": "2000.00"}],
    }
    base.update(overrides)
    return OfflineSaleSubmitRequest(**base)


# --------------------------------------------------------------------------- #
# Schema validation
# --------------------------------------------------------------------------- #
def test_offline_sync_schemas_validate_payments_and_items() -> None:
    cash = OfflinePaymentInput(method="cash", amount="1000.00", amount_tendered="1500.00")
    assert cash.amount == Decimal("1000.00")
    with pytest.raises(ValidationError):
        OfflinePaymentInput(method="cash", amount="1000.00", amount_tendered="500.00")
    with pytest.raises(ValidationError):
        OfflinePaymentInput(method="mpesa", amount="1000.00", amount_tendered="1500.00")
    with pytest.raises(ValidationError):
        OfflinePaymentInput(method="mpesa", amount=1000.5)

    payload = _offline_payload()
    assert payload.discount_amount == Decimal("0.00")
    assert payload.items[0].quantity == Decimal("2.0000")
    assert len(payload.payments) == 1

    with pytest.raises(ValidationError):
        OfflineSaleItemInput(quantity="1")
    with pytest.raises(ValidationError):
        OfflineSaleItemInput(product_id=str(uuid.uuid4()), quantity="1", unit_price=800.5)
    with pytest.raises(ValidationError):
        _offline_payload(discount_amount=10.5)
    with pytest.raises(ValidationError):
        _offline_payload(client_transaction_id="ab")
    with pytest.raises(ValidationError):
        _offline_payload(items=[])


def test_sync_resolve_schema_requires_reason_and_action() -> None:
    resolve = SyncResolveRequest(
        action="approve", reason="Verified with cashier", override_stock=True
    )
    assert resolve.action == "approve"
    assert resolve.override_stock is True
    with pytest.raises(ValidationError):
        SyncResolveRequest(action="other", reason="Valid reason")
    with pytest.raises(ValidationError):
        SyncResolveRequest(action="reject", reason="no")


# --------------------------------------------------------------------------- #
# Conflict evaluation
# --------------------------------------------------------------------------- #
def _fake_product():
    product_id = uuid.uuid4()
    unit_id = uuid.uuid4()
    product = SimpleNamespace(
        id=product_id,
        name="Soda 500ml",
        cost_price=Decimal("500.00"),
        base_selling_price=Decimal("800.00"),
        base_unit_id=unit_id,
        is_active=True,
    )
    conversion = SimpleNamespace(
        unit_id=unit_id,
        factor_to_base=Decimal("1.000000"),
        selling_price=None,
    )
    unit = SimpleNamespace(id=unit_id, symbol="pc")
    return product, conversion, unit


def test_resolve_key_prefers_header_then_body_then_transaction_id() -> None:
    payload = _offline_payload(idempotency_key="body-key")
    assert service._resolve_key(payload, "header-key") == "header-key"
    assert service._resolve_key(payload, None) == "body-key"
    payload_without_key = _offline_payload()
    assert service._resolve_key(payload_without_key, None) == "device-01-0001"
    blank = _offline_payload(idempotency_key="   ")
    with pytest.raises(AppError) as exc:
        service._resolve_key(blank, "  ")
    assert exc.value.code == ErrorCode.VALIDATION_ERROR


def test_evaluate_payload_detects_price_total_stock_and_payment_conflicts() -> None:
    product, conversion, unit = _fake_product()
    payload = _offline_payload(
        items=[
            {
                "product_id": str(product.id),
                "quantity": "2",
                "unit_price": "700.00",
            }
        ],
        discount_amount="0.00",
        payments=[{"method": "cash", "amount": "1000.00", "amount_tendered": "1000.00"}],
        client_grand_total="1000.00",
    )
    db = SimpleNamespace(scalar=lambda _stmt: None)  # no inventory balance => zero stock
    settings = _settings()
    with patch.object(
        service.pos_service,
        "resolve_sale_line",
        return_value=(product, conversion, unit),
    ):
        evaluation = service._evaluate_payload(
            db,
            payload,
            settings=settings,  # type: ignore[arg-type]
        )
    conflict_types = {item["type"] for item in evaluation.conflicts}
    assert "price_changed" in conflict_types
    assert "total_changed" in conflict_types
    assert "insufficient_stock" in conflict_types
    assert "insufficient_payment_allocation" in conflict_types
    assert evaluation.subtotal == Decimal("1600.00")
    assert evaluation.grand_total == Decimal("1600.00")
    assert evaluation.base_requirements[product.id] == Decimal("2.0000")

    plenty_db = SimpleNamespace(
        scalar=lambda _stmt: SimpleNamespace(on_hand_base_qty=Decimal("10.0000"))
    )
    overpay_payload = _offline_payload(
        items=[{"product_id": str(product.id), "quantity": "2"}],
        payments=[{"method": "cash", "amount": "2000.00", "amount_tendered": "2000.00"}],
    )
    with patch.object(
        service.pos_service,
        "resolve_sale_line",
        return_value=(product, conversion, unit),
    ):
        overpay = service._evaluate_payload(
            plenty_db,
            overpay_payload,
            settings=settings,  # type: ignore[arg-type]
        )
    assert {item["type"] for item in overpay.conflicts} == {"payment_allocation_exceeds_total"}


def test_evaluate_payload_allows_negative_stock_setting_and_rejects_big_discount() -> None:
    product, conversion, unit = _fake_product()
    db = SimpleNamespace(scalar=lambda _stmt: None)
    payload = _offline_payload(
        items=[{"product_id": str(product.id), "quantity": "1"}],
        payments=[{"method": "cash", "amount": "800.00", "amount_tendered": "800.00"}],
    )
    with patch.object(
        service.pos_service,
        "resolve_sale_line",
        return_value=(product, conversion, unit),
    ):
        evaluation = service._evaluate_payload(
            db,
            payload,
            settings=_settings(allow_negative_stock=True),  # type: ignore[arg-type]
        )
    assert evaluation.conflicts == []

    too_much_discount = _offline_payload(
        items=[{"product_id": str(product.id), "quantity": "1"}],
        discount_amount="900.00",
        payments=[{"method": "cash", "amount": "1.00", "amount_tendered": "1.00"}],
    )
    with (
        patch.object(
            service.pos_service,
            "resolve_sale_line",
            return_value=(product, conversion, unit),
        ),
        pytest.raises(AppError) as exc,
    ):
        service._evaluate_payload(
            db,
            too_much_discount,
            settings=_settings(),  # type: ignore[arg-type]
        )
    assert exc.value.code == ErrorCode.VALIDATION_ERROR


# --------------------------------------------------------------------------- #
# Submission and resolution service logic
# --------------------------------------------------------------------------- #
def _sync_operation(
    *,
    status: str = SyncStatus.CONFLICT.value,
    employee_id: uuid.UUID | None = None,
    sale_id: uuid.UUID | None = None,
    payload: dict | None = None,
) -> SyncOperation:
    now = utc_now()
    operation = SyncOperation(
        id=uuid.uuid4(),
        client_transaction_id="device-01-0001",
        idempotency_key="device-01-0001",
        device_id="tablet-01",
        employee_id=employee_id or uuid.uuid4(),
        status=status,
        request_payload=payload,
        result_payload={"conflicts": [{"type": "price_changed"}]},
        conflict_reason="price_changed (sale)",
        error_code=str(ErrorCode.SYNC_CONFLICT),
        attempts=1,
        sale_id=sale_id,
        created_at=now,
        updated_at=now,
    )
    return operation


def test_submit_offline_sale_requires_discount_permission() -> None:
    payload = _offline_payload(
        items=[{"product_id": str(uuid.uuid4()), "quantity": "1"}],
        discount_amount="100.00",
        payments=[{"method": "cash", "amount": "700.00", "amount_tendered": "700.00"}],
    )
    with pytest.raises(AppError) as exc:
        service.submit_offline_sale(
            FakeSession(),  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            payload=payload,
            idempotency_key=None,
            settings=_settings(),
            can_apply_discount=False,
        )
    assert exc.value.code == ErrorCode.PERMISSION_DENIED


def test_submit_offline_sale_replays_existing_operation() -> None:
    actor_id = uuid.uuid4()
    existing_response = make_operation_response(employee_id=actor_id)
    operation = SimpleNamespace(**existing_response.model_dump())
    operation.sale = None
    db = FakeSession()
    db.scalar_value = operation
    payload = _offline_payload()
    response = service.submit_offline_sale(
        db,  # type: ignore[arg-type]
        actor_id=actor_id,
        payload=payload,
        idempotency_key=None,
        settings=_settings(),
        can_apply_discount=True,
    )
    assert response.replayed is True
    assert response.operation.id == existing_response.id


def test_submit_offline_sale_rejects_operation_from_another_user() -> None:
    actor_id = uuid.uuid4()
    other_operation = SimpleNamespace(employee_id=uuid.uuid4())
    db = FakeSession()
    db.scalar_value = other_operation
    with pytest.raises(AppError) as exc:
        service.submit_offline_sale(
            db,  # type: ignore[arg-type]
            actor_id=actor_id,
            payload=_offline_payload(),
            idempotency_key=None,
            settings=_settings(),
        )
    assert exc.value.code == ErrorCode.IDEMPOTENCY_CONFLICT


def test_resolve_conflict_reject_marks_failed_and_audits() -> None:
    operation = _sync_operation()
    db = FakeSession()
    payload = SyncResolveRequest(action="reject", reason="Customer already left")
    with patch.object(service, "get_operation_or_404", return_value=operation):
        result = service.resolve_conflict(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            operation_id=operation.id,
            payload=payload,
            settings=_settings(),
        )
    assert result.operation.status == SyncStatus.FAILED
    assert result.operation.error_code == "SYNC_REJECTED"
    assert result.sale is None
    assert operation.status == SyncStatus.FAILED.value
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "sync.conflict_rejected" in actions


def test_resolve_conflict_approve_blocks_unoverridden_stock_conflict() -> None:
    product_id = uuid.uuid4()
    operation = _sync_operation(
        payload=_offline_payload(
            items=[{"product_id": str(product_id), "quantity": "1"}],
            payments=[{"method": "cash", "amount": "800.00", "amount_tendered": "800.00"}],
        ).model_dump(mode="json")
    )
    evaluation = SimpleNamespace(conflicts=[{"type": "insufficient_stock"}])
    with (
        patch.object(service, "get_operation_or_404", return_value=operation),
        patch.object(service, "_evaluate_payload", return_value=evaluation),
        pytest.raises(AppError) as exc,
    ):
        service.resolve_conflict(
            FakeSession(),  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            operation_id=operation.id,
            payload=SyncResolveRequest(
                action="approve", reason="Approve sale", override_stock=False
            ),
            settings=_settings(),
        )
    assert exc.value.code == ErrorCode.SYNC_CONFLICT


def test_resolve_conflict_approve_records_sale_with_server_values() -> None:
    operation = _sync_operation(payload=_offline_payload().model_dump(mode="json"))
    fake_sale = SimpleNamespace(
        id=uuid.uuid4(),
        sale_number="SALE-20261220-ABC123",
        status="completed",
        grand_total=Decimal("1600.00"),
    )
    evaluation = SimpleNamespace(conflicts=[])
    db = FakeSession()
    payload = SyncResolveRequest(action="approve", reason="Prices verified", override_stock=True)
    with (
        patch.object(service, "get_operation_or_404", return_value=operation),
        patch.object(service, "_evaluate_payload", return_value=evaluation),
        patch.object(service, "_materialize_sale", return_value=fake_sale) as materialize,
    ):
        result = service.resolve_conflict(
            db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            operation_id=operation.id,
            payload=payload,
            settings=_settings(),
        )
    assert materialize.call_args.kwargs["allow_negative_override"] is True
    assert operation.status == SyncStatus.SYNCED.value
    assert operation.sale_id == fake_sale.id
    assert result.operation.id == operation.id
    assert result.operation.status == SyncStatus.SYNCED
    assert result.sale is None  # mocked operation has no loaded sale relationship
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "sync.conflict_approved" in actions


# --------------------------------------------------------------------------- #
# Sync API RBAC and re-auth
# --------------------------------------------------------------------------- #
def test_sync_submit_passes_discount_permission_flag(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    app.dependency_overrides[get_auth_context] = lambda: employee
    submit_response = make_sync_submit_response()
    request_body = {
        "client_transaction_id": "device-01-0001",
        "idempotency_key": "device-01-0001",
        "items": [{"product_id": str(uuid.uuid4()), "quantity": "1"}],
        "payments": [{"method": "cash", "amount": "800.00", "amount_tendered": "800.00"}],
    }
    with (
        patch.object(service, "submit_offline_sale", return_value=submit_response) as submit,
        TestClient(app) as client,
    ):
        response = client.post(
            "/api/v1/sync/sales",
            json=request_body,
            headers={"Idempotency-Key": "device-01-0001"},
        )
    assert response.status_code == 201
    assert submit.call_args.kwargs["can_apply_discount"] is False
    assert submit.call_args.kwargs["idempotency_key"] == "device-01-0001"

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    with (
        patch.object(service, "submit_offline_sale", return_value=submit_response) as submit,
        TestClient(app) as client,
    ):
        response = client.post("/api/v1/sync/sales", json=request_body)
    assert response.status_code == 201
    assert submit.call_args.kwargs["can_apply_discount"] is True


def test_sync_resolve_requires_owner_and_reauth(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings
    operation_id = uuid.uuid4()
    body = {"action": "reject", "reason": "Duplicate of another sale"}

    employee = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    app.dependency_overrides[get_auth_context] = lambda: employee
    with TestClient(app) as client:
        denied = client.post(f"/api/v1/sync/operations/{operation_id}/resolve", json=body)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    submit_response = make_sync_submit_response(status=SyncStatus.FAILED)
    with (
        patch.object(service, "resolve_conflict", return_value=submit_response) as resolve,
        TestClient(app) as client,
    ):
        blocked = client.post(f"/api/v1/sync/operations/{operation_id}/resolve", json=body)
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        resolve.assert_not_called()

        token, _ = create_reauth_token(
            user_id=owner.user.id, session_id=owner.session_id, settings=test_settings
        )
        allowed = client.post(
            f"/api/v1/sync/operations/{operation_id}/resolve",
            json=body,
            headers={"X-Reauth-Token": token},
        )
    assert allowed.status_code == 200
    resolve.assert_called_once()


def test_sync_operation_visibility_and_listing(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    employee = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    app.dependency_overrides[get_auth_context] = lambda: employee
    foreign_operation = make_operation_response()
    assert foreign_operation.employee_id != employee.user.id

    with (
        patch.object(service, "get_operation_or_404", return_value=foreign_operation),
        TestClient(app) as client,
    ):
        forbidden = client.get(f"/api/v1/sync/operations/{foreign_operation.id}")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    own_operation = make_operation_response(employee_id=employee.user.id)
    list_response = SyncOperationListResponse(items=[own_operation], total=1, limit=50, offset=0)
    with (
        patch.object(service, "get_operation_or_404", return_value=own_operation),
        patch.object(service, "list_operations", return_value=list_response) as list_ops,
        TestClient(app) as client,
    ):
        own = client.get(f"/api/v1/sync/operations/{own_operation.id}")
        listed = client.get("/api/v1/sync/operations?status=synced")
    assert own.status_code == 200
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert list_ops.call_args.kwargs["is_owner"] is False
    assert list_ops.call_args.kwargs["actor_id"] == employee.user.id

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    with (
        patch.object(service, "get_operation_or_404", return_value=foreign_operation),
        TestClient(app) as client,
    ):
        owner_view = client.get(f"/api/v1/sync/operations/{foreign_operation.id}")
    assert owner_view.status_code == 200


__all__ = [
    "SyncOperationResponse",
    "SyncSubmitResponse",
]
