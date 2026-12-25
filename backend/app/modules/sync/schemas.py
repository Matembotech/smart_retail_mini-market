"""Pydantic schemas for offline sale synchronisation and conflict resolution."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.parsing import parse_money, parse_quantity
from app.modules.payments.models import PaymentMethod
from app.modules.pos.schemas import SaleResponse


class SyncStatus(StrEnum):
    PENDING = "pending"
    SYNCED = "synced"
    CONFLICT = "conflict"
    FAILED = "failed"


class OfflinePaymentInput(BaseModel):
    method: PaymentMethod
    amount: Decimal = Field(gt=0)
    amount_tendered: Decimal | None = Field(default=None, ge=0)
    provider_reference: str | None = Field(default=None, max_length=128)

    @field_validator("amount", "amount_tendered", mode="before")
    @classmethod
    def _clean_money(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="amount")

    @model_validator(mode="after")
    def _validate_cash(self) -> "OfflinePaymentInput":
        if (
            self.method == PaymentMethod.CASH
            and self.amount_tendered is not None
            and self.amount_tendered < self.amount
        ):
            raise ValueError("Cash amount_tendered must be at least the payment amount.")
        if self.method != PaymentMethod.CASH and self.amount_tendered is not None:
            raise ValueError("amount_tendered is only valid for cash payments.")
        return self


class OfflineSaleItemInput(BaseModel):
    product_id: uuid.UUID | None = None
    barcode_value: str | None = Field(default=None, max_length=64)
    unit_id: uuid.UUID | None = None
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0)

    @field_validator("quantity", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="quantity")

    @field_validator("unit_price", mode="before")
    @classmethod
    def _clean_price(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="unit_price")

    @model_validator(mode="after")
    def _exactly_one_identifier(self) -> "OfflineSaleItemInput":
        if (self.product_id is None) == (self.barcode_value is None):
            raise ValueError("Provide exactly one of product_id or barcode_value.")
        return self


class OfflineSaleSubmitRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "client_transaction_id": "device-01-20261220-0001",
                "device_id": "tablet-01",
                "idempotency_key": "device-01-20261220-0001",
                "items": [{"product_id": "00000000-0000-0000-0000-000000000000", "quantity": "1"}],
                "discount_amount": "0.00",
                "payments": [{"method": "cash", "amount": "2000.00", "amount_tendered": "2000.00"}],
            }
        }
    )

    client_transaction_id: str = Field(min_length=3, max_length=128)
    device_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)
    items: list[OfflineSaleItemInput] = Field(min_length=1)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    payments: list[OfflinePaymentInput] = Field(min_length=1)
    client_grand_total: Decimal | None = Field(default=None, ge=0)
    client_created_at: datetime | None = None
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("discount_amount", "client_grand_total", mode="before")
    @classmethod
    def _clean_money(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="amount")


class SyncOperationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_transaction_id: str
    idempotency_key: str
    device_id: str | None
    employee_id: uuid.UUID | None
    status: SyncStatus
    request_payload: dict | None = None
    result_payload: dict | None = None
    conflict_reason: str | None = None
    error_code: str | None = None
    attempts: int
    sale_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime
    synced_at: datetime | None = None


class SyncSubmitResponse(BaseModel):
    message: str
    replayed: bool = False
    operation: SyncOperationResponse
    sale: SaleResponse | None = None


class SyncOperationListResponse(BaseModel):
    items: list[SyncOperationResponse]
    total: int
    limit: int
    offset: int


class SyncResolveRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "action": "approve",
                "reason": "Prices verified with cashier; record using current prices",
                "override_stock": False,
            }
        }
    )

    action: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=500)
    override_stock: bool = False
