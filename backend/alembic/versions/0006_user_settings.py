"""phase 9: user_settings (per-user manual gold spot price).

Revision ID: 0006_user_settings
Revises: 0005_asset_excluded
Create Date: 2026-06-15 13:00:00.000000

Creates the ``user_settings`` table so each user can store a manual gold
spot price (INR per gram) used by the dashboard to value physical gold
holdings without depending on an external metals feed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0006_user_settings"
down_revision: str | None = "0005_asset_excluded"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_settings",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("gold_price_per_gram_inr", sa.Numeric(20, 4), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_settings")
