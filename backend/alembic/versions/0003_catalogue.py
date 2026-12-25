"""Create catalogue tables: categories, units, products, conversions, barcodes.

Revision ID: 0003_catalogue
Revises: 0002_identity_and_audit
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_catalogue"
down_revision: str | None = "0002_identity_and_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_categories_name")),
    )

    op.create_table(
        "units",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=16), nullable=False),
        sa.Column("unit_kind", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "unit_kind IN ('piece', 'pack', 'weight', 'volume', 'length', 'other')",
            name=op.f("ck_units_valid_unit_kind"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_units")),
        sa.UniqueConstraint("name", name=op.f("uq_units_name")),
        sa.UniqueConstraint("symbol", name=op.f("uq_units_symbol")),
    )

    # Seed common retail units (SDD §8.2: piece, carton, box, bag, kg, litre, etc.).
    op.execute(
        sa.text(
            """
            INSERT INTO units (name, symbol, unit_kind) VALUES
                ('Piece', 'pc', 'piece'),
                ('Carton', 'ctn', 'pack'),
                ('Box', 'box', 'pack'),
                ('Bag', 'bag', 'pack'),
                ('Kilogram', 'kg', 'weight'),
                ('Gram', 'g', 'weight'),
                ('Litre', 'L', 'volume'),
                ('Millilitre', 'mL', 'volume')
            """
        )
    )

    op.create_table(
        "products",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("base_unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "cost_price", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False
        ),
        sa.Column("base_selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("cost_price >= 0", name=op.f("ck_products_cost_price_non_negative")),
        sa.CheckConstraint(
            "base_selling_price >= 0",
            name=op.f("ck_products_base_selling_price_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["base_unit_id"],
            ["units.id"],
            name=op.f("fk_products_base_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_products_category_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(op.f("ix_products_base_unit_id"), "products", ["base_unit_id"])
    op.create_index(op.f("ix_products_category_id"), "products", ["category_id"])
    op.create_index(op.f("ix_products_name"), "products", ["name"])

    op.create_table(
        "product_unit_conversions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("factor_to_base", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("is_default_sale_unit", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "factor_to_base > 0",
            name=op.f("ck_product_unit_conversions_factor_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_unit_conversions_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
            name=op.f("fk_product_unit_conversions_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_unit_conversions")),
        sa.UniqueConstraint(
            "product_id",
            "unit_id",
            name=op.f("uq_product_unit_conversions_product_unit"),
        ),
    )
    op.create_index(
        "uq_product_unit_conversions_one_default_per_product",
        "product_unit_conversions",
        ["product_id"],
        unique=True,
        postgresql_where=sa.text("is_default_sale_unit"),
    )

    op.create_table(
        "product_barcodes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("barcode_value", sa.String(length=64), nullable=False),
        sa.Column("barcode_type", sa.String(length=32), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "barcode_type IN ('internal_code128', 'ean13', 'upc', 'other')",
            name=op.f("ck_product_barcodes_valid_barcode_type"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_barcodes_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
            name=op.f("fk_product_barcodes_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_barcodes")),
    )
    op.create_index(
        op.f("ix_product_barcodes_barcode_value"),
        "product_barcodes",
        ["barcode_value"],
        unique=True,
    )
    op.create_index(op.f("ix_product_barcodes_product_id"), "product_barcodes", ["product_id"])
    op.create_index(op.f("ix_product_barcodes_unit_id"), "product_barcodes", ["unit_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_product_barcodes_unit_id"), table_name="product_barcodes")
    op.drop_index(op.f("ix_product_barcodes_product_id"), table_name="product_barcodes")
    op.drop_index(op.f("ix_product_barcodes_barcode_value"), table_name="product_barcodes")
    op.drop_table("product_barcodes")

    op.drop_index(
        "uq_product_unit_conversions_one_default_per_product",
        table_name="product_unit_conversions",
    )
    op.drop_table("product_unit_conversions")

    op.drop_index(op.f("ix_products_name"), table_name="products")
    op.drop_index(op.f("ix_products_category_id"), table_name="products")
    op.drop_index(op.f("ix_products_base_unit_id"), table_name="products")
    op.drop_table("products")

    op.drop_table("units")
    op.drop_table("categories")
