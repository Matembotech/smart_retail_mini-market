"""Add image_url and image_public_id columns to products table.

Revision ID: 0007_product_images
Revises: 0006_operations_stages
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_product_images"
down_revision: str | None = "0006_operations_stages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("products", sa.Column("image_url", sa.String(length=500), nullable=True))
    op.add_column("products", sa.Column("image_public_id", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "image_public_id")
    op.drop_column("products", "image_url")
