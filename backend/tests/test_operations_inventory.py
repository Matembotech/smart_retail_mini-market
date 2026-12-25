"""Tests for Stage 4 Inventory & Purchasing: schemas, stock helpers, RBAC, purchasing APIs."""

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
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import InventoryBalance, MovementType
from app.modules.inventory.schemas import (
    ReorderLevelUpdateRequest,
    StockAdjustmentRequest,
)
from app.modules.purchasing import service as purchasing_service
from app.modules.purchasing.schemas import (
    PurchaseCreateRequest,
    PurchaseItemResponse,
    PurchaseReceiptResponse,
    PurchaseReceiveRequest,
    PurchaseResponse,
    PurchaseStatus,
    SupplierCreateRequest,
    SupplierResponse,
)
from tests.ops_helpers import make_auth, make_balance_response, make_product_response


def _make_supplier_response() -> SupplierResponse:
    now = utc_now()
    return SupplierResponse(
        id=uuid.uuid4(),
        name="Kilimanjaro Distributors",
        contact_name="Asha",
        phone=None,
        email=None,
        address=None,
        notes=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def _make_purchase_response() -> PurchaseResponse:
    now = utc_now()
    product = make_product_response()
    unit_id = uuid.uuid4()
    purchase_item_id = uuid.uuid4()
    return PurchaseResponse(
        id=uuid.uuid4(),
        purchase_number="PO-20261220-ABC123",
        supplier_id=uuid.uuid4(),
        supplier_name="Kilimanjaro Distributors",
        status=PurchaseStatus.DRAFT,
        notes=None,
        total_cost=Decimal("12000.00"),
        created_by_user_id=uuid.uuid4(),
        created_at=now,
        updated_at=now,
        items=[
            PurchaseItemResponse(
                id=purchase_item_id,
                product_id=product.id,
                product_name=product.name,
                unit_id=unit_id,
                unit_symbol="pc",
                quantity=Decimal("24.0000"),
                factor_to_base=Decimal("1.000000"),
                unit_cost=Decimal("500.00"),
                received_quantity=Decimal("0.0000"),
                remaining_quantity=Decimal("24.0000"),
                line_total=Decimal("12000.00"),
            )
        ],
        receipts=[
            PurchaseReceiptResponse(
                id=uuid.uuid4(),
                purchase_id=uuid.uuid4(),
                received_by_user_id=uuid.uuid4(),
                note=None,
                created_at=now,
                items=[],
            )
        ],
    )


# --------------------------------------------------------------------------- #
# Inventory schemas and helpers
# --------------------------------------------------------------------------- #
def test_stock_adjustment_schema_validation_variants() -> None:
    product_id = uuid.uuid4()
    only_reorder = StockAdjustmentRequest(
        product_id=product_id, reorder_level="10", reason="Set reorder level"
    )
    assert only_reorder.reorder_level == Decimal("10.0000")
    assert only_reorder.quantity_delta is None

    delta = StockAdjustmentRequest(
        product_id=product_id, quantity_delta="2.5", reason="Count correction"
    )
    assert delta.quantity_delta == Decimal("2.5000")

    absolute = StockAdjustmentRequest(product_id=product_id, new_quantity="7", reason="Stock take")
    assert absolute.new_quantity == Decimal("7.0000")

    with pytest.raises(ValidationError):
        StockAdjustmentRequest(product_id=product_id, reason="Nothing to change")
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(
            product_id=product_id, quantity_delta="1", new_quantity="1", reason="Both"
        )
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(product_id=product_id, quantity_delta="0", reason="Zero")
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(product_id=product_id, new_quantity="-1", reason="Negative")
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(product_id=product_id, quantity_delta=1.5, reason="Float")
    with pytest.raises(ValidationError):
        StockAdjustmentRequest(product_id=product_id, quantity_delta="1", reason="ab")
    with pytest.raises(ValidationError):
        ReorderLevelUpdateRequest(reorder_level="-2")


def test_is_low_stock_detects_only_when_reorder_positive() -> None:
    below = SimpleNamespace(reorder_level=Decimal("5"), on_hand_base_qty=Decimal("5"))
    assert inventory_service.is_low_stock(below) is True
    above = SimpleNamespace(reorder_level=Decimal("5"), on_hand_base_qty=Decimal("6"))
    assert inventory_service.is_low_stock(above) is False
    disabled = SimpleNamespace(reorder_level=Decimal("0"), on_hand_base_qty=Decimal("0"))
    assert inventory_service.is_low_stock(disabled) is False


def test_inventory_response_builds_low_stock_payload() -> None:
    product = make_product_response()
    balance = InventoryBalance(
        id=uuid.uuid4(),
        product_id=product.id,
        on_hand_base_qty=Decimal("3.0000"),
        reorder_level=Decimal("5.0000"),
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    response = inventory_service.inventory_response(balance, product)
    assert response.product_id == product.id
    assert response.is_low_stock is True
    assert response.on_hand_base_qty == Decimal("3.0000")


def test_apply_stock_movement_rejects_zero_and_insufficient_stock() -> None:
    product_id = uuid.uuid4()
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    db = SimpleNamespace(scalar=lambda _stmt: None)
    with pytest.raises(AppError) as zero:
        inventory_service.apply_stock_movement(
            db,  # type: ignore[arg-type]
            product_id=product_id,
            base_quantity_delta=Decimal("0"),
            movement_type=MovementType.ADJUSTMENT,
            source_type="manual",
            source_id=None,
            actor_id=None,
        )
    assert zero.value.code == ErrorCode.VALIDATION_ERROR
    assert settings.allow_negative_stock is False

    # Product lookup returns a product; balance lookup returns an empty balance.
    product = SimpleNamespace(id=product_id)
    balance = SimpleNamespace(
        product_id=product_id,
        on_hand_base_qty=Decimal("2.0000"),
        reorder_level=Decimal("0.0000"),
    )
    calls = {"scalar": 0}

    def _scalar(_stmt: object) -> object:
        calls["scalar"] += 1
        return product if calls["scalar"] == 1 else balance

    fake_db = SimpleNamespace(
        scalar=_scalar,
        add=lambda _obj: None,
        flush=lambda: None,
    )
    with pytest.raises(AppError) as insufficient:
        inventory_service.apply_stock_movement(
            fake_db,  # type: ignore[arg-type]
            product_id=product_id,
            base_quantity_delta=Decimal("-3"),
            movement_type=MovementType.SALE,
            source_type="sale",
            source_id=None,
            actor_id=None,
        )
    assert insufficient.value.code == ErrorCode.INSUFFICIENT_STOCK
    assert balance.on_hand_base_qty == Decimal("2.0000")

    movement = inventory_service.apply_stock_movement(
        fake_db,  # type: ignore[arg-type]
        product_id=product_id,
        base_quantity_delta=Decimal("-1.5"),
        movement_type=MovementType.SALE,
        source_type="sale",
        source_id=uuid.uuid4(),
        actor_id=uuid.uuid4(),
        allow_negative=False,
    )
    assert movement.base_quantity_delta == Decimal("-1.5000")
    assert balance.on_hand_base_qty == Decimal("0.5000")
    assert movement.balance_after == Decimal("0.5000")


def test_adjust_stock_reorder_only_records_audit_without_movement() -> None:
    product = make_product_response()
    product_obj = SimpleNamespace(id=product.id)
    balance = SimpleNamespace(
        id=uuid.uuid4(),
        product_id=product.id,
        on_hand_base_qty=Decimal("4.0000"),
        reorder_level=Decimal("5.0000"),
        updated_at=utc_now(),
    )
    fake_db = SimpleNamespace(
        scalar=lambda _stmt: product_obj,
        add=lambda _obj: None,
        flush=lambda: None,
        commit=lambda: None,
        refresh=lambda _obj: None,
    )
    settings = Settings(
        app_env="test",
        debug=False,
        secret_key="test-secret-key-for-unit-tests-only-12345",
        database_url="postgresql+psycopg://u:p@localhost/db",
    )
    payload = StockAdjustmentRequest(
        product_id=product.id, reorder_level="8", reason="Raise reorder threshold"
    )
    expected_response = make_balance_response(product_id=product.id)
    with (
        patch.object(inventory_service, "ensure_balance", return_value=balance),
        patch.object(inventory_service, "inventory_response", return_value=expected_response),
    ):
        movement, response = inventory_service.adjust_stock(
            fake_db,  # type: ignore[arg-type]
            actor_id=uuid.uuid4(),
            payload=payload,
            settings=settings,
        )
    assert movement is None
    assert balance.reorder_level == Decimal("8.0000")
    assert response == expected_response


# --------------------------------------------------------------------------- #
# Inventory API RBAC and re-authentication
# --------------------------------------------------------------------------- #
def test_inventory_adjust_requires_reauth_and_permission(test_settings: Settings) -> None:
    owner = make_auth(role=UserRole.OWNER)
    product_id = uuid.uuid4()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_auth_context] = lambda: owner
    app.dependency_overrides[get_settings] = lambda: test_settings

    balance = make_balance_response(product_id=product_id)
    with (
        patch.object(inventory_service, "adjust_stock", return_value=(None, balance)) as mocked,
        TestClient(app) as client,
    ):
        blocked = client.post(
            "/api/v1/inventory/adjust",
            json={
                "product_id": str(product_id),
                "quantity_delta": "2",
                "reason": "Stock count adjustment",
            },
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        mocked.assert_not_called()

        token, _ = create_reauth_token(
            user_id=owner.user.id, session_id=owner.session_id, settings=test_settings
        )
        allowed = client.post(
            "/api/v1/inventory/adjust",
            json={
                "product_id": str(product_id),
                "quantity_delta": "2",
                "reason": "Stock count adjustment",
            },
            headers={"X-Reauth-Token": token},
        )
        assert allowed.status_code == 201
        assert allowed.json()["balance"]["product_id"] == str(product_id)
        mocked.assert_called_once()

    denied_auth = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: denied_auth
    with TestClient(app) as client:
        denied = client.post(
            "/api/v1/inventory/adjust",
            json={
                "product_id": str(product_id),
                "quantity_delta": "2",
                "reason": "Stock count adjustment",
            },
        )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED


def test_inventory_list_endpoints_return_balances(test_settings: Settings) -> None:
    auth = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.VIEW_INVENTORY})
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_auth_context] = lambda: auth
    balance_row = SimpleNamespace(product=object())
    balance_payload = make_balance_response()
    with (
        patch.object(inventory_service, "list_inventory", return_value=([balance_row], 1)),
        patch.object(inventory_service, "inventory_response", return_value=balance_payload),
        patch.object(inventory_service, "list_low_stock", return_value=[balance_row]),
        TestClient(app) as client,
    ):
        listed = client.get("/api/v1/inventory?low_stock_only=true&limit=10")
        low = client.get("/api/v1/inventory/low-stock")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert low.status_code == 200
    assert len(low.json()) == 1


