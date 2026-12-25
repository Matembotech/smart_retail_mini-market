"""Tests for Stage 3 Catalogue & Units: barcode generation, schemas, RBAC, resolution."""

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
from app.modules.catalogue import service
from app.modules.catalogue.barcode import (
    generate_internal_code128_value,
    is_valid_luhn,
    normalize_barcode_value,
)
from app.modules.catalogue.models import (
    BarcodeType,
    Category,
    Product,
    ProductBarcode,
    ProductUnitConversion,
    Unit,
    UnitKind,
)
from app.modules.catalogue.schemas import (
    BarcodeAssignRequest,
    ProductCreateRequest,
    ProductDetailResponse,
    UnitConversionCreateRequest,
)
from app.modules.identity.dependencies import AuthContext, get_auth_context
from app.modules.identity.models import PermissionCode, UserRole
from app.modules.identity.security import create_reauth_token


def _auth(
    *,
    role: UserRole = UserRole.OWNER,
    perms: set[PermissionCode] | None = None,
) -> AuthContext:
    user = SimpleNamespace(id=uuid.uuid4(), role=role, is_active=True)
    return AuthContext(
        user=user,  # type: ignore[arg-type]
        session_id=uuid.uuid4(),
        permissions=frozenset(perms or set()),
    )


def _product_detail_response() -> ProductDetailResponse:
    now = utc_now()
    return ProductDetailResponse.model_validate(
        {
            "id": uuid.uuid4(),
            "name": "Soda 500ml",
            "description": None,
            "category_id": uuid.uuid4(),
            "category": {"id": uuid.uuid4(), "name": "Beverages", "is_active": True},
            "base_unit_id": uuid.uuid4(),
            "base_unit": {
                "id": uuid.uuid4(),
                "name": "Piece",
                "symbol": "pc",
                "unit_kind": UnitKind.PIECE,
            },
            "cost_price": Decimal("500.00"),
            "base_selling_price": Decimal("800.00"),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
            "unit_conversions": [],
            "barcodes": [],
        }
    )


# --------------------------------------------------------------------------- #
# Barcode generation and normalization
# --------------------------------------------------------------------------- #
def test_generated_internal_code128_values_are_valid_and_prefixed() -> None:
    values = {generate_internal_code128_value() for _ in range(25)}
    for value in values:
        assert len(value) == 12
        assert value.isdigit()
        assert value.startswith("200")
        assert is_valid_luhn(value)


def test_barcode_normalization_accepts_aliases_and_rejects_bad_chars() -> None:
    assert normalize_barcode_value("  EAN-123456  ") == "EAN-123456"
    assert normalize_barcode_value("200123456789") == "200123456789"
    with pytest.raises(ValueError, match="Barcode value"):
        normalize_barcode_value("ab")
    with pytest.raises(ValueError, match="Barcode value"):
        normalize_barcode_value("bad barcode!")


# --------------------------------------------------------------------------- #
# Schema validation
# --------------------------------------------------------------------------- #
def test_product_money_schema_rejects_float_and_fractional_shillings() -> None:
    common = {
        "name": "Soda 500ml",
        "category_id": uuid.uuid4(),
        "base_unit_id": uuid.uuid4(),
        "base_selling_price": "800.00",
    }
    payload = ProductCreateRequest(**common)
    assert payload.base_selling_price == Decimal("800.00")
    assert payload.cost_price == Decimal("0.00")

    with pytest.raises(ValidationError):
        ProductCreateRequest(**{**common, "base_selling_price": 800.5})
    with pytest.raises(ValidationError):
        ProductCreateRequest(**{**common, "base_selling_price": "800.005"})
    with pytest.raises(ValidationError):
        ProductCreateRequest(**{**common, "cost_price": "-1"})


def test_unit_conversion_schema_requires_positive_exact_factor() -> None:
    valid = UnitConversionCreateRequest(unit_id=uuid.uuid4(), factor_to_base="24")
    assert valid.factor_to_base == Decimal("24.000000")

    with pytest.raises(ValidationError):
        UnitConversionCreateRequest(unit_id=uuid.uuid4(), factor_to_base="0")
    with pytest.raises(ValidationError):
        UnitConversionCreateRequest(unit_id=uuid.uuid4(), factor_to_base=2.5)


def test_barcode_assign_schema_normalizes_optional_value() -> None:
    generated = BarcodeAssignRequest()
    assert generated.barcode_value is None
    assert generated.barcode_type == BarcodeType.INTERNAL_CODE128

    assigned = BarcodeAssignRequest(barcode_value="  EAN-123456  ", barcode_type="ean13")
    assert assigned.barcode_value == "EAN-123456"

    with pytest.raises(ValidationError):
        BarcodeAssignRequest(barcode_value="bad barcode!")


# --------------------------------------------------------------------------- #
# Barcode resolution logic
# --------------------------------------------------------------------------- #
class _FakeResultDB:
    def __init__(self, barcode: ProductBarcode | None) -> None:
        self.barcode = barcode

    def scalar(self, _stmt: object) -> ProductBarcode | None:
        return self.barcode


