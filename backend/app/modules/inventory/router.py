"""Inventory routes: balances, movements, low-stock, adjustments (SDD §12, Stage 4)."""

import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_permission,
    verify_reauth_token,
)
from app.modules.identity.models import PermissionCode
from app.modules.inventory import service
from app.modules.inventory.models import MovementType
from app.modules.inventory.schemas import (
    InventoryBalanceResponse,
    InventoryListResponse,
    ReorderLevelUpdateRequest,
    StockAdjustmentRequest,
    StockAdjustmentResponse,
    StockMovementResponse,
)

router = APIRouter()

_view_inventory = require_any_permission(
    PermissionCode.VIEW_INVENTORY,
    PermissionCode.ADJUST_STOCK,
    PermissionCode.RECEIVE_PURCHASES,
    PermissionCode.PROCESS_POS_SALES,
    PermissionCode.VIEW_DASHBOARD_REPORTS,
)


@router.get(
    "/inventory",
    response_model=InventoryListResponse,
    tags=["Inventory"],
    summary="List stock balances",
)
def list_inventory_endpoint(
    search: str | None = Query(default=None, max_length=150),
    low_stock_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_view_inventory),
    db: Session = Depends(get_db),
) -> InventoryListResponse:
    rows, total = service.list_inventory(
        db, search=search, low_stock_only=low_stock_only, limit=limit, offset=offset
    )
    items = [service.inventory_response(balance, balance.product) for balance in rows]
    return InventoryListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/inventory/low-stock",
    response_model=list[InventoryBalanceResponse],
    tags=["Inventory"],
    summary="List low-stock products",
)
def low_stock_endpoint(
    limit: int = Query(default=100, ge=1, le=500),
    _auth: AuthContext = Depends(_view_inventory),
    db: Session = Depends(get_db),
) -> list[InventoryBalanceResponse]:
    rows = service.list_low_stock(db, limit=limit)
    return [service.inventory_response(row, row.product) for row in rows]


@router.get(
    "/inventory/movements",
    response_model=list[StockMovementResponse],
    tags=["Inventory"],
    summary="List append-only stock movement history",
)
def list_movements_endpoint(
    product_id: uuid.UUID | None = Query(default=None),
    movement_type: MovementType | None = Query(default=None),
    start_at: datetime | None = Query(default=None),
    end_at: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_view_inventory),
    db: Session = Depends(get_db),
) -> list[StockMovementResponse]:
    movements = service.list_movements(
        db,
        product_id=product_id,
        movement_type=movement_type,
        start_at=start_at,
        end_at=end_at,
        limit=limit,
        offset=offset,
    )
    return [service.movement_response(movement) for movement in movements]


@router.get(
    "/inventory/{product_id}",
    response_model=InventoryBalanceResponse,
    tags=["Inventory"],
    summary="Get stock balance for a product",
)
def get_inventory_endpoint(
    product_id: uuid.UUID,
    _auth: AuthContext = Depends(_view_inventory),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InventoryBalanceResponse:
    return service.get_inventory(
        db,
        product_id,
        default_reorder_level=Decimal(settings.low_stock_default_threshold),
    )


@router.post(
    "/inventory/adjust",
    response_model=StockAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Inventory"],
    summary="Adjust stock balance or reorder level (requires re-authentication)",
    description=(
        "Records an audited stock adjustment and append-only movement. Requires the "
        "`adjust_stock` permission (owners always pass) and a valid `X-Reauth-Token` "
        "header from `POST /api/v1/auth/reauthenticate`."
    ),
)
def adjust_stock_endpoint(
    payload: StockAdjustmentRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.ADJUST_STOCK)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
) -> StockAdjustmentResponse:
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    movement, balance = service.adjust_stock(
        db, actor_id=auth.user.id, payload=payload, settings=settings
    )
    return StockAdjustmentResponse(
        balance=balance,
        movement=service.movement_response(movement) if movement is not None else None,
    )


@router.patch(
    "/inventory/{product_id}/reorder-level",
    response_model=InventoryBalanceResponse,
    tags=["Inventory"],
    summary="Set a product's low-stock reorder level",
)
def update_reorder_level_endpoint(
    product_id: uuid.UUID,
    payload: ReorderLevelUpdateRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.ADJUST_STOCK)),
    db: Session = Depends(get_db),
) -> InventoryBalanceResponse:
    balance, product = service.update_reorder_level(
        db, actor_id=auth.user.id, product_id=product_id, payload=payload
    )
    return service.inventory_response(balance, product)
