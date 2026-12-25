"""Tests for Stage 5 POS: schemas, pricing, completion, corrections, RBAC and re-auth."""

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
from app.modules.catalogue import service as catalogue_service
from app.modules.catalogue.models import ProductUnitConversion
from app.modules.identity.dependencies import get_auth_context
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.identity.security import create_reauth_token
from app.modules.inventory.models import MovementType
from app.modules.payments.models import PaymentStatus
from app.modules.pos import service
from app.modules.pos.models import CorrectionType, SaleStatus
from app.modules.pos.schemas import (
    ReceiptResponse,
    SaleCorrectionRequest,
    SaleDiscountRequest,
    SaleItemAddRequest,
    SaleItemsPatchRequest,
    SaleResponse,
)
from tests.ops_helpers import (
    FakeSession,
    make_auth,
    make_product_response,
    make_sale_response,
)


def _make_sale(
    *,
    employee_id: uuid.UUID | None = None,
    status: str = SaleStatus.DRAFT.value,
    grand_total: str = "2000.00",
    paid_status: PaymentStatus | None = None,
    paid_amount: str = "2000.00",
):
    employee_id = employee_id or uuid.uuid4()
    sale_id = uuid.uuid4()
    item = SimpleNamespace(
        id=uuid.uuid4(),
        product_id=uuid.uuid4(),
        product_name_snapshot="Soda 500ml",
        unit_id=uuid.uuid4(),
        unit_symbol_snapshot="pc",
        quantity=Decimal("2.5000"),
        factor_to_base=Decimal("1.000000"),
        unit_price=Decimal("800.00"),
        cost_price_snapshot=Decimal("500.00"),
        line_total=Decimal("2000.00"),
    )
    payments = []
    if paid_status is not None:
        now = utc_now()
        payments.append(
            SimpleNamespace(
                id=uuid.uuid4(),
                sale_id=sale_id,
                method="cash",
                amount=Decimal(paid_amount),
                status=paid_status.value,
                amount_tendered=Decimal(paid_amount),
                change_amount=Decimal("0.00"),
                provider_reference=None,
                failure_reason=None,
                reconciliation_note=None,
                created_by_user_id=employee_id,
                confirmed_at=now if paid_status == PaymentStatus.CONFIRMED else None,
                failed_at=None,
                reversed_at=None,
                created_at=now,
                updated_at=now,
            )
        )
    sale = SimpleNamespace(
        id=sale_id,
        sale_number="SALE-20261220-ABC123",
        employee_id=employee_id,
        status=status,
        source="online",
        subtotal=Decimal(grand_total),
        discount_total=Decimal("0.00"),
        grand_total=Decimal(grand_total),
        note=None,
        idempotency_key=None,
        created_at=utc_now(),
        updated_at=utc_now(),
        completed_at=None,
        voided_at=None,
        refunded_at=None,
        items=[item],
        payments=payments,
        corrections=[],
    )
    return sale


def _sale_response_for(sale, *, status: str | None = None) -> SaleResponse:
    data = make_sale_response(
        sale_id=sale.id,
        employee_id=sale.employee_id,
        status=status or sale.status,
        grand_total=str(sale.grand_total),
    )
    return SaleResponse.model_validate(data)


