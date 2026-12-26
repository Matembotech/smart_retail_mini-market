"""Notification routes: delivery outbox, status tracking and retry."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.db.session import get_db
from app.modules.identity.dependencies import AuthContext, get_auth_context, require_owner
from app.modules.notifications import service
from app.modules.notifications.models import NotificationChannel, NotificationStatus
from app.modules.notifications.schemas import (
    NotificationListResponse,
    NotificationProcessResponse,
    NotificationResponse,
)

router = APIRouter()


@router.get(
    "/notifications",
    response_model=NotificationListResponse,
    tags=["Notifications"],
    summary="List notifications and email outbox entries",
    description=(
        "Owners see all notifications; employees see only notifications addressed to them. "
        "Each record tracks delivery channel, attempts, status and last error."
    ),
)
def list_notifications_endpoint(
    status_filter: NotificationStatus | None = Query(default=None, alias="status"),
    channel: NotificationChannel | None = Query(default=None),
    report_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    return service.list_notifications(
        db,
        actor_id=auth.user.id,
        is_owner=auth.is_owner,
        status_filter=status_filter,
        channel=channel,
        report_id=report_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/notifications/read-all",
    tags=["Notifications"],
    summary="Mark all visible notifications as read",
)
def mark_all_notifications_read_endpoint(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    updated = service.mark_all_notifications_read(
        db, actor_id=auth.user.id, is_owner=auth.is_owner
    )
    return {"message": "Notifications marked as read.", "updated": updated}


@router.post(
    "/notifications/{notification_id}/read",
    response_model=NotificationResponse,
    tags=["Notifications"],
    summary="Mark a single notification as read",
)
def mark_notification_read_endpoint(
    notification_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    notification = service.mark_notification_read(
        db,
        actor_id=auth.user.id,
        is_owner=auth.is_owner,
        notification_id=notification_id,
    )
    return NotificationResponse.model_validate(notification)


@router.get(
    "/notifications/{notification_id}",
    response_model=NotificationResponse,
    tags=["Notifications"],
    summary="Get a notification delivery record",
)
def get_notification_endpoint(
    notification_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    notification = service.get_notification_or_404(db, notification_id)
    if not auth.is_owner and notification.recipient_user_id != auth.user.id:
        raise AppError(
            ErrorCode.PERMISSION_DENIED,
            "You can only view your own notifications.",
            status.HTTP_403_FORBIDDEN,
        )
    return NotificationResponse.model_validate(notification)


@router.post(
    "/notifications/{notification_id}/retry",
    response_model=NotificationResponse,
    tags=["Notifications"],
    summary="Retry a pending or failed notification delivery (owner only)",
)
def retry_notification_endpoint(
    notification_id: uuid.UUID,
    auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NotificationResponse:
    notification = service.retry_notification(
        db, actor_id=auth.user.id, notification_id=notification_id, settings=settings
    )
    return NotificationResponse.model_validate(notification)


@router.post(
    "/notifications/process-due",
    response_model=NotificationProcessResponse,
    tags=["Notifications"],
    summary="Process due notifications now (owner-only manual worker trigger)",
)
def process_due_notifications_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    _auth: AuthContext = Depends(require_owner),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NotificationProcessResponse:
    result = service.process_due_notifications(db, settings=settings, limit=limit)
    return NotificationProcessResponse(
        **result,
        message="Due notification deliveries processed.",
    )
