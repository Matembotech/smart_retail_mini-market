"""Add composite index on notifications for recipient + read_at + created_at queries.

Revision ID: 0008_notification_indexes
Revises: 0007_product_images
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_notification_indexes"
down_revision: str | None = "0007_product_images"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_notifications_recipient_read_created",
        "notifications",
        ["recipient_user_id", "read_at", "created_at"],
        postgresql_where=sa.text("recipient_user_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notifications_recipient_read_created",
        table_name="notifications",
        postgresql_where=sa.text("recipient_user_id IS NOT NULL"),
    )
