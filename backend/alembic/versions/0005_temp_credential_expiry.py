"""Add temporary credential expiry for self-contained employee credential handoff.

Revision ID: 0005_temp_credential_expiry
Revises: 0004_identity_v22
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_temp_credential_expiry"
down_revision: str | None = "0004_identity_v22"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("temporary_password_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Existing accounts still holding a pending temporary credential receive a bounded
    # 24-hour window from the moment this migration is applied.
    op.execute(
        sa.text(
            """
            UPDATE users
            SET temporary_password_expires_at = NOW() + INTERVAL '24 hours'
            WHERE must_change_password = TRUE AND temporary_password_expires_at IS NULL
            """
        )
    )


def downgrade() -> None:
    op.drop_column("users", "temporary_password_expires_at")
