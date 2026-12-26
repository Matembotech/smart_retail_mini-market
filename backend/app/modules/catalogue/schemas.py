"""Pydantic request/response schemas for the Catalogue module (SDD §10)."""

import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.money import to_decimal_money
from app.modules.catalogue.barcode import normalize_barcode_value
from app.modules.catalogue.models import BarcodeType, UnitKind

_FACTOR_QUANTUM = Decimal("0.000001")


def _parse_decimal(value: object, *, field: str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise ValueError(f"{field} must be an exact decimal value (float is not allowed).")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        try:
            parsed = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid decimal value for {field}.") from exc
    else:
        raise ValueError(f"Invalid decimal value for {field}.")
    if not parsed.is_finite():
        raise ValueError(f"{field} must be finite.")
    return parsed


def _parse_money(value: object, *, field: str) -> Decimal:
    raw = _parse_decimal(value, field=field)
    amount = to_decimal_money(raw)
    if amount != raw:
        raise ValueError(f"{field} must have at most 2 decimal places.")
    return amount


def _parse_factor(value: object, *, field: str) -> Decimal:
    raw = _parse_decimal(value, field=field)
    factor = raw.quantize(_FACTOR_QUANTUM, rounding=ROUND_HALF_UP)
    if factor != raw:
        raise ValueError(f"{field} must have at most 6 decimal places.")
    return factor


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be blank.")
    return cleaned


def _normalize_optional_barcode(value: str | None) -> str | None:
    if value is None:
        return None
    return normalize_barcode_value(value)


# --------------------------------------------------------------------------- #
# Categories
# --------------------------------------------------------------------------- #
class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_required(value)


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return _strip_required(value) if value is not None else None


# --------------------------------------------------------------------------- #
# Units
# --------------------------------------------------------------------------- #
class UnitCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=16)
    unit_kind: UnitKind
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name", "symbol")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        return _strip_required(value)


class UnitUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    symbol: str | None = Field(default=None, min_length=1, max_length=16)
    unit_kind: UnitKind | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name", "symbol")
    @classmethod
    def _clean_text(cls, value: str | None) -> str | None:
        return _strip_required(value) if value is not None else None


# --------------------------------------------------------------------------- #
# Products
# --------------------------------------------------------------------------- #
class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID
    base_unit_id: uuid.UUID
    cost_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    base_selling_price: Decimal = Field(ge=0)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_required(value)

    @field_validator("cost_price", "base_selling_price", mode="before")
    @classmethod
    def _clean_money(cls, value: object, info: object) -> Decimal:
        field = getattr(info, "field_name", "amount")
        return _parse_money(value, field=field)


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    category_id: uuid.UUID | None = None
    cost_price: Decimal | None = Field(default=None, ge=0)
    base_selling_price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return _strip_required(value) if value is not None else None

    @field_validator("cost_price", "base_selling_price", mode="before")
    @classmethod
    def _clean_money(cls, value: object, info: object) -> Decimal | None:
        if value is None:
            return None
        field = getattr(info, "field_name", "amount")
        return _parse_money(value, field=field)


# --------------------------------------------------------------------------- #
# Product unit conversions
# --------------------------------------------------------------------------- #
class UnitConversionCreateRequest(BaseModel):
    unit_id: uuid.UUID
    factor_to_base: Decimal = Field(gt=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    is_default_sale_unit: bool = False
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("factor_to_base", mode="before")
    @classmethod
    def _clean_factor(cls, value: object) -> Decimal:
        return _parse_factor(value, field="factor_to_base")

    @field_validator("selling_price", mode="before")
    @classmethod
    def _clean_price(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return _parse_money(value, field="selling_price")


class UnitConversionUpdateRequest(BaseModel):
    factor_to_base: Decimal | None = Field(default=None, gt=0)
    selling_price: Decimal | None = Field(default=None, ge=0)
    is_default_sale_unit: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("factor_to_base", mode="before")
    @classmethod
    def _clean_factor(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return _parse_factor(value, field="factor_to_base")

    @field_validator("selling_price", mode="before")
    @classmethod
    def _clean_price(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return _parse_money(value, field="selling_price")


# --------------------------------------------------------------------------- #
# Product barcodes
# --------------------------------------------------------------------------- #
class BarcodeAssignRequest(BaseModel):
    barcode_value: str | None = Field(default=None, max_length=64)
    barcode_type: BarcodeType = BarcodeType.INTERNAL_CODE128
    unit_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("barcode_value")
    @classmethod
    def _clean_barcode(cls, value: str | None) -> str | None:
        return _normalize_optional_barcode(value)


class BarcodeUpdateRequest(BaseModel):
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)


# --------------------------------------------------------------------------- #
# Responses
# --------------------------------------------------------------------------- #
class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CategoryRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    is_active: bool


class UnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    symbol: str
    unit_kind: UnitKind
    created_at: datetime
    updated_at: datetime


class UnitRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    symbol: str
    unit_kind: UnitKind


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    category_id: uuid.UUID
    category: CategoryRef
    base_unit_id: uuid.UUID
    base_unit: UnitRef
    cost_price: Decimal
    base_selling_price: Decimal
    image_url: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UnitConversionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    unit_id: uuid.UUID
    unit: UnitRef
    factor_to_base: Decimal
    selling_price: Decimal | None = None
    is_default_sale_unit: bool
    created_at: datetime
    updated_at: datetime


class BarcodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    barcode_value: str
    barcode_type: BarcodeType
    unit_id: uuid.UUID | None
    unit: UnitRef | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductDetailResponse(ProductResponse):
    unit_conversions: list[UnitConversionResponse]
    barcodes: list[BarcodeResponse]


class BarcodeResolutionResponse(BaseModel):
    barcode_id: uuid.UUID
    barcode_value: str
    barcode_type: BarcodeType
    product: ProductResponse
    unit: UnitRef
    factor_to_base: Decimal
    is_default_sale_unit: bool
