"""Pydantic schemas for suppliers, purchase orders and goods receiving."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.parsing import parse_money, parse_quantity


class PurchaseStatus(StrEnum):
    DRAFT = "draft"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be blank.")
    return cleaned


class SupplierCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Kilimanjaro Distributors",
                "contact_name": "Asha Mwinyi",
                "phone": "+255712345678",
                "email": "orders@example.com",
            }
        }
    )

    name: str = Field(min_length=2, max_length=150)
    contact_name: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Supplier name must not be blank.")
        return cleaned


class SupplierUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    contact_name: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        return _clean_text(value)


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PurchaseItemCreateRequest(BaseModel):
    product_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    quantity: Decimal = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)

    @field_validator("quantity", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="quantity")

    @field_validator("unit_cost", mode="before")
    @classmethod
    def _clean_cost(cls, value: object) -> Decimal:
        return parse_money(value, field="unit_cost")


class PurchaseCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "supplier_id": "00000000-0000-0000-0000-000000000000",
                "notes": "Weekly restock",
                "items": [
                    {
                        "product_id": "00000000-0000-0000-0000-000000000000",
                        "unit_id": "00000000-0000-0000-0000-000000000000",
                        "quantity": "2",
                        "unit_cost": "12000.00",
                    }
                ],
            }
        }
    )

    supplier_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=2000)
    items: list[PurchaseItemCreateRequest] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=255)


class PurchaseReceiveItemRequest(BaseModel):
    purchase_item_id: uuid.UUID
    quantity_received: Decimal = Field(gt=0)

    @field_validator("quantity_received", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="quantity_received")


class PurchaseReceiveRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "items": [
                    {
                        "purchase_item_id": "00000000-0000-0000-0000-000000000000",
                        "quantity_received": "2",
                    }
                ],
                "note": "Delivered in full",
            }
        }
    )

    items: list[PurchaseReceiveItemRequest] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("items")
    @classmethod
    def _unique_items(
        cls, value: list[PurchaseReceiveItemRequest]
    ) -> list[PurchaseReceiveItemRequest]:
        ids = [item.purchase_item_id for item in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Each purchase item may appear only once per receipt.")
        return value


class PurchaseItemResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    unit_id: uuid.UUID
    unit_symbol: str
    quantity: Decimal
    factor_to_base: Decimal
    unit_cost: Decimal
    received_quantity: Decimal
    remaining_quantity: Decimal
    line_total: Decimal


class PurchaseReceiptItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    purchase_item_id: uuid.UUID
    quantity: Decimal
    base_quantity: Decimal
    unit_cost: Decimal


class PurchaseReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    purchase_id: uuid.UUID
    received_by_user_id: uuid.UUID | None
    note: str | None
    created_at: datetime
    items: list[PurchaseReceiptItemResponse]


class PurchaseResponse(BaseModel):
    id: uuid.UUID
    purchase_number: str
    supplier_id: uuid.UUID
    supplier_name: str
    status: PurchaseStatus
    notes: str | None
    total_cost: Decimal
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    items: list[PurchaseItemResponse]
    receipts: list[PurchaseReceiptResponse] = Field(default_factory=list)


class PurchaseListResponse(BaseModel):
    items: list[PurchaseResponse]
    total: int
    limit: int
    offset: int
