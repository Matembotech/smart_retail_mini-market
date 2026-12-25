"""Reporting ORM model: persisted monthly reports with delivery status tracking."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ReportStatus(StrEnum):
    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class ReportDeliveryStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    NO_EMAIL_ADDRESS = "no_email_address"
    NOT_REQUESTED = "not_requested"


class Report(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("period_month BETWEEN 1 AND 12", name="valid_period_month"),
        CheckConstraint("period_year BETWEEN 2000 AND 2100", name="valid_period_year"),
        CheckConstraint(
            "status IN ('pending', 'generating', 'completed', 'failed')",
            name="valid_status",
        ),
        CheckConstraint(
            "delivery_status IN ('pending', 'sent', 'failed', 'no_email_address', 'not_requested')",
            name="valid_delivery_status",
        ),
        UniqueConstraint("period_year", "period_month", name="uq_reports_period"),
        Index("ix_reports_status", "status"),
        Index("ix_reports_period", "period_year", "period_month"),
    )

    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    content: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    file_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    generation_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default="pending"
    )
    send_email: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    last_delivery_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    notifications = relationship(
        "Notification",
        back_populates="report",
        order_by="Notification.created_at",
    )
