"""Pydantic schemas for POS current sales, items, discounts, receipts and corrections."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.parsing import parse_decimal, parse_money, parse_quantity
from app.modules.payments.schemas import PaymentResponse
from app.modules.pos.models import CorrectionType, SaleSource, SaleStatus


class SaleCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"note": "Walk-in customer at counter 1"}}
    )

    note: str | None = Field(default=None, max_length=2000)


class SaleItemAddRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"barcode_value": "200123456789", "quantity": "2"}}
    )

    product_id: uuid.UUID | None = None
    barcode_value: str | None = Field(default=None, max_length=64)
    unit_id: uuid.UUID | None = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0)

    @field_validator("quantity", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="quantity")

    @field_validator("barcode_value")
    @classmethod
    def _clean_barcode(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _exactly_one_identifier(self) -> "SaleItemAddRequest":
        if (self.product_id is None) == (self.barcode_value is None):
            raise ValueError("Provide exactly one of product_id or barcode_value.")
        return self


class SaleItemQuantityUpdate(BaseModel):
    item_id: uuid.UUID
    quantity: Decimal = Field(gt=0)

    @field_validator("quantity", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="quantity")


class SaleItemsPatchRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "add": [{"barcode_value": "200123456789", "quantity": "1"}],
                "update": [
                    {
                        "item_id": "00000000-0000-0000-0000-000000000000",
                        "quantity": "2",
                    }
                ],
                "remove": ["00000000-0000-0000-0000-000000000000"],
            }
        }
    )

    add: list[SaleItemAddRequest] = Field(default_factory=list)
    update: list[SaleItemQuantityUpdate] = Field(default_factory=list)
    remove: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_action(self) -> "SaleItemsPatchRequest":
        if not self.add and not self.update and not self.remove:
            raise ValueError("Provide at least one add, update or remove action.")
        return self


class SaleDiscountRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"discount_amount": "100.00", "reason": "Loyalty discount"}}
    )

    discount_amount: Decimal | None = Field(default=None, ge=0)
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("discount_amount", mode="before")
    @classmethod
    def _clean_amount(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="discount_amount")

    @field_validator("discount_percent", mode="before")
    @classmethod
    def _clean_percent(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_decimal(value, field="discount_percent")

    @model_validator(mode="after")
    def _exactly_one_discount(self) -> "SaleDiscountRequest":
        if (self.discount_amount is None) == (self.discount_percent is None):
            raise ValueError("Provide exactly one of discount_amount or discount_percent.")
        return self


class SaleItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_name_snapshot: str
    product_image_url: str | None = None
    unit_id: uuid.UUID
    unit_symbol_snapshot: str
    quantity: Decimal
    factor_to_base: Decimal
    unit_price: Decimal
    cost_price_snapshot: Decimal
    line_total: Decimal


class SaleCorrectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sale_id: uuid.UUID
    correction_type: CorrectionType
    amount: Decimal
    restock: bool
    reason: str
    actor_id: uuid.UUID | None
    created_at: datetime


class SaleResponse(BaseModel):
    id: uuid.UUID
    sale_number: str
    employee_id: uuid.UUID
    employee_name: str | None = None
    status: SaleStatus
    source: SaleSource
    subtotal: Decimal
    discount_total: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    amount_due: Decimal
    note: str | None = None
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    voided_at: datetime | None = None
    refunded_at: datetime | None = None
    items: list[SaleItemResponse]
    payments: list[PaymentResponse] = Field(default_factory=list)
    corrections: list[SaleCorrectionResponse] = Field(default_factory=list)


class SaleListResponse(BaseModel):
    items: list[SaleResponse]
    total: int
    limit: int
    offset: int


class ReceiptResponse(BaseModel):
    business_name: str
    receipt_number: str
    sale_id: uuid.UUID
    sale_number: str
    status: SaleStatus
    issued_at: datetime | None
    cashier_id: uuid.UUID
    cashier_name: str | None
    currency: str
    items: list[SaleItemResponse]
    subtotal: Decimal
    discount_total: Decimal
    grand_total: Decimal
    payments: list[PaymentResponse]
    corrections: list[SaleCorrectionResponse] = Field(default_factory=list)
    receipt_data: dict[str, Any] = Field(default_factory=dict)


class SaleCorrectionRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"reason": "Wrong item scanned", "restock": True}}
    )

    reason: str = Field(min_length=3, max_length=500)
    restock: bool = True

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("A correction reason is required.")
        return cleaned


class SaleVoidResponse(BaseModel):
    message: str
    sale: SaleResponse