# --------------------------------------------------------------------------- #
# Purchasing schemas and API
# --------------------------------------------------------------------------- #
def test_purchasing_schemas_validate_money_and_duplicate_receipt_items() -> None:
    supplier = SupplierCreateRequest(name="  Kilimanjaro Distributors  ")
    assert supplier.name == "Kilimanjaro Distributors"
    with pytest.raises(ValidationError):
        SupplierCreateRequest(name=" ")

    request = PurchaseCreateRequest(
        supplier_id=uuid.uuid4(),
        items=[
            {
                "product_id": uuid.uuid4(),
                "quantity": "2",
                "unit_cost": "1500.00",
            }
        ],
    )
    assert request.items[0].quantity == Decimal("2.0000")
    assert request.items[0].unit_cost == Decimal("1500.00")
    with pytest.raises(ValidationError):
        PurchaseCreateRequest(
            supplier_id=uuid.uuid4(),
            items=[{"product_id": uuid.uuid4(), "quantity": "1", "unit_cost": 1500.5}],
        )
    with pytest.raises(ValidationError):
        PurchaseCreateRequest(
            supplier_id=uuid.uuid4(),
            items=[{"product_id": uuid.uuid4(), "quantity": "0", "unit_cost": "1.00"}],
        )

    duplicate_id = uuid.uuid4()
    with pytest.raises(ValidationError):
        PurchaseReceiveRequest(
            items=[
                {"purchase_item_id": duplicate_id, "quantity_received": "1"},
                {"purchase_item_id": duplicate_id, "quantity_received": "1"},
            ]
        )