def _make_barcode_graph(
    *, barcode_active: bool = True, product_active: bool = True
) -> ProductBarcode:
    now = utc_now()
    category = Category(
        id=uuid.uuid4(),
        name="Beverages",
        description=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    unit = Unit(
        id=uuid.uuid4(),
        name="Piece",
        symbol="pc",
        unit_kind=UnitKind.PIECE.value,
        created_at=now,
        updated_at=now,
    )
    product = Product(
        id=uuid.uuid4(),
        name="Soda 500ml",
        description=None,
        category_id=category.id,
        base_unit_id=unit.id,
        cost_price=Decimal("500.00"),
        base_selling_price=Decimal("800.00"),
        is_active=product_active,
        created_at=now,
        updated_at=now,
    )
    product.category = category
    product.base_unit = unit

    conversion = ProductUnitConversion(
        id=uuid.uuid4(),
        product_id=product.id,
        unit_id=unit.id,
        factor_to_base=Decimal("1.000000"),
        is_default_sale_unit=True,
        created_at=now,
        updated_at=now,
    )
    conversion.unit = unit
    product.unit_conversions = [conversion]

    barcode = ProductBarcode(
        id=uuid.uuid4(),
        product_id=product.id,
        barcode_value="200123456789",
        barcode_type=BarcodeType.INTERNAL_CODE128.value,
        unit_id=None,
        is_active=barcode_active,
        created_at=now,
        updated_at=now,
    )
    barcode.product = product
    barcode.unit = None
    return barcode


def test_resolve_barcode_returns_product_and_default_sale_unit() -> None:
    barcode = _make_barcode_graph()
    resolved = service.resolve_barcode(_FakeResultDB(barcode), barcode_value="200123456789")  # type: ignore[arg-type]
    assert resolved.barcode_value == "200123456789"
    assert resolved.product.name == "Soda 500ml"
    assert resolved.unit.symbol == "pc"
    assert resolved.factor_to_base == Decimal("1.000000")
    assert resolved.is_default_sale_unit is True


def test_resolve_barcode_rejects_unknown_inactive_or_inactive_product() -> None:
    with pytest.raises(AppError) as missing:
        service.resolve_barcode(_FakeResultDB(None), barcode_value="999")  # type: ignore[arg-type]
    assert missing.value.code == ErrorCode.NOT_FOUND

    inactive_barcode = _make_barcode_graph(barcode_active=False)
    with pytest.raises(AppError) as inactive:
        service.resolve_barcode(_FakeResultDB(inactive_barcode), barcode_value="200123456789")  # type: ignore[arg-type]
    assert inactive.value.code == ErrorCode.BARCODE_INACTIVE

    inactive_product = _make_barcode_graph(product_active=False)
    with pytest.raises(AppError) as product_inactive:
        service.resolve_barcode(_FakeResultDB(inactive_product), barcode_value="200123456789")  # type: ignore[arg-type]
    assert product_inactive.value.code == ErrorCode.PRODUCT_INACTIVE


# --------------------------------------------------------------------------- #
# API permission checks and re-authentication
# --------------------------------------------------------------------------- #
def test_catalogue_write_requires_manage_products_permission(test_settings: Settings) -> None:
    now = utc_now()
    category = Category(
        id=uuid.uuid4(),
        name="Beverages",
        description=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None

    employee_auth = _auth(role=UserRole.EMPLOYEE, perms=set())
    app.dependency_overrides[get_auth_context] = lambda: employee_auth
    with TestClient(app) as client:
        denied = client.post("/api/v1/categories", json={"name": "Beverages"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == ErrorCode.PERMISSION_DENIED

    permitted_auth = _auth(role=UserRole.EMPLOYEE, perms={PermissionCode.MANAGE_PRODUCTS_PRICES})
    app.dependency_overrides[get_auth_context] = lambda: permitted_auth
    with (
        patch.object(service, "create_category", return_value=category) as mocked,
        TestClient(app) as client,
    ):
        created = client.post("/api/v1/categories", json={"name": "Beverages"})
    assert created.status_code == 201
    assert created.json()["name"] == "Beverages"
    mocked.assert_called_once()


def test_product_price_update_requires_reauth_token(test_settings: Settings) -> None:
    auth = _auth()
    product_id = uuid.uuid4()
    detail = _product_detail_response()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: auth
    app.dependency_overrides[get_settings] = lambda: test_settings

    with (
        patch.object(service, "update_product", return_value=detail) as mocked,
        TestClient(app) as client,
    ):
        blocked = client.patch(
            f"/api/v1/products/{product_id}", json={"base_selling_price": "900.00"}
        )
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == ErrorCode.REAUTH_REQUIRED
        mocked.assert_not_called()

        token, _ = create_reauth_token(
            user_id=auth.user.id,
            session_id=auth.session_id,
            settings=test_settings,
        )
        allowed = client.patch(
            f"/api/v1/products/{product_id}",
            json={"base_selling_price": "900.00"},
            headers={"X-Reauth-Token": token},
        )
    assert allowed.status_code == 200
    assert allowed.json()["name"] == "Soda 500ml"
    mocked.assert_called_once()


def test_non_price_product_update_does_not_require_reauth(test_settings: Settings) -> None:
    auth = _auth()
    detail = _product_detail_response()
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_auth_context] = lambda: auth
    app.dependency_overrides[get_settings] = lambda: test_settings

    with (
        patch.object(service, "update_product", return_value=detail),
        TestClient(app) as client,
    ):
        response = client.patch(f"/api/v1/products/{uuid.uuid4()}", json={"name": "Renamed Soda"})
    assert response.status_code == 200
