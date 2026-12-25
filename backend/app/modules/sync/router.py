"""Offline sync routes: offline sale submission, status tracking and owner conflict resolution."""

import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import (
    AuthContext,
    require_any_permission,
    require_owner,
    require_permission,
    verify_reauth_token,
)
from app.modules.identity.models import PermissionCode
from app.modules.sync import service
from app.modules.sync.schemas import (
    OfflineSaleSubmitRequest,
    SyncOperationListResponse,
    SyncOperationResponse,
    SyncResolveRequest,
    SyncStatus,
    SyncSubmitResponse,
)

router = APIRouter()

_sync_access = require_any_permission(
    PermissionCode.PROCESS_POS_SALES,
    PermissionCode.VIEW_DASHBOARD_REPORTS,
)


@router.post(
    "/sync/sales",
    response_model=SyncSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Sync"],
    summary="Submit a queued offline sale using a client transaction + idempotency key",
    description=(
        "Offline sales must carry a globally unique `client_transaction_id` and idempotency "
        "key (`Idempotency-Key` header or body field). Repeated submissions of the same "
        "transaction return the original result and never create duplicate sales. The server "
        "revalidates catalogue, prices, stock policy and payment allocations at sync time; "
        "price/total/stock differences are stored as a `conflict` for owner resolution rather "
        "than silently altering historical cashier input. Cash allocations are locally "
        "confirmed; electronic allocations remain `pending` until trusted confirmation."
    ),
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "SYNC_CONFLICT or IDEMPOTENCY_CONFLICT",
        }
    },
)
def submit_offline_sale_endpoint(
    payload: OfflineSaleSubmitRequest,
    auth: AuthContext = Depends(require_permission(PermissionCode.PROCESS_POS_SALES)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> SyncSubmitResponse:
    return service.submit_offline_sale(
        db,
        actor_id=auth.user.id,
        payload=payload,
        idempotency_key=idempotency_key,
        settings=settings,
        can_apply_discount=auth.is_owner or auth.has_permission(PermissionCode.APPLY_DISCOUNT),
    )


@router.get(
    "/sync/operations",
    response_model=SyncOperationListResponse,
    tags=["Sync"],
    summary="List offline sync operations and their states (pending/synced/conflict/failed)",
)
def list_sync_operations_endpoint(
    status_filter: SyncStatus | None = Query(default=None, alias="status"),
    device_id: str | None = Query(default=None, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(_sync_access),
    db: Session = Depends(get_db),
) -> SyncOperationListResponse:
    return service.list_operations(
        db,
        actor_id=auth.user.id,
        is_owner=auth.is_owner,
        status_filter=status_filter,
        device_id=device_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/sync/operations/{operation_id}",
    response_model=SyncOperationResponse,
    tags=["Sync"],
    summary="Get a sync operation result or conflict detail",
)
def get_sync_operation_endpoint(
    operation_id: uuid.UUID,
    auth: AuthContext = Depends(_sync_access),
    db: Session = Depends(get_db),
) -> SyncOperationResponse:
    operation = service.get_operation_or_404(db, operation_id)
    if not auth.is_owner and operation.employee_id != auth.user.id:
        raise AppError(
            ErrorCode.PERMISSION_DENIED,
            "You can only access your own sync operations.",
            status.HTTP_403_FORBIDDEN,
        )
    return SyncOperationResponse.model_validate(operation)


@router.post(
    "/sync/operations/{operation_id}/resolve",
    response_model=SyncSubmitResponse,
    tags=["Sync"],
    summary="Owner resolution of an offline sync conflict (approve with server values or reject)",
    description=(
        "Owners approve or reject a conflict. Requires `X-Reauth-Token` from "
        "`POST /api/v1/auth/reauthenticate`. Approval revalidates the sale against current "
        "server prices and stock, records the sale under the original idempotency key, and "
        "requires `override_stock=true` to intentionally allow negative stock where the "
        "business chooses that controlled policy. Rejection leaves the sale unrecorded and "
        "marks the operation `failed`. Both actions are audited with reason."
    ),
)
def resolve_sync_conflict_endpoint(
    operation_id: uuid.UUID,
    payload: SyncResolveRequest,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_reauth_token: str | None = Header(default=None, alias="X-Reauth-Token"),
) -> SyncSubmitResponse:
    verify_reauth_token(x_reauth_token, auth=auth, settings=settings)
    return service.resolve_conflict(
        db,
        actor_id=auth.user.id,
        operation_id=operation_id,
        payload=payload,
        settings=settings,
    )
