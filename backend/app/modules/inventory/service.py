"""Inventory business logic: balances, movements, adjustments and low-stock detection."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.money import to_decimal_quantity
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.catalogue.models import Product
from app.modules.catalogue.schemas import ProductResponse
from app.modules.inventory.models import InventoryBalance, MovementType, StockMovement
from app.modules.inventory.schemas import (
    InventoryBalanceResponse,
    ReorderLevelUpdateRequest,
    StockAdjustmentRequest,
    StockMovementResponse,
)

_ZERO = Decimal("0.0000")


def _q(value: Decimal) -> Decimal:
    return to_decimal_quantity(value)


def ensure_balance(
    db: Session,
    product_id: uuid.UUID,
    *,
    default_reorder_level: Decimal | None = None,
) -> InventoryBalance:
    balance = db.scalar(
        select(InventoryBalance)
        .options(selectinload(InventoryBalance.product))
        .where(InventoryBalance.product_id == product_id)
    )
    if balance is not None:
        return balance
    balance = InventoryBalance(
        product_id=product_id,
        on_hand_base_qty=_ZERO,
        reorder_level=_q(default_reorder_level or _ZERO),
    )
    db.add(balance)
    db.flush()
    return balance


def _get_product_or_404(db: Session, product_id: uuid.UUID) -> Product:
    product = db.scalar(
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.base_unit),
        )
        .where(Product.id == product_id)
    )
    if product is None:
        raise AppError(
            ErrorCode.PRODUCT_NOT_FOUND,
            "Product not found.",
            status.HTTP_404_NOT_FOUND,
        )
    return product


def is_low_stock(balance: InventoryBalance) -> bool:
    reorder = Decimal(getattr(balance, "reorder_level", _ZERO) or _ZERO)
    on_hand = Decimal(getattr(balance, "on_hand_base_qty", _ZERO) or _ZERO)
    return reorder > 0 and on_hand <= reorder


def inventory_response(balance: InventoryBalance, product: Product) -> InventoryBalanceResponse:
    return InventoryBalanceResponse(
        product_id=product.id,
        product=ProductResponse.model_validate(product),
        on_hand_base_qty=balance.on_hand_base_qty,
        reorder_level=balance.reorder_level,
        is_low_stock=is_low_stock(balance),
        updated_at=balance.updated_at,
    )


def get_inventory(
    db: Session,
    product_id: uuid.UUID,
    *,
    default_reorder_level: Decimal | None = None,
) -> InventoryBalanceResponse:
    product = _get_product_or_404(db, product_id)
    balance = db.scalar(select(InventoryBalance).where(InventoryBalance.product_id == product_id))
    if balance is None:
        balance = InventoryBalance(
            product_id=product.id,
            on_hand_base_qty=_ZERO,
            reorder_level=_q(default_reorder_level or _ZERO),
        )
    return inventory_response(balance, product)


def list_inventory(
    db: Session,
    *,
    search: str | None = None,
    low_stock_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[InventoryBalance], int]:
    stmt = (
        select(InventoryBalance)
        .join(Product, Product.id == InventoryBalance.product_id)
        .options(
            selectinload(InventoryBalance.product).selectinload(Product.category),
            selectinload(InventoryBalance.product).selectinload(Product.base_unit),
        )
    )
    if search and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Product.name.ilike(f"%{escaped}%", escape="\\"))
    if low_stock_only:
        stmt = stmt.where(
            InventoryBalance.reorder_level > 0,
            InventoryBalance.on_hand_base_qty <= InventoryBalance.reorder_level,
        )
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Product.name.asc(), Product.id.asc()).limit(limit).offset(offset)
        ).all()
    )
    return rows, int(total)


def list_low_stock(db: Session, *, limit: int = 50) -> list[InventoryBalance]:
    rows, _ = list_inventory(db, low_stock_only=True, limit=limit)
    return rows


def list_movements(
    db: Session,
    *,
    product_id: uuid.UUID | None = None,
    movement_type: MovementType | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[StockMovement]:
    stmt = select(StockMovement)
    if product_id is not None:
        stmt = stmt.where(StockMovement.product_id == product_id)
    if movement_type is not None:
        stmt = stmt.where(StockMovement.movement_type == movement_type.value)
    if start_at is not None:
        stmt = stmt.where(StockMovement.created_at >= start_at)
    if end_at is not None:
        stmt = stmt.where(StockMovement.created_at <= end_at)
    stmt = stmt.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    return list(db.scalars(stmt.limit(limit).offset(offset)).all())


def apply_stock_movement(
    db: Session,
    *,
    product_id: uuid.UUID,
    base_quantity_delta: Decimal,
    movement_type: MovementType,
    source_type: str,
    source_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    reason: str | None = None,
    allow_negative: bool = False,
    default_reorder_level: Decimal | None = None,
) -> StockMovement:
    """Apply a stock delta and append an immutable movement row (caller commits)."""
    delta = _q(base_quantity_delta)
    if delta == 0:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Stock movement quantity must not be zero.",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    _get_product_or_404(db, product_id)
    balance = ensure_balance(db, product_id, default_reorder_level=default_reorder_level)
    current = Decimal(balance.on_hand_base_qty)
    new_quantity = _q(current + delta)
    if new_quantity < 0 and not allow_negative:
        raise AppError(
            ErrorCode.INSUFFICIENT_STOCK,
            "Insufficient stock for this operation.",
            status.HTTP_409_CONFLICT,
            details={
                "product_id": str(product_id),
                "available": str(current),
                "required": str(-delta),
            },
        )
    balance.on_hand_base_qty = new_quantity
    movement = StockMovement(
        product_id=product_id,
        movement_type=movement_type.value,
        base_quantity_delta=delta,
        balance_after=new_quantity,
        source_type=source_type,
        source_id=source_id,
        actor_id=actor_id,
        reason=reason,
    )
    db.add(movement)
    db.flush()
    return movement


def adjust_stock(
    db: Session,
    *,
    actor_id: uuid.UUID,
    payload: StockAdjustmentRequest,
    settings: Settings,
) -> tuple[StockMovement | None, InventoryBalanceResponse]:
    product = _get_product_or_404(db, payload.product_id)
    default_level = Decimal(settings.low_stock_default_threshold)
    balance = ensure_balance(db, product.id, default_reorder_level=default_level)
    before_qty = Decimal(balance.on_hand_base_qty)
    before_level = Decimal(balance.reorder_level)

    if payload.reorder_level is not None:
        balance.reorder_level = _q(payload.reorder_level)

    if payload.new_quantity is not None:
        delta = _q(payload.new_quantity - before_qty)
    else:
        delta = _q(payload.quantity_delta or _ZERO)

    if delta == 0:
        # Only a reorder-level change was requested.
        movement = None
    else:
        movement = apply_stock_movement(
            db,
            product_id=product.id,
            base_quantity_delta=delta,
            movement_type=MovementType.ADJUSTMENT,
            source_type="manual_adjustment",
            source_id=None,
            actor_id=actor_id,
            reason=payload.reason,
            allow_negative=settings.allow_negative_stock,
            default_reorder_level=default_level,
        )

    record_audit_event(
        db,
        action="inventory.adjusted",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        before_data={
            "on_hand_base_qty": str(before_qty),
            "reorder_level": str(before_level),
        },
        after_data={
            "on_hand_base_qty": str(balance.on_hand_base_qty),
            "reorder_level": str(balance.reorder_level),
            "delta": str(delta),
            "movement_id": str(movement.id) if movement is not None else None,
        },
        reason=payload.reason,
    )
    db.commit()
    if movement is not None:
        db.refresh(movement)
    db.refresh(balance)
    return movement, inventory_response(balance, product)


def update_reorder_level(
    db: Session,
    *,
    actor_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: ReorderLevelUpdateRequest,
) -> tuple[InventoryBalance, Product]:
    product = _get_product_or_404(db, product_id)
    balance = ensure_balance(db, product.id)
    before = Decimal(balance.reorder_level)
    balance.reorder_level = _q(payload.reorder_level)
    record_audit_event(
        db,
        action="inventory.reorder_level_updated",
        entity_type="product",
        entity_id=product.id,
        actor_id=actor_id,
        before_data={"reorder_level": str(before)},
        after_data={"reorder_level": str(balance.reorder_level)},
        reason=payload.reason,
    )
    db.commit()
    db.refresh(balance)
    return balance, product


def movement_response(movement: StockMovement) -> StockMovementResponse:
    return StockMovementResponse.model_validate(movement)


def stock_value_summary(db: Session) -> dict[str, Any]:
    """Return inventory quantity/value aggregates used by dashboards/reports."""
    rows = db.execute(
        select(
            func.count(InventoryBalance.id),
            func.coalesce(func.sum(InventoryBalance.on_hand_base_qty), 0),
        )
    ).one()
    value = db.scalar(
        select(func.coalesce(func.sum(InventoryBalance.on_hand_base_qty * Product.cost_price), 0))
        .select_from(InventoryBalance)
        .join(Product, Product.id == InventoryBalance.product_id)
    )
    return {
        "product_count": int(rows[0] or 0),
        "total_base_quantity": str(to_decimal_quantity(rows[1] or 0)),
        "total_stock_value": str(value or 0),
        "calculated_at": utc_now().isoformat(),
    }
