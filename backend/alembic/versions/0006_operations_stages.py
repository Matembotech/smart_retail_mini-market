"""Create inventory, purchasing, POS, payments, sync, finance, reporting and notifications tables.

Also adds per-transaction-unit selling_price support on product_unit_conversions.
Additive only; preserves all existing Stage 1–3 and v2.2 data.

Revision ID: 0006_operations_stages
Revises: 0005_temp_credential_expiry
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_operations_stages"
down_revision: str | None = "0005_temp_credential_expiry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_column() -> sa.Column:
    return sa.Column(
        "id",
        postgresql.UUID(as_uuid=True),
        server_default=sa.text("gen_random_uuid()"),
        nullable=False,
    )


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    # Per-transaction-unit explicit selling price (packs may differ from base multiplication).
    op.add_column(
        "product_unit_conversions",
        sa.Column("selling_price", sa.Numeric(precision=12, scale=2), nullable=True),
    )

    # ------------------------------------------------------------------ #
    # Stage 4: Inventory & Purchasing
    # ------------------------------------------------------------------ #
    op.create_table(
        "suppliers",
        _id_column(),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("contact_name", sa.String(length=150), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suppliers")),
        sa.UniqueConstraint("name", name=op.f("uq_suppliers_name")),
    )
    op.create_index(op.f("ix_suppliers_name"), "suppliers", ["name"])

    op.create_table(
        "inventory_balances",
        _id_column(),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "on_hand_base_qty",
            sa.Numeric(precision=18, scale=4),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "reorder_level", sa.Numeric(precision=18, scale=4), server_default="0", nullable=False
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_inventory_balances_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_balances")),
        sa.UniqueConstraint("product_id", name=op.f("uq_inventory_balances_product_id")),
    )
    op.create_index(op.f("ix_inventory_balances_product_id"), "inventory_balances", ["product_id"])

    op.create_table(
        "stock_movements",
        _id_column(),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("base_quantity_delta", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("balance_after", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_stock_movements_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_stock_movements_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_movements")),
    )
    op.create_index(op.f("ix_stock_movements_product_id"), "stock_movements", ["product_id"])
    op.create_index(
        op.f("ix_stock_movements_source"), "stock_movements", ["source_type", "source_id"]
    )
    op.create_index(op.f("ix_stock_movements_created_at"), "stock_movements", ["created_at"])

    op.create_table(
        "purchases",
        _id_column(),
        sa.Column("purchase_number", sa.String(length=40), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "total_cost", sa.Numeric(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'partially_received', 'received', 'cancelled')",
            name=op.f("ck_purchases_valid_status"),
        ),
        sa.CheckConstraint("total_cost >= 0", name=op.f("ck_purchases_total_cost_non_negative")),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_purchases_supplier_id_suppliers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchases_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
        sa.UniqueConstraint("purchase_number", name=op.f("uq_purchases_purchase_number")),
    )
    op.create_index(op.f("ix_purchases_supplier_id"), "purchases", ["supplier_id"])
    op.create_index(op.f("ix_purchases_status"), "purchases", ["status"])

    op.create_table(
        "purchase_items",
        _id_column(),
        sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("factor_to_base", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "received_quantity",
            sa.Numeric(precision=18, scale=4),
            server_default="0",
            nullable=False,
        ),
        *_timestamps(),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_purchase_items_quantity_positive")),
        sa.CheckConstraint("factor_to_base > 0", name=op.f("ck_purchase_items_factor_positive")),
        sa.CheckConstraint("unit_cost >= 0", name=op.f("ck_purchase_items_unit_cost_non_negative")),
        sa.CheckConstraint(
            "received_quantity >= 0 AND received_quantity <= quantity",
            name=op.f("ck_purchase_items_received_quantity_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchases.id"],
            name=op.f("fk_purchase_items_purchase_id_purchases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_purchase_items_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
            name=op.f("fk_purchase_items_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_items")),
    )
    op.create_index(op.f("ix_purchase_items_purchase_id"), "purchase_items", ["purchase_id"])
    op.create_index(op.f("ix_purchase_items_product_id"), "purchase_items", ["product_id"])

    op.create_table(
        "purchase_receipts",
        _id_column(),
        sa.Column("purchase_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("received_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["purchase_id"],
            ["purchases.id"],
            name=op.f("fk_purchase_receipts_purchase_id_purchases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["received_by_user_id"],
            ["users.id"],
            name=op.f("fk_purchase_receipts_received_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_receipts")),
    )
    op.create_index(op.f("ix_purchase_receipts_purchase_id"), "purchase_receipts", ["purchase_id"])

    op.create_table(
        "purchase_receipt_items",
        _id_column(),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("base_quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "quantity > 0", name=op.f("ck_purchase_receipt_items_quantity_positive")
        ),
        sa.CheckConstraint(
            "base_quantity > 0",
            name=op.f("ck_purchase_receipt_items_base_quantity_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["purchase_receipts.id"],
            name=op.f("fk_purchase_receipt_items_receipt_id_purchase_receipts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_item_id"],
            ["purchase_items.id"],
            name=op.f("fk_purchase_receipt_items_purchase_item_id_purchase_items"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_receipt_items")),
    )
    op.create_index(
        op.f("ix_purchase_receipt_items_receipt_id"),
        "purchase_receipt_items",
        ["receipt_id"],
    )
    op.create_index(
        op.f("ix_purchase_receipt_items_purchase_item_id"),
        "purchase_receipt_items",
        ["purchase_item_id"],
    )

    # ------------------------------------------------------------------ #
    # Stage 5: POS / Sales
    # ------------------------------------------------------------------ #
    op.create_table(
        "sales",
        _id_column(),
        sa.Column("sale_number", sa.String(length=40), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("source", sa.String(length=16), server_default="online", nullable=False),
        sa.Column(
            "subtotal", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False
        ),
        sa.Column(
            "discount_total",
            sa.Numeric(precision=12, scale=2),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "grand_total", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'completed', 'voided', 'refunded')",
            name=op.f("ck_sales_valid_status"),
        ),
        sa.CheckConstraint("source IN ('online', 'offline')", name=op.f("ck_sales_valid_source")),
        sa.CheckConstraint("subtotal >= 0", name=op.f("ck_sales_subtotal_non_negative")),
        sa.CheckConstraint("discount_total >= 0", name=op.f("ck_sales_discount_non_negative")),
        sa.CheckConstraint("grand_total >= 0", name=op.f("ck_sales_grand_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["employee_id"],
            ["users.id"],
            name=op.f("fk_sales_employee_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales")),
        sa.UniqueConstraint("sale_number", name=op.f("uq_sales_sale_number")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_sales_idempotency_key")),
    )
    op.create_index(op.f("ix_sales_employee_id"), "sales", ["employee_id"])
    op.create_index(op.f("ix_sales_status"), "sales", ["status"])
    op.create_index(op.f("ix_sales_completed_at"), "sales", ["completed_at"])

    op.create_table(
        "sale_items",
        _id_column(),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=150), nullable=False),
        sa.Column("unit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("unit_symbol_snapshot", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("factor_to_base", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cost_price_snapshot", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=14, scale=2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_sale_items_quantity_positive")),
        sa.CheckConstraint("factor_to_base > 0", name=op.f("ck_sale_items_factor_positive")),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_sale_items_unit_price_non_negative")),
        sa.CheckConstraint(
            "cost_price_snapshot >= 0", name=op.f("ck_sale_items_cost_non_negative")
        ),
        sa.CheckConstraint("line_total >= 0", name=op.f("ck_sale_items_line_total_non_negative")),
        sa.ForeignKeyConstraint(
            ["sale_id"],
            ["sales.id"],
            name=op.f("fk_sale_items_sale_id_sales"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_sale_items_product_id_products"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
            name=op.f("fk_sale_items_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_items")),
    )
    op.create_index(op.f("ix_sale_items_sale_id"), "sale_items", ["sale_id"])
    op.create_index(op.f("ix_sale_items_product_id"), "sale_items", ["product_id"])

    op.create_table(
        "sale_corrections",
        _id_column(),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("correction_type", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("restock", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "correction_type IN ('void', 'refund')",
            name=op.f("ck_sale_corrections_valid_type"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_sale_corrections_amount_non_negative")),
        sa.ForeignKeyConstraint(
            ["sale_id"],
            ["sales.id"],
            name=op.f("fk_sale_corrections_sale_id_sales"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_sale_corrections_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_corrections")),
    )
    op.create_index(op.f("ix_sale_corrections_sale_id"), "sale_corrections", ["sale_id"])

    # ------------------------------------------------------------------ #
    # Stage 6: Payments
    # ------------------------------------------------------------------ #
    op.create_table(
        "payments",
        _id_column(),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("amount_tendered", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("change_amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("provider_reference", sa.String(length=128), nullable=True),
        sa.Column("provider_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("reconciliation_note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "method IN ('cash', 'mpesa', 'mixx_by_yas', 'airtel_money', 'halo_pesa', 'bank_card')",
            name=op.f("ck_payments_valid_method"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'failed', 'expired', 'reversed')",
            name=op.f("ck_payments_valid_status"),
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payments_amount_positive")),
        sa.ForeignKeyConstraint(
            ["sale_id"],
            ["sales.id"],
            name=op.f("fk_payments_sale_id_sales"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_payments_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    op.create_index(op.f("ix_payments_sale_id"), "payments", ["sale_id"])
    op.create_index(op.f("ix_payments_status"), "payments", ["status"])
    op.create_index(op.f("ix_payments_provider_reference"), "payments", ["provider_reference"])

    # ------------------------------------------------------------------ #
    # Stage 7: Offline sync
    # ------------------------------------------------------------------ #
    op.create_table(
        "sync_operations",
        _id_column(),
        sa.Column("client_transaction_id", sa.String(length=128), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("device_id", sa.String(length=128), nullable=True),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("request_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("conflict_reason", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column("sale_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('pending', 'synced', 'conflict', 'failed')",
            name=op.f("ck_sync_operations_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["employee_id"],
            ["users.id"],
            name=op.f("fk_sync_operations_employee_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sale_id"],
            ["sales.id"],
            name=op.f("fk_sync_operations_sale_id_sales"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sync_operations")),
        sa.UniqueConstraint(
            "client_transaction_id",
            name=op.f("uq_sync_operations_client_transaction_id"),
        ),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_sync_operations_idempotency_key")),
    )
    op.create_index(op.f("ix_sync_operations_status"), "sync_operations", ["status"])
    op.create_index(op.f("ix_sync_operations_device_id"), "sync_operations", ["device_id"])
    op.create_index(op.f("ix_sync_operations_employee_id"), "sync_operations", ["employee_id"])

    # ------------------------------------------------------------------ #
    # Stage 8: Expenses
    # ------------------------------------------------------------------ #
    op.create_table(
        "expense_categories",
        _id_column(),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expense_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_expense_categories_name")),
    )
    op.create_index(op.f("ix_expense_categories_name"), "expense_categories", ["name"])

    op.create_table(
        "expenses",
        _id_column(),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "spent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("amount > 0", name=op.f("ck_expenses_amount_positive")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["expense_categories.id"],
            name=op.f("fk_expenses_category_id_expense_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name=op.f("fk_expenses_recorded_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expenses")),
    )
    op.create_index(op.f("ix_expenses_category_id"), "expenses", ["category_id"])
    op.create_index(op.f("ix_expenses_spent_at"), "expenses", ["spent_at"])
    op.create_index(op.f("ix_expenses_recorded_by_user_id"), "expenses", ["recorded_by_user_id"])

    # ------------------------------------------------------------------ #
    # Stage 9: Reporting & Notifications
    # ------------------------------------------------------------------ #
    op.create_table(
        "reports",
        _id_column(),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("file_reference", sa.String(length=512), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("generated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("generation_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "delivery_status",
            sa.String(length=24),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "send_email",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column("last_delivery_error", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "period_month BETWEEN 1 AND 12", name=op.f("ck_reports_valid_period_month")
        ),
        sa.CheckConstraint(
            "period_year BETWEEN 2000 AND 2100", name=op.f("ck_reports_valid_period_year")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'generating', 'completed', 'failed')",
            name=op.f("ck_reports_valid_status"),
        ),
        sa.CheckConstraint(
            "delivery_status IN ('pending', 'sent', 'failed', 'no_email_address', 'not_requested')",
            name=op.f("ck_reports_valid_delivery_status"),
        ),
        sa.ForeignKeyConstraint(
            ["generated_by_user_id"],
            ["users.id"],
            name=op.f("fk_reports_generated_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reports")),
        sa.UniqueConstraint("period_year", "period_month", name=op.f("uq_reports_period")),
    )
    op.create_index(op.f("ix_reports_status"), "reports", ["status"])
    op.create_index(op.f("ix_reports_period"), "reports", ["period_year", "period_month"])

    op.create_table(
        "notifications",
        _id_column(),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("kind", sa.String(length=64), server_default="system", nullable=False),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("recipient_email", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("delivery_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "channel IN ('email', 'in_app')", name=op.f("ck_notifications_valid_channel")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name=op.f("ck_notifications_valid_status"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_notifications_attempts_non_negative")),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name=op.f("fk_notifications_recipient_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_notifications_report_id_reports"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(op.f("ix_notifications_status"), "notifications", ["status"])
    op.create_index(
        op.f("ix_notifications_recipient_user_id"),
        "notifications",
        ["recipient_user_id"],
    )
    op.create_index(op.f("ix_notifications_report_id"), "notifications", ["report_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_notifications_report_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_recipient_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_status"), table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(op.f("ix_reports_period"), table_name="reports")
    op.drop_index(op.f("ix_reports_status"), table_name="reports")
    op.drop_table("reports")

    op.drop_index(op.f("ix_expenses_recorded_by_user_id"), table_name="expenses")
    op.drop_index(op.f("ix_expenses_spent_at"), table_name="expenses")
    op.drop_index(op.f("ix_expenses_category_id"), table_name="expenses")
    op.drop_table("expenses")

    op.drop_index(op.f("ix_expense_categories_name"), table_name="expense_categories")
    op.drop_table("expense_categories")

    op.drop_index(op.f("ix_sync_operations_employee_id"), table_name="sync_operations")
    op.drop_index(op.f("ix_sync_operations_device_id"), table_name="sync_operations")
    op.drop_index(op.f("ix_sync_operations_status"), table_name="sync_operations")
    op.drop_table("sync_operations")

    op.drop_index(op.f("ix_payments_provider_reference"), table_name="payments")
    op.drop_index(op.f("ix_payments_status"), table_name="payments")
    op.drop_index(op.f("ix_payments_sale_id"), table_name="payments")
    op.drop_table("payments")

    op.drop_index(op.f("ix_sale_corrections_sale_id"), table_name="sale_corrections")
    op.drop_table("sale_corrections")

    op.drop_index(op.f("ix_sale_items_product_id"), table_name="sale_items")
    op.drop_index(op.f("ix_sale_items_sale_id"), table_name="sale_items")
    op.drop_table("sale_items")

    op.drop_index(op.f("ix_sales_completed_at"), table_name="sales")
    op.drop_index(op.f("ix_sales_status"), table_name="sales")
    op.drop_index(op.f("ix_sales_employee_id"), table_name="sales")
    op.drop_table("sales")

    op.drop_index(
        op.f("ix_purchase_receipt_items_purchase_item_id"),
        table_name="purchase_receipt_items",
    )
    op.drop_index(op.f("ix_purchase_receipt_items_receipt_id"), table_name="purchase_receipt_items")
    op.drop_table("purchase_receipt_items")

    op.drop_index(op.f("ix_purchase_receipts_purchase_id"), table_name="purchase_receipts")
    op.drop_table("purchase_receipts")

    op.drop_index(op.f("ix_purchase_items_product_id"), table_name="purchase_items")
    op.drop_index(op.f("ix_purchase_items_purchase_id"), table_name="purchase_items")
    op.drop_table("purchase_items")

    op.drop_index(op.f("ix_purchases_status"), table_name="purchases")
    op.drop_index(op.f("ix_purchases_supplier_id"), table_name="purchases")
    op.drop_table("purchases")

    op.drop_index(op.f("ix_stock_movements_created_at"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_source"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_product_id"), table_name="stock_movements")
    op.drop_table("stock_movements")

    op.drop_index(op.f("ix_inventory_balances_product_id"), table_name="inventory_balances")
    op.drop_table("inventory_balances")

    op.drop_index(op.f("ix_suppliers_name"), table_name="suppliers")
    op.drop_table("suppliers")

    op.drop_column("product_unit_conversions", "selling_price")
