"""Pydantic schemas for expense categories and operating expenses."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.parsing import parse_money


class ExpenseCategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name must not be blank.")
        return cleaned


class ExpenseCategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name must not be blank.")
        return cleaned


class ExpenseCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ExpenseCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "category_id": "00000000-0000-0000-0000-000000000000",
                "amount": "25000.00",
                "description": "Shop electricity token",
                "spent_at": "2026-12-20T10:00:00Z",
            }
        }
    )

    category_id: uuid.UUID
    amount: Decimal = Field(gt=0)
    description: str = Field(min_length=3, max_length=2000)
    spent_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("amount", mode="before")
    @classmethod
    def _clean_amount(cls, value: object) -> Decimal:
        return parse_money(value, field="amount")

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Description must be at least 3 characters.")
        return cleaned


class ExpenseResponse(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    category_name: str | None = None
    amount: Decimal
    description: str
    spent_at: datetime
    recorded_by_user_id: uuid.UUID | None = None
    recorded_by_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ExpenseListResponse(BaseModel):
    items: list[ExpenseResponse]
    total: int
    limit: int
    offset: int


class ExpenseSummaryResponse(BaseModel):
    total_amount: Decimal
    expense_count: int
    period_start: datetime | None = None
    period_end: datetime | None = None
