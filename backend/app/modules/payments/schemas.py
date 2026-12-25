"""Pydantic schemas for payment attempts, provider confirmation and reconciliation."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.parsing import parse_money
from app.modules.payments.models import PaymentMethod, PaymentStatus


class PaymentAttemptRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "method": "cash",
                "amount": "15500.00",
                "amount_tendered": "20000.00",
            }
        }
    )

    method: PaymentMethod
    amount: Decimal | None = Field(default=None, gt=0)
    amount_tendered: Decimal | None = Field(default=None, ge=0)
    provider_reference: str | None = Field(default=None, max_length=128)

    @field_validator("amount", "amount_tendered", mode="before")
    @classmethod
    def _clean_money(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="amount")

    @model_validator(mode="after")
    def _validate_method_fields(self) -> "PaymentAttemptRequest":
        if self.method == PaymentMethod.CASH and self.amount_tendered is None:
            raise ValueError("amount_tendered is required for cash payments.")
        if self.method != PaymentMethod.CASH and self.amount_tendered is not None:
            raise ValueError("amount_tendered is only valid for cash payments.")
        return self


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sale_id: uuid.UUID
    method: PaymentMethod
    amount: Decimal
    status: PaymentStatus
    amount_tendered: Decimal | None = None
    change_amount: Decimal | None = None
    provider_reference: str | None = None
    failure_reason: str | None = None
    reconciliation_note: str | None = None
    created_by_user_id: uuid.UUID | None = None
    confirmed_at: datetime | None = None
    failed_at: datetime | None = None
    reversed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaymentAttemptResponse(BaseModel):
    payment: PaymentResponse
    sale_status: str
    amount_due: Decimal
    amount_paid: Decimal
    sale_completed: bool


class ProviderCallbackRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "provider_reference": "MPESA-ABC123",
                "status": "confirmed",
                "amount": "15500.00",
                "reason": "Provider confirmation callback",
            }
        }
    )

    provider_reference: str = Field(min_length=1, max_length=128)
    status: Literal["confirmed", "failed", "expired"]
    amount: Decimal | None = Field(default=None, gt=0)
    reason: str | None = Field(default=None, max_length=500)
    payload: dict[str, Any] | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _clean_money(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_money(value, field="amount")


class ReconcilePaymentRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "confirmed",
                "provider_reference": "MPESA-ABC123",
                "note": "Verified on provider merchant statement",
            }
        }
    )

    status: Literal["confirmed", "failed"]
    provider_reference: str | None = Field(default=None, max_length=128)
    note: str | None = Field(default=None, max_length=1000)