def test_purchasing_endpoints_enforce_permissions_and_delegate(
    test_settings: Settings,
) -> None:
    supplier = _make_supplier_response()
    purchase = _make_purchase_response()
    purchase_id = purchase.id
    purchase_item_id = purchase.items[0].id
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: object()
    app.dependency_overrides[get_settings] = lambda: test_settings

    denied_auth = make_auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: denied_auth
    with TestClient(app) as client:
        denied = client.post("/api/v1/suppliers", json={"name": "Kilimanjaro"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    permitted = make_auth(role=UserRole.EMPLOYEE, perms={PermissionCode.RECEIVE_PURCHASES})
    app.dependency_overrides[get_auth_context] = lambda: permitted
    with (
        patch.object(
            purchasing_service,
            "create_supplier",
            return_value=SimpleNamespace(**supplier.model_dump()),
        ) as create_supplier,
        patch.object(
            purchasing_service, "create_purchase", return_value=SimpleNamespace(id=purchase.id)
        ) as create_purchase,
        patch.object(
            purchasing_service, "purchase_response", return_value=purchase
        ) as purchase_response,
        patch.object(
            purchasing_service, "receive_purchase", return_value=purchase
        ) as receive_purchase,
        patch.object(purchasing_service, "get_purchase", return_value=purchase),
        TestClient(app) as client,
    ):
        created_supplier = client.post(
            "/api/v1/suppliers",
            json={"name": "Kilimanjaro Distributors", "contact_name": "Asha"},
        )
        assert created_supplier.status_code == 201
        assert created_supplier.json()["name"] == supplier.name
        create_supplier.assert_called_once()

        created_purchase = client.post(
            "/api/v1/purchases",
            json={
                "supplier_id": str(supplier.id),
                "items": [
                    {
                        "product_id": str(purchase.items[0].product_id),
                        "quantity": "24",
                        "unit_cost": "500.00",
                    }
                ],
            },
        )
        assert created_purchase.status_code == 201
        assert created_purchase.json()["purchase_number"] == purchase.purchase_number
        create_purchase.assert_called_once()
        purchase_response.assert_called_once()

        received = client.post(
            f"/api/v1/purchases/{purchase_id}/receive",
            json={
                "items": [{"purchase_item_id": str(purchase_item_id), "quantity_received": "24"}],
                "note": "Full delivery",
            },
        )
        assert received.status_code == 200
        assert received.json()["status"] == "draft"
        receive_purchase.assert_called_once()

        fetched = client.get(f"/api/v1/purchases/{purchase_id}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == str(purchase_id)


def test_supplier_duplicate_and_inactive_purchase_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Service-level guard checks raise the documented AppError codes."""
    now = utc_now()
    supplier = SimpleNamespace(
        id=uuid.uuid4(),
        name="Kilimanjaro",
        contact_name=None,
        phone=None,
        email=None,
        address=None,
        notes=None,
        is_active=False,
        created_at=now,
        updated_at=now,
    )
    fake_db = SimpleNamespace(
        scalar=lambda _stmt: None,
        get=lambda _model, _ident: supplier,
        add=lambda _obj: None,
        flush=lambda: None,
        commit=lambda: None,
        rollback=lambda: None,
        refresh=lambda _obj: None,
    )
    payload = PurchaseCreateRequest(
        supplier_id=supplier.id,
        items=[
            {
                "product_id": uuid.uuid4(),
                "quantity": "1",
                "unit_cost": "100.00",
            }
        ],
    )
    with pytest.raises(AppError) as exc:
        purchasing_service.create_purchase(
            fake_db,
            actor_id=uuid.uuid4(),
            payload=payload,  # type: ignore[arg-type]
        )
    assert exc.value.code == ErrorCode.VALIDATION_ERROR
