"""Pydantic schemas for inventory balances, movements and adjustments."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.parsing import parse_quantity
from app.modules.catalogue.schemas import ProductResponse, UnitRef
from app.modules.inventory.models import MovementType


class InventoryBalanceResponse(BaseModel):
    product_id: uuid.UUID
    product: ProductResponse
    on_hand_base_qty: Decimal
    reorder_level: Decimal
    is_low_stock: bool
    updated_at: datetime | None = None


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    movement_type: MovementType
    base_quantity_delta: Decimal
    balance_after: Decimal
    source_type: str
    source_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    reason: str | None
    created_at: datetime


class StockAdjustmentResponse(BaseModel):
    balance: InventoryBalanceResponse
    movement: StockMovementResponse | None = None


class StockAdjustmentRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "product_id": "00000000-0000-0000-0000-000000000000",
                "quantity_delta": "12",
                "reason": "Stock count correction after physical count",
            }
        }
    )

    product_id: uuid.UUID
    quantity_delta: Decimal | None = None
    new_quantity: Decimal | None = None
    reorder_level: Decimal | None = Field(default=None, ge=0)
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("quantity_delta", "new_quantity", "reorder_level", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal | None:
        if value is None:
            return None
        return parse_quantity(value, field="quantity")

    @model_validator(mode="after")
    def _require_change(self) -> "StockAdjustmentRequest":
        if self.quantity_delta is None and self.new_quantity is None and self.reorder_level is None:
            raise ValueError("Provide quantity_delta, new_quantity or reorder_level.")
        if self.quantity_delta is not None and self.new_quantity is not None:
            raise ValueError("Provide either quantity_delta or new_quantity, not both.")
        if self.quantity_delta is not None and self.quantity_delta == 0:
            raise ValueError("quantity_delta must not be zero.")
        if self.new_quantity is not None and self.new_quantity < 0:
            raise ValueError("new_quantity must be zero or greater.")
        return self


class ReorderLevelUpdateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"reorder_level": "10", "reason": "Raise reorder threshold"}}
    )

    reorder_level: Decimal = Field(ge=0)
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("reorder_level", mode="before")
    @classmethod
    def _clean_quantity(cls, value: object) -> Decimal:
        return parse_quantity(value, field="reorder_level")


class InventoryListResponse(BaseModel):
    items: list[InventoryBalanceResponse]
    total: int
    limit: int
    offset: int


__all__ = [
    "InventoryBalanceResponse",
    "InventoryListResponse",
    "MovementType",
    "ReorderLevelUpdateRequest",
    "StockAdjustmentRequest",
    "StockAdjustmentResponse",
    "StockMovementResponse",
    "UnitRef",
]
