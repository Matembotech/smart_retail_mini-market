"""Purchasing routes: suppliers, purchases and goods receiving (SDD Stage 4)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_permission,
)
from app.modules.identity.models import PermissionCode
from app.modules.purchasing import service
from app.modules.purchasing.schemas import (
    PurchaseCreateRequest,
    PurchaseListResponse,
    PurchaseReceiveRequest,
    PurchaseResponse,
    PurchaseStatus,
    SupplierCreateRequest,
    SupplierResponse,
    SupplierUpdateRequest,
)

router = APIRouter()

_manage_purchasing = require_permission(PermissionCode.RECEIVE_PURCHASES)
_view_purchasing = require_any_permission(
    PermissionCode.RECEIVE_PURCHASES,
    PermissionCode.VIEW_INVENTORY,
    PermissionCode.VIEW_DASHBOARD_REPORTS,
)


@router.get(
    "/suppliers",
    response_model=list[SupplierResponse],
    tags=["Purchasing"],
    summary="List suppliers",
)
def list_suppliers_endpoint(
    include_inactive: bool = Query(default=False),
    _auth: AuthContext = Depends(_view_purchasing),
    db: Session = Depends(get_db),
) -> list[SupplierResponse]:
    return [
        SupplierResponse.model_validate(supplier)
        for supplier in service.list_suppliers(db, include_inactive=include_inactive)
    ]


@router.post(
    "/suppliers",
    response_model=SupplierResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Purchasing"],
    summary="Create a supplier",
)
def create_supplier_endpoint(
    payload: SupplierCreateRequest,
    auth: AuthContext = Depends(_manage_purchasing),
    db: Session = Depends(get_db),
) -> SupplierResponse:
    supplier = service.create_supplier(db, actor_id=auth.user.id, payload=payload)
    return SupplierResponse.model_validate(supplier)


@router.patch(
    "/suppliers/{supplier_id}",
    response_model=SupplierResponse,
    tags=["Purchasing"],
    summary="Update or deactivate a supplier",
)
def update_supplier_endpoint(
    supplier_id: uuid.UUID,
    payload: SupplierUpdateRequest,
    auth: AuthContext = Depends(_manage_purchasing),
    db: Session = Depends(get_db),
) -> SupplierResponse:
    supplier = service.update_supplier(
        db, actor_id=auth.user.id, supplier_id=supplier_id, payload=payload
    )
    return SupplierResponse.model_validate(supplier)


@router.get(
    "/purchases",
    response_model=PurchaseListResponse,
    tags=["Purchasing"],
    summary="List purchase orders",
)
def list_purchases_endpoint(
    status_filter: PurchaseStatus | None = Query(default=None, alias="status"),
    supplier_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_view_purchasing),
    db: Session = Depends(get_db),
) -> PurchaseListResponse:
    return service.list_purchases(
        db,
        status_filter=status_filter,
        supplier_id=supplier_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/purchases",
    response_model=PurchaseResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Purchasing"],
    summary="Record a supplier purchase order",
)
def create_purchase_endpoint(
    payload: PurchaseCreateRequest,
    auth: AuthContext = Depends(_manage_purchasing),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    purchase = service.create_purchase(db, actor_id=auth.user.id, payload=payload)
    return service.purchase_response(purchase)


@router.get(
    "/purchases/{purchase_id}",
    response_model=PurchaseResponse,
    tags=["Purchasing"],
    summary="Get a purchase order with items and goods receipts",
)
def get_purchase_endpoint(
    purchase_id: uuid.UUID,
    _auth: AuthContext = Depends(_view_purchasing),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    return service.get_purchase(db, purchase_id)


@router.post(
    "/purchases/{purchase_id}/receive",
    response_model=PurchaseResponse,
    tags=["Purchasing"],
    summary="Record goods receiving (converted to base units and added to stock)",
    description=(
        "Received quantities are converted into each product's base inventory unit and "
        "increase stock through an append-only `receipt` movement. Supports partial "
        "receiving; product cost is updated using a weighted average."
    ),
)
def receive_purchase_endpoint(
    purchase_id: uuid.UUID,
    payload: PurchaseReceiveRequest,
    auth: AuthContext = Depends(_manage_purchasing),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PurchaseResponse:
    return service.receive_purchase(
        db,
        actor_id=auth.user.id,
        purchase_id=purchase_id,
        payload=payload,
        settings=settings,
    )


@router.post(
    "/purchases/{purchase_id}/cancel",
    response_model=PurchaseResponse,
    tags=["Purchasing"],
    summary="Cancel a draft purchase order",
)
def cancel_purchase_endpoint(
    purchase_id: uuid.UUID,
    auth: AuthContext = Depends(_manage_purchasing),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    purchase = service.cancel_purchase(db, actor_id=auth.user.id, purchase_id=purchase_id)
    return service.purchase_response(purchase)
