"""Shared builders and mocks for Stage 4–10 backend tests."""

import uuid
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.core.time import utc_now
from app.modules.catalogue.schemas import ProductResponse
from app.modules.identity.dependencies import AuthContext
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.inventory.schemas import InventoryBalanceResponse
from app.modules.payments.models import PaymentMethod, PaymentStatus
from app.modules.payments.schemas import PaymentResponse
from app.modules.sync.schemas import (
    SyncOperationResponse,
    SyncStatus,
    SyncSubmitResponse,
)


def make_auth(
    *,
    role: UserRole = UserRole.OWNER,
    perms: set[PermissionCode] | None = None,
    user_id: uuid.UUID | None = None,
) -> AuthContext:
    user = SimpleNamespace(
        id=user_id or uuid.uuid4(),
        role=role,
        is_active=True,
        full_name="Test User",
    )
    return AuthContext(
        user=user,  # type: ignore[arg-type]
        session_id=uuid.uuid4(),
        permissions=frozenset(perms or set()),
    )


def make_product_response(*, product_id: uuid.UUID | None = None) -> ProductResponse:
    now = utc_now()
    return ProductResponse.model_validate(
        {
            "id": product_id or uuid.uuid4(),
            "name": "Soda 500ml",
            "description": None,
            "category_id": uuid.uuid4(),
            "category": {"id": uuid.uuid4(), "name": "Beverages", "is_active": True},
            "base_unit_id": uuid.uuid4(),
            "base_unit": {
                "id": uuid.uuid4(),
                "name": "Piece",
                "symbol": "pc",
                "unit_kind": "piece",
            },
            "cost_price": Decimal("500.00"),
            "base_selling_price": Decimal("800.00"),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
    )


def make_balance_response(
    *, product_id: uuid.UUID | None = None, on_hand: str = "10.0000"
) -> InventoryBalanceResponse:
    product = make_product_response(product_id=product_id)
    return InventoryBalanceResponse(
        product_id=product.id,
        product=product,
        on_hand_base_qty=Decimal(on_hand),
        reorder_level=Decimal("5.0000"),
        is_low_stock=Decimal(on_hand) <= Decimal("5.0000"),
        updated_at=utc_now(),
    )


def make_payment_response(
    *,
    sale_id: uuid.UUID | None = None,
    status: PaymentStatus = PaymentStatus.CONFIRMED,
    method: PaymentMethod = PaymentMethod.CASH,
) -> PaymentResponse:
    now = utc_now()
    return PaymentResponse(
        id=uuid.uuid4(),
        sale_id=sale_id or uuid.uuid4(),
        method=method,
        amount=Decimal("2000.00"),
        status=status,
        amount_tendered=Decimal("2000.00") if method == PaymentMethod.CASH else None,
        change_amount=Decimal("0.00") if method == PaymentMethod.CASH else None,
        provider_reference="MPESA-ABC123",
        failure_reason=None,
        reconciliation_note=None,
        created_by_user_id=uuid.uuid4(),
        confirmed_at=now if status == PaymentStatus.CONFIRMED else None,
        failed_at=now if status == PaymentStatus.FAILED else None,
        reversed_at=None,
        created_at=now,
        updated_at=now,
    )


def make_operation_response(
    *,
    status: SyncStatus = SyncStatus.SYNCED,
    employee_id: uuid.UUID | None = None,
) -> SyncOperationResponse:
    now = utc_now()
    return SyncOperationResponse(
        id=uuid.uuid4(),
        client_transaction_id="device-01-0001",
        idempotency_key="device-01-0001",
        device_id="device-01",
        employee_id=employee_id or uuid.uuid4(),
        status=status,
        request_payload=None,
        result_payload=None,
        conflict_reason=None,
        error_code=None,
        attempts=1,
        sale_id=None,
        created_at=now,
        updated_at=now,
        synced_at=now if status == SyncStatus.SYNCED else None,
    )


def make_sync_submit_response(
    *, replayed: bool = False, status: SyncStatus = SyncStatus.SYNCED
) -> SyncSubmitResponse:
    return SyncSubmitResponse(
        message="Offline sale processed.",
        replayed=replayed,
        operation=make_operation_response(status=status),
        sale=None,
    )


def make_sale_response(
    *,
    sale_id: uuid.UUID | None = None,
    employee_id: uuid.UUID | None = None,
    status: str = "draft",
    source: str = "online",
    subtotal: str = "2000.00",
    discount_total: str = "0.00",
    grand_total: str = "2000.00",
) -> dict:
    now = utc_now()
    return {
        "id": str(sale_id or uuid.uuid4()),
        "sale_number": "SALE-20261220-ABC123",
        "employee_id": str(employee_id or uuid.uuid4()),
        "employee_name": "Test Cashier",
        "status": status,
        "source": source,
        "subtotal": subtotal,
        "discount_total": discount_total,
        "grand_total": grand_total,
        "amount_paid": "0.00",
        "amount_due": grand_total if status == "draft" else "0.00",
        "note": None,
        "idempotency_key": None,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "completed_at": now.isoformat() if status == "completed" else None,
        "voided_at": None,
        "refunded_at": None,
        "items": [
            {
                "id": str(uuid.uuid4()),
                "product_id": str(uuid.uuid4()),
                "product_name_snapshot": "Soda 500ml",
                "unit_id": str(uuid.uuid4()),
                "unit_symbol_snapshot": "pc",
                "quantity": "2.5000",
                "factor_to_base": "1.000000",
                "unit_price": "800.00",
                "cost_price_snapshot": "500.00",
                "line_total": "2000.00",
            }
        ],
        "payments": [],
        "corrections": [],
    }


def make_report_summary_dict(*, report_id: uuid.UUID | None = None) -> dict:
    now = utc_now()
    return {
        "id": str(report_id or uuid.uuid4()),
        "period_year": 2026,
        "period_month": 12,
        "period_label": "December 2026",
        "status": "completed",
        "delivery_status": "sent",
        "send_email": True,
        "file_reference": "generated_reports/monthly-report-2026-12.pdf",
        "generated_at": now.isoformat(),
        "generated_by_user_id": str(uuid.uuid4()),
        "generation_attempts": 1,
        "last_error": None,
        "last_delivery_error": None,
        "created_at": now.isoformat(),
        "updated_at": (now + timedelta(seconds=1)).isoformat(),
    }


class FakeSession:
    """Minimal SQLAlchemy-like session for unit tests of service helpers."""

    def __init__(self) -> None:
        self.added: list[object] = []
        self.deleted: list[object] = []
        self.commits = 0
        self.flushes = 0
        self.rollbacks = 0
        self.closed = 0
        self.scalar_value: object = None
        self.scalars_result: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)

    def delete(self, obj: object) -> None:
        self.deleted.append(obj)

    def flush(self) -> None:
        self.flushes += 1

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed += 1

    def refresh(self, _obj: object, **_kwargs: object) -> None:
        return None

    def scalar(self, _stmt: object) -> object:
        return self.scalar_value

    def scalars(self, _stmt: object) -> "FakeScalars":
        return FakeScalars(self.scalars_result)

    def execute(self, _stmt: object) -> "FakeExecute":
        return FakeExecute([])

    def get(self, _model: object, _ident: object) -> object:
        return None


class FakeScalars:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)


class FakeExecute:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)

    def one(self) -> object:
        return self._rows[0]
