"""Notification delivery business logic: DB-backed outbox, optional SMTP, retries."""

import smtplib
import uuid
from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.core.time import utc_now
from app.modules.audit.service import record_audit_event
from app.modules.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationStatus,
)
from app.modules.notifications.schemas import NotificationListResponse, NotificationResponse


def _send_smtp_email(
    settings: Settings,
    *,
    recipient: str,
    subject: str,
    body: str,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> None:
    if not settings.smtp_host:
        raise RuntimeError("SMTP_HOST is not configured for smtp email delivery mode.")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(body)
    for filename, content, media_type in attachments or []:
        maintype, _, subtype = media_type.partition("/")
        message.add_attachment(
            content,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=filename,
        )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as client:
        if settings.smtp_use_tls:
            client.starttls()
        if settings.smtp_username and settings.smtp_password:
            # Gmail shows App Passwords grouped as "abcd efgh ijkl mnop"; strip spaces.
            password = settings.smtp_password
            if (settings.smtp_host or "").lower() == "smtp.gmail.com":
                password = password.replace(" ", "")
            client.login(settings.smtp_username, password)
        client.send_message(message)


def create_notification(
    db: Session,
    *,
    channel: NotificationChannel,
    kind: str,
    subject: str,
    body: str,
    recipient_user_id: uuid.UUID | None = None,
    recipient_email: str | None = None,
    report_id: uuid.UUID | None = None,
    max_attempts: int = 5,
) -> Notification:
    notification = Notification(
        channel=channel.value,
        kind=kind,
        recipient_user_id=recipient_user_id,
        recipient_email=recipient_email,
        subject=subject,
        body=body,
        status=NotificationStatus.PENDING.value,
        attempts=0,
        max_attempts=max_attempts,
        report_id=report_id,
    )
    db.add(notification)
    db.flush()
    return notification


def notify_user_in_app(
    db: Session,
    *,
    recipient_user_id: uuid.UUID,
    kind: str,
    subject: str,
    body: str,
) -> Notification:
    """Create an immediately delivered in-app notification for a specific user."""
    now = utc_now()
    notification = Notification(
        channel=NotificationChannel.IN_APP.value,
        kind=kind,
        recipient_user_id=recipient_user_id,
        recipient_email=None,
        subject=subject[:255],
        body=body,
        status=NotificationStatus.SENT.value,
        attempts=1,
        max_attempts=1,
        sent_at=now,
    )
    db.add(notification)
    db.flush()
    return notification


def mark_notification_read(
    db: Session,
    *,
    actor_id: uuid.UUID,
    is_owner: bool,
    notification_id: uuid.UUID,
) -> Notification:
    """Mark a single notification as read by its recipient (or owner)."""
    notification = get_notification_or_404(db, notification_id)
    if not is_owner and notification.recipient_user_id != actor_id:
        raise AppError(
            ErrorCode.PERMISSION_DENIED,
            "You can only update your own notifications.",
            status.HTTP_403_FORBIDDEN,
        )
    if notification.read_at is None:
        notification.read_at = utc_now()
        db.commit()
        db.refresh(notification)
    return notification


def create_low_stock_alert(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    product_name: str,
    current_qty: str,
    reorder_level: str,
) -> Notification:
    """Create an in-app low-stock alert notification for the business owner."""
    notification = Notification(
        channel=NotificationChannel.IN_APP.value,
        kind="inventory.low_stock",
        recipient_user_id=actor_id,
        recipient_email=None,
        subject="Low stock alert",
        body=(
            f"Product '{product_name}' is below reorder level: "
            f"on hand {current_qty}, reorder at {reorder_level}."
        ),
        status=NotificationStatus.SENT.value,
        attempts=1,
        max_attempts=1,
        sent_at=utc_now(),
    )
    db.add(notification)
    db.flush()
    return notification


def create_sync_conflict_alert(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    client_transaction_id: str,
    conflict_reason: str,
) -> Notification:
    """Create an in-app sync conflict alert notification for the business owner."""
    notification = Notification(
        channel=NotificationChannel.IN_APP.value,
        kind="sync.conflict",
        recipient_user_id=actor_id,
        recipient_email=None,
        subject="Sync conflict detected",
        body=(
            f"Offline sale '{client_transaction_id}' could not be synced: "
            f"{conflict_reason}. Please resolve in the sync queue."
        ),
        status=NotificationStatus.SENT.value,
        attempts=1,
        max_attempts=1,
        sent_at=utc_now(),
    )
    db.add(notification)
    db.flush()
    return notification


def mark_all_notifications_read(
    db: Session,
    *,
    actor_id: uuid.UUID,
    is_owner: bool,
) -> int:
    """Mark all unread notifications visible to the caller as read."""
    now = utc_now()
    stmt = select(Notification).where(Notification.read_at.is_(None))
    if not is_owner:
        stmt = stmt.where(Notification.recipient_user_id == actor_id)
    rows = list(db.scalars(stmt).all())
    for row in rows:
        row.read_at = now
    if rows:
        db.commit()
    return len(rows)


def _report_pdf_attachments(
    db: Session, notification: Notification
) -> list[tuple[str, bytes, str]]:
    if notification.kind != "monthly_report" or notification.report_id is None:
        return []
    from app.modules.reporting.models import Report  # local import avoids a module cycle

    report = db.get(Report, notification.report_id)
    if report is None or report.status != "completed" or not report.file_reference:
        return []
    path = Path(report.file_reference)
    if path.suffix.lower() != ".pdf" or not path.is_file():
        return []
    return [(path.name, path.read_bytes(), "application/pdf")]


def _deliver(db: Session, notification: Notification, settings: Settings) -> Notification:
    if notification.status == NotificationStatus.SENT.value:
        return notification
    if notification.attempts >= notification.max_attempts:
        notification.status = NotificationStatus.FAILED.value
        notification.next_attempt_at = None
        db.flush()
        return notification

    notification.attempts += 1
    try:
        if notification.channel == NotificationChannel.EMAIL.value:
            if not notification.recipient_email:
                raise RuntimeError("Notification has no recipient email address.")
            if settings.email_delivery_mode == "smtp":
                attachments = _report_pdf_attachments(db, notification)
                _send_smtp_email(
                    settings,
                    recipient=notification.recipient_email,
                    subject=notification.subject,
                    body=notification.body,
                    attachments=attachments,
                )
                notification.delivery_details = {
                    "mode": "smtp",
                    "host": settings.smtp_host,
                    "from_email": settings.smtp_from_email,
                    "attachments": [name for name, _content, _media_type in attachments],
                }
            else:
                # Self-contained outbox mode: no external provider is required.
                notification.delivery_details = {
                    "mode": "outbox",
                    "note": (
                        "Captured in the local delivery outbox. Configure EMAIL_DELIVERY_MODE=smtp "
                        "and SMTP_* settings for external email delivery."
                    ),
                    "recipient_email": notification.recipient_email,
                }
        else:
            notification.delivery_details = {"mode": "in_app", "delivered_to_dashboard": True}
        notification.status = NotificationStatus.SENT.value
        notification.sent_at = utc_now()
        notification.last_error = None
        notification.next_attempt_at = None
    except Exception as exc:  # noqa: BLE001 - delivery errors are recorded and retried
        notification.last_error = str(exc)[:2000]
        if notification.attempts >= notification.max_attempts:
            notification.status = NotificationStatus.FAILED.value
            notification.next_attempt_at = None
        else:
            notification.status = NotificationStatus.PENDING.value
            backoff_seconds = min(60 * (2 ** (notification.attempts - 1)), 3600)
            notification.next_attempt_at = utc_now() + timedelta(seconds=backoff_seconds)
    db.flush()
    return notification


def deliver_notification(
    db: Session, notification: Notification, settings: Settings
) -> Notification:
    return _deliver(db, notification, settings)


def deliver_report_notifications(
    db: Session, *, report_id: uuid.UUID, settings: Settings
) -> list[Notification]:
    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.report_id == report_id)
            .order_by(Notification.created_at.asc())
        ).all()
    )
    for notification in rows:
        _deliver(db, notification, settings)
    db.flush()
    return rows


