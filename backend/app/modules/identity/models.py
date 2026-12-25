"""Identity & Access ORM models (SDD §4.1–4.3, §9.3, BR-001–BR-003).

Two business user types only:
- owner: full business administration and POS access.
- employee: only individual permissions explicitly granted by the owner.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(StrEnum):
    OWNER = "owner"
    EMPLOYEE = "employee"


class PermissionCode(StrEnum):
    """Individual employee capabilities configurable by the owner (SDD §4.2, v2.2 §3).

    Note: employee/permission management is strictly owner-only and never grantable.
    """

    VIEW_DASHBOARD_REPORTS = "view_dashboard_reports"
    MANAGE_PRODUCTS_PRICES = "manage_products_prices"
    PROCESS_POS_SALES = "process_pos_sales"
    RECEIVE_PURCHASES = "receive_purchases"
    ADJUST_STOCK = "adjust_stock"
    VIEW_RECORD_EXPENSES = "view_record_expenses"
    VOID_REFUND_SALE = "void_refund_sale"
    VIEW_PRODUCTS = "view_products"
    VIEW_INVENTORY = "view_inventory"
    APPLY_DISCOUNT = "apply_discount"


ALL_PERMISSION_CODES: tuple[str, ...] = tuple(code.value for code in PermissionCode)


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'employee')", name="valid_role"),
        CheckConstraint(
            "email IS NOT NULL OR phone IS NOT NULL OR username IS NOT NULL",
            name="identifier_required",
        ),
    )

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temporary_password_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    permissions: Mapped[list["EmployeePermission"]] = relationship(
        back_populates="user",
        foreign_keys="EmployeePermission.user_id",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list["RefreshSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def is_owner(self) -> bool:
        return self.role == UserRole.OWNER

    @property
    def account_status(self) -> str:
        return "active" if self.is_active else "disabled"


class EmployeePermission(Base):
    __tablename__ = "employee_permissions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped[User] = relationship(back_populates="permissions", foreign_keys=[user_id])


class RefreshSession(Base, UUIDPrimaryKeyMixin):
    """Stores hashed refresh tokens for rotation and immediate session revocation."""

    __tablename__ = "refresh_sessions"
    __table_args__ = (
        Index("ix_refresh_sessions_user_active", "user_id", "revoked_at"),
        Index("ix_refresh_sessions_expires_at", "expires_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    device_info: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("refresh_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped[User] = relationship(back_populates="sessions")
