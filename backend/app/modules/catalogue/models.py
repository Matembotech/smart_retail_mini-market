"""Catalogue ORM models (SDD §8, §9.3, Stage 3).

Entities:
- categories: product classification.
- units: piece, carton, kg, litre, etc.
- products: product master record with base unit and pricing.
- product_unit_conversions: per-product conversion factors to the base unit.
- product_barcodes: barcode-to-product/optional-unit identifiers.
"""

import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UnitKind(StrEnum):
    """High-level classification of a unit of measure."""

    PIECE = "piece"
    PACK = "pack"
    WEIGHT = "weight"
    VOLUME = "volume"
    LENGTH = "length"
    OTHER = "other"


class BarcodeType(StrEnum):
    """Supported barcode symbology identifiers (SDD §8.1)."""

    INTERNAL_CODE128 = "internal_code128"
    EAN13 = "ean13"
    UPC = "upc"
    OTHER = "other"


class Category(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class Unit(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "units"
    __table_args__ = (
        CheckConstraint(
            "unit_kind IN ('piece', 'pack', 'weight', 'volume', 'length', 'other')",
            name="valid_unit_kind",
        ),
    )

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    unit_kind: Mapped[str] = mapped_column(String(32), nullable=False)


class Product(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("cost_price >= 0", name="cost_price_non_negative"),
        CheckConstraint("base_selling_price >= 0", name="base_selling_price_non_negative"),
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_base_unit_id", "base_unit_id"),
        Index("ix_products_name", "name"),
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("units.id", ondelete="RESTRICT"),
        nullable=False,
    )
    cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    base_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    image_public_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    category: Mapped[Category] = relationship()
    base_unit: Mapped[Unit] = relationship(foreign_keys=[base_unit_id])
    unit_conversions: Mapped[list["ProductUnitConversion"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductUnitConversion.created_at",
    )
    barcodes: Mapped[list["ProductBarcode"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductBarcode.created_at",
    )


class ProductUnitConversion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """How many base units one transaction unit represents (SDD §8.2, Appendix A)."""

    __tablename__ = "product_unit_conversions"
    __table_args__ = (
        CheckConstraint("factor_to_base > 0", name="factor_positive"),
        UniqueConstraint(
            "product_id",
            "unit_id",
            name="uq_product_unit_conversions_product_unit",
        ),
        Index(
            "uq_product_unit_conversions_one_default_per_product",
            "product_id",
            unique=True,
            postgresql_where=text("is_default_sale_unit"),
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("units.id", ondelete="RESTRICT"),
        nullable=False,
    )
    factor_to_base: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_default_sale_unit: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )

    product: Mapped[Product] = relationship(back_populates="unit_conversions")
    unit: Mapped[Unit] = relationship()


class ProductBarcode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Barcode-to-product/optional-pack-unit mapping (SDD §8.1)."""

    __tablename__ = "product_barcodes"
    __table_args__ = (
        CheckConstraint(
            "barcode_type IN ('internal_code128', 'ean13', 'upc', 'other')",
            name="valid_barcode_type",
        ),
        Index("ix_product_barcodes_product_id", "product_id"),
        Index("ix_product_barcodes_unit_id", "unit_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    barcode_value: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    barcode_type: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    product: Mapped[Product] = relationship(back_populates="barcodes")
    unit: Mapped[Unit | None] = relationship()
