"""Add SDD v2.2 employee profile columns and login identifiers.

Revision ID: 0004_identity_v22
Revises: 0003_catalogue
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_identity_v22"
down_revision: str | None = "0003_catalogue"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("username", sa.String(length=64), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_users_created_by_user_id_users"),
        "users",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)
    op.create_index(op.f("ix_users_created_by_user_id"), "users", ["created_by_user_id"])

    op.drop_constraint(op.f("ck_users_identifier_required"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_identifier_required"),
        "users",
        "email IS NOT NULL OR phone IS NOT NULL OR username IS NOT NULL",
    )

    # Backfill existing employees to reference the single shop owner where possible.
    op.execute(
        sa.text(
            """
            UPDATE users
            SET created_by_user_id = (
                SELECT id FROM users
                WHERE role = 'owner'
                ORDER BY created_at ASC
                LIMIT 1
            )
            WHERE role = 'employee' AND created_by_user_id IS NULL
            """
        )
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_identifier_required"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_identifier_required"),
        "users",
        "email IS NOT NULL OR phone IS NOT NULL",
    )

    op.drop_index(op.f("ix_users_created_by_user_id"), table_name="users")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_constraint(op.f("fk_users_created_by_user_id_users"), "users", type_="foreignkey")
    op.drop_column("users", "created_by_user_id")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "username")