# --------------------------------------------------------------------------- #
# Schema validation
# --------------------------------------------------------------------------- #
def test_pos_schemas_validate_identifiers_discounts_and_quantities() -> None:
    product_id = uuid.uuid4()
    add = SaleItemAddRequest(product_id=product_id, quantity="1.5")
    assert add.quantity == Decimal("1.5000")

    barcode = SaleItemAddRequest(barcode_value=" 200123456789 ", quantity="2")
    assert barcode.barcode_value == "200123456789"
    with pytest.raises(ValidationError):
        SaleItemAddRequest(quantity="1")
    with pytest.raises(ValidationError):
        SaleItemAddRequest(product_id=product_id, barcode_value="200123456789")
    with pytest.raises(ValidationError):
        SaleItemAddRequest(product_id=product_id, quantity="0")
    with pytest.raises(ValidationError):
        SaleItemAddRequest(product_id=product_id, quantity=1.25)

    with pytest.raises(ValidationError):
        SaleItemsPatchRequest()
    patch_payload = SaleItemsPatchRequest(
        add=[{"product_id": str(product_id), "quantity": "1"}],
        update=[{"item_id": str(uuid.uuid4()), "quantity": "2"}],
        remove=[str(uuid.uuid4())],
    )
    assert len(patch_payload.add) == 1
    assert len(patch_payload.update) == 1
    assert len(patch_payload.remove) == 1

    assert SaleDiscountRequest(discount_amount="100.00").discount_amount == Decimal("100.00")
    assert SaleDiscountRequest(discount_percent="12.5").discount_percent == Decimal("12.5")
    with pytest.raises(ValidationError):
        SaleDiscountRequest()
    with pytest.raises(ValidationError):
        SaleDiscountRequest(discount_amount="10", discount_percent="10")
    with pytest.raises(ValidationError):
        SaleDiscountRequest(discount_percent=10.5)

    reason = SaleCorrectionRequest(reason="  Customer changed mind  ", restock=False)
    assert reason.reason == "Customer changed mind"
    assert reason.restock is False
    with pytest.raises(ValidationError):
        SaleCorrectionRequest(reason="no")


