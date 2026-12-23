"""phase 11: per-user asset exclusions and per-user import idempotency.

Revision ID: 0009_per_user_isolation
Revises: 0008_oauth_refresh
Create Date: 2026-12-22 00:00:00.000000

- Creates user_asset_exclusions. Existing global assets.excluded_from_portfolio
  flags are copied to every user who holds a transaction in that asset, so no
  one's dashboard changes on upgrade. The old column is kept but no longer read.
- imports.file_hash is unique per user instead of globally, so two users can
  upload the same statement file.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_per_user_isolation"
down_revision: str | None = "0008_oauth_refresh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_asset_exclusions",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "asset_id"),
    )
    op.execute(
        """
        INSERT INTO user_asset_exclusions (user_id, asset_id)
        SELECT DISTINCT a.user_id, t.asset_id
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        JOIN assets s ON s.id = t.asset_id
        WHERE s.excluded_from_portfolio
        """
    )

    op.drop_index("ix_imports_file_hash", table_name="imports")
    op.create_index("ix_imports_file_hash", "imports", ["file_hash"], unique=False)
    op.create_unique_constraint("uq_imports_user_file_hash", "imports", ["user_id", "file_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_imports_user_file_hash", "imports", type_="unique")
    op.drop_index("ix_imports_file_hash", table_name="imports")
    op.create_index("ix_imports_file_hash", "imports", ["file_hash"], unique=True)
    op.drop_table("user_asset_exclusions")
