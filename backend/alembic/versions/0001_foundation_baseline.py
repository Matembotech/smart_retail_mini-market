"""Foundation baseline: enable pgcrypto extension for gen_random_uuid().

Revision ID: 0001_foundation_baseline
Revises: None
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_foundation_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Required for server_default=text("gen_random_uuid()") on UUID primary keys (SDD §9.4).
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")


def downgrade() -> None:
    # Intentionally preserve pgcrypto if shared; drop only if safe.
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
