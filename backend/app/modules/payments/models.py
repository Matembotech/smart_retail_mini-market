"""Payments ORM model: cash/electronic attempts, provider references and reconciliation."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PaymentMethod(StrEnum):
    CASH = "cash"
    MPESA = "mpesa"
    MIXX_BY_YAS = "mixx_by_yas"
    AIRTEL_MONEY = "airtel_money"
    HALO_PESA = "halo_pesa"
    BANK_CARD = "bank_card"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    EXPIRED = "expired"
    REVERSED = "reversed"


_PAYMENT_METHODS_SQL = ", ".join(f"'{method.value}'" for method in PaymentMethod)
_PAYMENT_STATUSES_SQL = ", ".join(f"'{item.value}'" for item in PaymentStatus)


class Payment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(f"method IN ({_PAYMENT_METHODS_SQL})", name="valid_method"),
        CheckConstraint(f"status IN ({_PAYMENT_STATUSES_SQL})", name="valid_status"),
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_payments_sale_id", "sale_id"),
        Index("ix_payments_status", "status"),
        Index("ix_payments_provider_reference", "provider_reference"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sales.id", ondelete="RESTRICT"),
        nullable=False,
    )
    method: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    amount_tendered: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    change_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reconciliation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sale = relationship("Sale", back_populates="payments")