def get_notification_or_404(db: Session, notification_id: uuid.UUID) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None:
        raise AppError(ErrorCode.NOT_FOUND, "Notification not found.", status.HTTP_404_NOT_FOUND)
    return notification


def list_notifications(
    db: Session,
    *,
    actor_id: uuid.UUID,
    is_owner: bool,
    status_filter: NotificationStatus | None = None,
    channel: NotificationChannel | None = None,
    report_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> NotificationListResponse:
    stmt = select(Notification)
    if not is_owner:
        stmt = stmt.where(Notification.recipient_user_id == actor_id)
    if status_filter is not None:
        stmt = stmt.where(Notification.status == status_filter.value)
    if channel is not None:
        stmt = stmt.where(Notification.channel == channel.value)
    if report_id is not None:
        stmt = stmt.where(Notification.report_id == report_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    unread_stmt = select(func.count()).select_from(Notification).where(
        Notification.read_at.is_(None)
    )
    if not is_owner:
        unread_stmt = unread_stmt.where(Notification.recipient_user_id == actor_id)
    unread_count = db.scalar(unread_stmt) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(row) for row in rows],
        total=int(total),
        unread_count=int(unread_count),
        limit=limit,
        offset=offset,
    )


def retry_notification(
    db: Session,
    *,
    actor_id: uuid.UUID,
    notification_id: uuid.UUID,
    settings: Settings,
) -> Notification:
    notification = get_notification_or_404(db, notification_id)
    if notification.status == NotificationStatus.SENT.value:
        return notification
    if notification.attempts >= notification.max_attempts:
        notification.max_attempts = notification.attempts + 1
    notification.next_attempt_at = None
    _deliver(db, notification, settings)
    record_audit_event(
        db,
        action="notification.retry_requested",
        entity_type="notification",
        entity_id=notification.id,
        actor_id=actor_id,
        after_data={
            "status": notification.status,
            "attempts": notification.attempts,
            "last_error": notification.last_error,
        },
    )
    db.commit()
    db.refresh(notification)
    return notification


def process_due_notifications(
    db: Session, *, settings: Settings, limit: int = 50
) -> dict[str, int]:
    now = utc_now()
    stmt = (
        select(Notification)
        .where(
            Notification.status.in_(
                [NotificationStatus.PENDING.value, NotificationStatus.FAILED.value]
            ),
            Notification.attempts < Notification.max_attempts,
            or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= now),
        )
        .order_by(Notification.created_at.asc())
        .limit(limit)
    )
    rows = list(db.scalars(stmt).all())
    sent = pending = failed = 0
    for notification in rows:
        _deliver(db, notification, settings)
        if notification.status == NotificationStatus.SENT.value:
            sent += 1
        elif notification.status == NotificationStatus.FAILED.value:
            failed += 1
        else:
            pending += 1
    db.commit()
    return {
        "processed": len(rows),
        "sent": sent,
        "pending": pending,
        "failed": failed,
    }
