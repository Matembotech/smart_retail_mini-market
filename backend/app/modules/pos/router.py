"""POS routes: current sale drafts, items, discounts, completion, receipts, corrections."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_permission,
    verify_reauth_token,
)
from app.modules.identity.models import PermissionCode
from app.modules.pos import service
from app.modules.pos.models import CorrectionType, SaleSource, SaleStatus
from app.modules.pos.schemas import (
    ReceiptResponse,
    SaleCorrectionRequest,
    SaleCreateRequest,
    SaleDiscountRequest,
    SaleItemsPatchRequest,
    SaleListResponse,
    SaleResponse,
    SaleVoidResponse,
)

router = APIRouter()

_pos_access = require_any_permission(
    PermissionCode.PROCESS_POS_SALES,
    PermissionCode.VIEW_DASHBOARD_REPORTS,
)


def _ensure_sale_visible(auth: AuthContext, sale) -> None:
    if (
        auth.is_owner
        or auth.has_permission(PermissionCode.VIEW_DASHBOARD_REPORTS)
        or sale.employee_id == auth.user.id
    ):
        return
    raise AppError(
        ErrorCode.PERMISSION_DENIED,
        "You can only access sales you processed.",
        status.HTTP_403_FORBIDDEN,
    )


def _load_visible_sale(auth: AuthContext, sale_id: uuid.UUID, db: Session):
    sale = service.get_sale_or_404(db, sale_id)
    _ensure_sale_visible(auth, sale)
    return sale


@router.get(
    "/sales",
    response_model=SaleListResponse,
    tags=["POS"],
    summary="List sales (employees see their own unless granted dashboard access)",
)
def list_sales_endpoint(
    status_filter: SaleStatus | None = Query(default=None, alias="status"),
    employee_id: uuid.UUID | None = Query(default=None),
    source: SaleSource | None = Query(default=None),
    start_date: str | None = Query(default=None, description="ISO-8601 datetime"),
    end_date: str | None = Query(default=None, description="ISO-8601 datetime"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(_pos_access),
    db: Session = Depends(get_db),
) -> SaleListResponse:
    from datetime import datetime

    parsed_start = datetime.fromisoformat(start_date) if start_date else None
    parsed_end = datetime.fromisoformat(end_date) if end_date else None
    scoped_employee = employee_id
    if not (auth.is_owner or auth.has_permission(PermissionCode.VIEW_DASHBOARD_REPORTS)):
        scoped_employee = auth.user.id
    return service.list_sales(
        db,
        status_filter=status_filter,
        employee_id=scoped_employee,
        source=source,
        start_date=parsed_start,
        end_date=parsed_end,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/sales/drafts",
    response_model=SaleResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["POS"],
    summary="Start a new current sale (draft)",
    description=(
        "Starts the shared Current Sale transaction buffer. Supports an optional "
        "`Idempotency-Key` header so retries do not create duplicate drafts."
    ),
)
def create_sale_draft_endpoint(
    payload: SaleCreateRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> SaleResponse:
    sale = service.create_sale_draft(
        db,
        actor_id=auth.user.id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    return service.sale_response(sale)


@router.get(
    "/sales/{sale_id}",
    response_model=SaleResponse,
    tags=["POS"],
    summary="Get a sale with items and payment attempts",
)
def get_sale_endpoint(
    sale_id: uuid.UUID,
    auth: AuthContext = Depends(_pos_access),
    db: Session = Depends(get_db),
) -> SaleResponse:
    sale = _load_visible_sale(auth, sale_id, db)
    return service.sale_response(sale)


@router.patch(
    "/sales/{sale_id}/items",
    response_model=SaleResponse,
    tags=["POS"],
    summary="Add, update quantity or remove items on the current sale",
    description=(
        "Both barcode scanning (`barcode_value`) and manual selection (`product_id`) "
        "converge on the same sale items. Prices are always resolved from the catalogue; "
        "repeated additions of the same product/unit merge into one line by incrementing "
        "quantity."
    ),
)
def patch_sale_items_endpoint(
    sale_id: uuid.UUID,
    payload: SaleItemsPatchRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
) -> SaleResponse:
    _load_visible_sale(auth, sale_id, db)
    sale = service.patch_sale_items(db, actor_id=auth.user.id, sale_id=sale_id, payload=payload)
    return service.sale_response(sale)


@router.post(
    "/sales/{sale_id}/discount",
    response_model=SaleResponse,
    tags=["POS"],
    summary="Apply or clear a sale discount (requires apply_discount permission)",
)
def apply_sale_discount_endpoint(
    sale_id: uuid.UUID,
    payload: SaleDiscountRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    _discount_auth: AuthContext = Depends(require_permission(PermissionCode.APPLY_DISCOUNT)),
    db: Session = Depends(get_db),
) -> SaleResponse:
    _load_visible_sale(auth, sale_id, db)
    sale = service.apply_sale_discount(db, actor_id=auth.user.id, sale_id=sale_id, payload=payload)
    return service.sale_response(sale)


@router.delete(
    "/sales/{sale_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["POS"],
    summary="Discard an unpaid draft sale",
)
def discard_sale_draft_endpoint(
    sale_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
) -> Response:
    _load_visible_sale(auth, sale_id, db)
    service.discard_sale_draft(db, actor_id=auth.user.id, sale_id=sale_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sales/{sale_id}/complete",
    response_model=SaleResponse,
    tags=["POS"],
    summary="Complete a sale after validated, fully confirmed payment",
    description=(
        "Revalidates product status, prices, permissions, stock and confirmed payment "
        "coverage, then atomically records sale items, stock movements and sale status. "
        "Safe to retry; use the `Idempotency-Key` header."
    ),
)
def complete_sale_endpoint(
    sale_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> SaleResponse:
    _load_visible_sale(auth, sale_id, db)
    sale = service.complete_sale(
        db,
        actor_id=auth.user.id,
        sale_id=sale_id,
        idempotency_key=idempotency_key,
        settings=settings,
    )
    return service.sale_response(sale)


@router.get(
    "/sales/{sale_id}/receipt",
    response_model=ReceiptResponse,
    tags=["POS"],
    summary="Retrieve receipt data for a completed sale",
)
def get_receipt_endpoint(
    sale_id: uuid.UUID,
    auth: AuthContext = Depends(_pos_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReceiptResponse:
    sale = _load_visible_sale(auth, sale_id, db)
    _ensure_sale_visible(auth, sale)
    return service.build_receipt(db, sale_id=sale_id, settings=settings)


@router.post(
    "/sales/{sale_id}/void",
    response_model=SaleVoidResponse,
    tags=["POS"],
    summary="Void a completed sale with compensating stock/payment records (requires re-auth)",
)
def void_sale_endpoint(
    sale_id: uuid.UUID,
    payload: SaleCorrectionRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.VOID_REFUND_SALE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
) -> SaleVoidResponse:
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    _load_visible_sale(auth, sale_id, db)
    sale = service.correct_sale(
        db,
        actor_id=auth.user.id,
        sale_id=sale_id,
        correction_type=CorrectionType.VOID,
        payload=payload,
        settings=settings,
    )
    return SaleVoidResponse(
        message=f"Sale {sale.sale_number} voided.", sale=service.sale_response(sale)
    )


@router.post(
    "/sales/{sale_id}/refund",
    response_model=SaleVoidResponse,
    tags=["POS"],
    summary="Refund a completed sale with compensating stock/payment records (requires re-auth)",
)
def refund_sale_endpoint(
    sale_id: uuid.UUID,
    payload: SaleCorrectionRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.VOID_REFUND_SALE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
) -> SaleVoidResponse:
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    _load_visible_sale(auth, sale_id, db)
    sale = service.correct_sale(
        db,
        actor_id=auth.user.id,
        sale_id=sale_id,
        correction_type=CorrectionType.REFUND,
        payload=payload,
        settings=settings,
    )
    return SaleVoidResponse(
        message=f"Sale {sale.sale_number} refunded.", sale=service.sale_response(sale)
    )