def test_resolve_sale_price_uses_override_or_conversion_factor() -> None:
    product = make_product_response()
    base_conversion = ProductUnitConversion(
        id=uuid.uuid4(),
        product_id=product.id,
        unit_id=product.base_unit_id,
        factor_to_base=Decimal("1.000000"),
        selling_price=None,
        is_default_sale_unit=True,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    assert catalogue_service.resolve_sale_price(product, base_conversion) == Decimal("800.00")

    pack_conversion = ProductUnitConversion(
        id=uuid.uuid4(),
        product_id=product.id,
        unit_id=uuid.uuid4(),
        factor_to_base=Decimal("24.000000"),
        selling_price=None,
        is_default_sale_unit=False,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    assert catalogue_service.resolve_sale_price(product, pack_conversion) == Decimal("19200.00")

    pack_conversion.selling_price = Decimal("18500.00")
    assert catalogue_service.resolve_sale_price(product, pack_conversion) == Decimal("18500.00")


# --------------------------------------------------------------------------- #
# Draft completion and stock deduction
# --------------------------------------------------------------------------- #
def test_finalize_sale_if_ready_deducts_stock_and_completes() -> None:
    sale = _make_sale(paid_status=PaymentStatus.CONFIRMED)
    db = FakeSession()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with patch.object(
        service.inventory_service, "apply_stock_movement", return_value=object()
    ) as apply_movement:
        completed = service.finalize_sale_if_ready(
            db, sale, actor_id=sale.employee_id, settings=settings
        )
    assert completed is True
    assert sale.status == SaleStatus.COMPLETED.value
    assert sale.completed_at is not None
    apply_movement.assert_called_once()
    kwargs = apply_movement.call_args.kwargs
    assert kwargs["base_quantity_delta"] == Decimal("-2.5000")
    assert kwargs["movement_type"] == MovementType.SALE
    assert kwargs["allow_negative"] is False
    actions = [entry.action for entry in db.added if hasattr(entry, "action")]
    assert "sale.completed" in actions


def test_finalize_sale_if_ready_waits_for_full_payment() -> None:
    sale = _make_sale(paid_status=PaymentStatus.PENDING, paid_amount="1000.00")
    db = FakeSession()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with patch.object(service.inventory_service, "apply_stock_movement") as apply_movement:
        completed = service.finalize_sale_if_ready(
            db, sale, actor_id=sale.employee_id, settings=settings
        )
    assert completed is False
    assert sale.status == SaleStatus.DRAFT.value
    apply_movement.assert_not_called()


def test_finalize_sale_respects_allow_negative_stock_policy() -> None:
    sale = _make_sale(paid_status=PaymentStatus.CONFIRMED)
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
        allow_negative_stock=True,
    )
    with patch.object(
        service.inventory_service, "apply_stock_movement", return_value=object()
    ) as apply_movement:
        service.finalize_sale_if_ready(
            FakeSession(), sale, actor_id=sale.employee_id, settings=settings
        )
    assert apply_movement.call_args.kwargs["allow_negative"] is True


def test_complete_sale_requires_confirmed_payment_and_is_idempotent() -> None:
    sale = _make_sale(status=SaleStatus.DRAFT.value, paid_status=None)
    db = FakeSession()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with (
        patch.object(service, "get_sale_or_404", return_value=sale),
        pytest.raises(AppError) as exc,
    ):
        service.complete_sale(
            db,  # type: ignore[arg-type]
            actor_id=sale.employee_id,
            sale_id=sale.id,
            idempotency_key=None,
            settings=settings,
        )
    assert exc.value.code == ErrorCode.PAYMENT_PENDING

    completed = _make_sale(status=SaleStatus.COMPLETED.value, paid_status=PaymentStatus.CONFIRMED)
    with patch.object(service, "get_sale_or_404", return_value=completed):
        result = service.complete_sale(
            db,  # type: ignore[arg-type]
            actor_id=completed.employee_id,
            sale_id=completed.id,
            idempotency_key=None,
            settings=settings,
        )
    assert result is completed


# --------------------------------------------------------------------------- #
# Corrections and draft discard
# --------------------------------------------------------------------------- #
def test_discard_draft_removes_unconfirmed_payments_and_blocks_confirmed() -> None:
    pending_payment = SimpleNamespace(id=uuid.uuid4(), status=PaymentStatus.PENDING.value)
    sale = _make_sale()
    sale.payments = [pending_payment]
    db = FakeSession()
    with patch.object(service, "get_sale_or_404", return_value=sale):
        service.discard_sale_draft(
            db,  # type: ignore[arg-type]
            actor_id=sale.employee_id,
            sale_id=sale.id,
        )
    assert pending_payment in db.deleted
    assert sale in db.deleted
    assert db.commits == 1

    confirmed_sale = _make_sale()
    confirmed_sale.payments = [
        SimpleNamespace(id=uuid.uuid4(), status=PaymentStatus.CONFIRMED.value)
    ]
    with (
        patch.object(service, "get_sale_or_404", return_value=confirmed_sale),
        pytest.raises(AppError) as exc,
    ):
        service.discard_sale_draft(
            FakeSession(),  # type: ignore[arg-type]
            actor_id=confirmed_sale.employee_id,
            sale_id=confirmed_sale.id,
        )
    assert exc.value.code == ErrorCode.CONFLICT

    completed_sale = _make_sale(status=SaleStatus.COMPLETED.value)
    with (
        patch.object(service, "get_sale_or_404", return_value=completed_sale),
        pytest.raises(AppError) as completed_exc,
    ):
        service.discard_sale_draft(
            FakeSession(),  # type: ignore[arg-type]
            actor_id=completed_sale.employee_id,
            sale_id=completed_sale.id,
        )
    assert completed_exc.value.code == ErrorCode.SALE_NOT_EDITABLE


def test_void_restocks_payments_are_reversed_and_audited() -> None:
    sale = _make_sale(
        status=SaleStatus.COMPLETED.value,
        paid_status=PaymentStatus.CONFIRMED,
    )
    db = FakeSession()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with (
        patch.object(service, "get_sale_or_404", return_value=sale),
        patch.object(
            service.inventory_service, "apply_stock_movement", return_value=object()
        ) as apply_movement,
        patch.object(
            service.payments_service, "reverse_payments_for_sale", return_value=1
        ) as reverse_payments,
    ):
        updated = service.correct_sale(
            db,  # type: ignore[arg-type]
            actor_id=sale.employee_id,
            sale_id=sale.id,
            correction_type=CorrectionType.VOID,
            payload=SaleCorrectionRequest(reason="Entered wrong product", restock=True),
            settings=settings,
        )
    assert updated is sale
    assert sale.status == SaleStatus.VOIDED.value
    assert sale.voided_at is not None
    apply_movement.assert_called_once()
    assert apply_movement.call_args.kwargs["base_quantity_delta"] == Decimal("2.5000")
    assert apply_movement.call_args.kwargs["movement_type"] == MovementType.VOID
    reverse_payments.assert_called_once()
    assert db.commits == 1
    assert len(db.added) >= 2


def test_correct_sale_rejects_draft_and_non_restock_skips_movement() -> None:
    draft = _make_sale(status=SaleStatus.DRAFT.value)
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with (
        patch.object(service, "get_sale_or_404", return_value=draft),
        pytest.raises(AppError) as exc,
    ):
        service.correct_sale(
            FakeSession(),  # type: ignore[arg-type]
            actor_id=draft.employee_id,
            sale_id=draft.id,
            correction_type=CorrectionType.REFUND,
            payload=SaleCorrectionRequest(reason="Reason here"),
            settings=settings,
        )
    assert exc.value.code == ErrorCode.SALE_NOT_EDITABLE

    completed = _make_sale(status=SaleStatus.COMPLETED.value)
    db = FakeSession()
    with (
        patch.object(service, "get_sale_or_404", return_value=completed),
        patch.object(service.inventory_service, "apply_stock_movement") as apply_movement,
        patch.object(service.payments_service, "reverse_payments_for_sale", return_value=0),
    ):
        service.correct_sale(
            db,  # type: ignore[arg-type]
            actor_id=completed.employee_id,
            sale_id=completed.id,
            correction_type=CorrectionType.REFUND,
            payload=SaleCorrectionRequest(reason="Damaged goods", restock=False),
            settings=settings,
        )
    assert completed.status == SaleStatus.REFUNDED.value
    apply_movement.assert_not_called()


# --------------------------------------------------------------------------- #
# API RBAC, visibility and re-auth
# --------------------------------------------------------------------------- #
def test_pos_draft_and_discount_endpoints_enforce_permissions(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    no_perms = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: no_perms
    with TestClient(app) as client:
        denied = client.post("/api/v1/sales/drafts", json={"note": "Counter 1"})
    assert denied.status_code == 403

    cashier = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    app.dependency_overrides[get_auth_context] = lambda: cashier
    sale = _make_sale(employee_id=cashier.user.id)
    sale_payload = _sale_response_for(sale)
    with (
        patch.object(service, "create_sale_draft", return_value=sale) as create_draft,
        patch.object(service, "sale_response", return_value=sale_payload),
        TestClient(app) as client,
    ):
        created = client.post(
            "/api/v1/sales/drafts",
            json={"note": "Counter 1"},
            headers={"Idempotency-Key": "draft-first"},
        )
    assert created.status_code == 201
    assert create_draft.call_args.kwargs["idempotency_key"] == "draft-first"

    with (
        patch.object(service, "get_sale_or_404", return_value=sale),
        TestClient(app) as client,
    ):
        no_discount_perm = client.post(
            f"/api/v1/sales/{sale.id}/discount",
            json={"discount_amount": "100.00", "reason": "Loyalty"},
        )
    assert no_discount_perm.status_code == 403
    assert no_discount_perm.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    discount_auth = make_auth(
        role=UserRole.EMPLOYEE,
        perms={PermissionCode.PROCESS_POS_SALES, PermissionCode.APPLY_DISCOUNT},
    )
    app.dependency_overrides[get_auth_context] = lambda: discount_auth
    sale.employee_id = discount_auth.user.id
    with (
        patch.object(service, "get_sale_or_404", return_value=sale),
        patch.object(service, "apply_sale_discount", return_value=sale) as apply_discount,
        patch.object(service, "sale_response", return_value=sale_payload),
        TestClient(app) as client,
    ):
        discounted = client.post(
            f"/api/v1/sales/{sale.id}/discount",
            json={"discount_percent": "5", "reason": "Loyalty"},
        )
    assert discounted.status_code == 200
    apply_discount.assert_called_once()


def test_pos_sale_visibility_and_reauth_for_void(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    cashier = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.PROCESS_POS_SALES})
    other_sale = _make_sale(employee_id=uuid.uuid4())
    other_sale_payload = _sale_response_for(other_sale)
    app.dependency_overrides[get_auth_context] = lambda: cashier
    with (
        patch.object(service, "get_sale_or_404", return_value=other_sale),
        TestClient(app) as client,
    ):
        forbidden = client.get(f"/api/v1/sales/{other_sale.id}")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner
    completed_sale = _make_sale(
        employee_id=cashier.user.id,
        status=SaleStatus.COMPLETED.value,
        paid_status=PaymentStatus.CONFIRMED,
    )
    completed_payload = _sale_response_for(completed_sale)
    with (
        patch.object(service, "get_sale_or_404", return_value=completed_sale),
        patch.object(service, "sale_response", return_value=completed_payload),
        patch.object(service, "correct_sale", return_value=completed_sale) as correct_sale,
        TestClient(app) as client,
    ):
        blocked = client.post(
            f"/api/v1/sales/{completed_sale.id}/void",
            json={"reason": "Wrong items", "restock": True},
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        correct_sale.assert_not_called()

        token, _ = create_reauth_token(
            user_id=owner.user.id, session_id=owner.session_id, settings=test_settings
        )
        allowed = client.post(
            f"/api/v1/sales/{completed_sale.id}/void",
            json={"reason": "Wrong items", "restock": True},
            headers={"X-Reauth-Token": token},
        )
    assert allowed.status_code == 200
    assert "voided" in allowed.json()["message"].lower()
    correct_sale.assert_called_once()
    assert correct_sale.call_args.kwargs["correction_type"] == CorrectionType.VOID

    with (
        patch.object(service, "get_sale_or_404", return_value=other_sale),
        patch.object(service, "sale_response", return_value=other_sale_payload),
        TestClient(app) as client,
    ):
        owner_view = client.get(f"/api/v1/sales/{other_sale.id}")
    assert owner_view.status_code == 200


def test_receipt_endpoint_and_draft_discard(test_settings: Settings) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings
    owner = make_auth(role=UserRole.OWNER)
    app.dependency_overrides[get_auth_context] = lambda: owner

    sale = _make_sale(status=SaleStatus.COMPLETED.value, paid_status=PaymentStatus.CONFIRMED)
    now = utc_now()
    receipt = ReceiptResponse(
        business_name=test_settings.app_name,
        receipt_number=sale.sale_number,
        sale_id=sale.id,
        sale_number=sale.sale_number,
        status=SaleStatus.COMPLETED,
        issued_at=now,
        cashier_id=sale.employee_id,
        cashier_name="Test Cashier",
        currency="TZS",
        items=[],
        subtotal=Decimal("2000.00"),
        discount_total=Decimal("0.00"),
        grand_total=Decimal("2000.00"),
        payments=[],
        corrections=[],
        receipt_data={"sale_status": "completed"},
    )
    with (
        patch.object(service, "get_sale_or_404", return_value=sale),
        patch.object(service, "build_receipt", return_value=receipt) as build_receipt,
        TestClient(app) as client,
    ):
        response = client.get(f"/api/v1/sales/{sale.id}/receipt")
    assert response.status_code == 200
    assert response.json()["receipt_number"] == sale.sale_number
    build_receipt.assert_called_once()

    draft = _make_sale(employee_id=owner.user.id)
    with (
        patch.object(service, "get_sale_or_404", return_value=draft),
        patch.object(service, "discard_sale_draft") as discard,
        TestClient(app) as client,
    ):
        deleted = client.delete(f"/api/v1/sales/{draft.id}")
    assert deleted.status_code == 204
    discard.assert_called_once()


def test_pending_payment_serializes_zero_due_for_completed_sale() -> None:
    sale = _make_sale(status=SaleStatus.COMPLETED.value, paid_status=PaymentStatus.CONFIRMED)
    response = service.sale_response(sale)  # type: ignore[arg-type]
    assert response.amount_due == Decimal("0.00")
    assert response.amount_paid == Decimal("2000.00")
    assert response.status == SaleStatus.COMPLETED

    draft = _make_sale(status=SaleStatus.DRAFT.value, paid_status=None)
    draft_response = service.sale_response(draft)  # type: ignore[arg-type]
    assert draft_response.amount_due == Decimal("2000.00")
    assert draft_response.amount_paid == Decimal("0.00")


def test_receipt_blocks_draft_sale() -> None:
    draft = _make_sale()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    with (
        patch.object(service, "get_sale_or_404", return_value=draft),
        pytest.raises(AppError) as exc,
    ):
        service.build_receipt(
            FakeSession(),
            sale_id=draft.id,
            settings=settings,  # type: ignore[arg-type]
        )
    assert exc.value.code == ErrorCode.PAYMENT_PENDING
