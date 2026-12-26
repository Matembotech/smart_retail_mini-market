"""Pydantic schemas for notification delivery and outbox tracking."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.modules.notifications.models import NotificationChannel, NotificationStatus


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel: NotificationChannel
    kind: str
    recipient_user_id: uuid.UUID | None
    recipient_email: str | None
    subject: str
    body: str
    status: NotificationStatus
    attempts: int
    max_attempts: int
    last_error: str | None = None
    delivery_details: dict[str, Any] | None = None
    report_id: uuid.UUID | None = None
    next_attempt_at: datetime | None = None
    sent_at: datetime | None = None
    read_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int = 0
    limit: int
    offset: int


class NotificationProcessResponse(BaseModel):
    processed: int
    sent: int
    pending: int
    failed: int
    message: str
