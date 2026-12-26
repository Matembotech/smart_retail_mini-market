"""POS / Sales ORM models: sales, immutable sale item snapshots and corrections."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SaleStatus(StrEnum):
    DRAFT = "draft"
    COMPLETED = "completed"
    VOIDED = "voided"
    REFUNDED = "refunded"


class SaleSource(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class CorrectionType(StrEnum):
    VOID = "void"
    REFUND = "refund"


class Sale(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'completed', 'voided', 'refunded')",
            name="valid_status",
        ),
        CheckConstraint("source IN ('online', 'offline')", name="valid_source"),
        CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
        CheckConstraint("discount_total >= 0", name="discount_non_negative"),
        CheckConstraint("grand_total >= 0", name="grand_total_non_negative"),
        Index("ix_sales_employee_id", "employee_id"),
        Index("ix_sales_status", "status"),
        Index("ix_sales_completed_at", "completed_at"),
    )

    sale_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="draft")
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="online")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    discount_total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default="0"
    )
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    employee = relationship("User")
    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
        order_by="SaleItem.created_at",
    )
    corrections: Mapped[list["SaleCorrection"]] = relationship(
        back_populates="sale",
        order_by="SaleCorrection.created_at",
    )
    payments = relationship("Payment", back_populates="sale", order_by="Payment.created_at")


class SaleItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Sale line with transaction-time product, unit, conversion, price and cost snapshots."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("factor_to_base > 0", name="factor_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        CheckConstraint("cost_price_snapshot >= 0", name="cost_non_negative"),
        CheckConstraint("line_total >= 0", name="line_total_non_negative"),
        Index("ix_sale_items_sale_id", "sale_id"),
        Index("ix_sale_items_product_id", "product_id"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("units.id", ondelete="RESTRICT"),
        nullable=False,
    )
    unit_symbol_snapshot: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    factor_to_base: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    sale: Mapped[Sale] = relationship(back_populates="items")
    product = relationship("Product")

    @property
    def product_image_url(self) -> str | None:
        product = self.__dict__.get("product")
        if product is None:
            return None
        return getattr(product, "image_url", None)
    product = relationship("Product")
    unit = relationship("Unit")


class SaleCorrection(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "sale_corrections"
    __table_args__ = (
        CheckConstraint("correction_type IN ('void', 'refund')", name="valid_type"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        Index("ix_sale_corrections_sale_id", "sale_id"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sales.id", ondelete="RESTRICT"),
        nullable=False,
    )
    correction_type: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    restock: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sale: Mapped[Sale] = relationship(back_populates="corrections")
