"""phase 8: assets.manual_price flag

Revision ID: 0004_asset_manual_price
Revises: 0003_multiuser
Create Date: 2026-06-15 00:00:00.000000

Adds a boolean ``manual_price`` column to ``assets``. When True, the equity
yfinance refresh job skips the asset, preserving any user-entered price (used
for illiquid small-caps Yahoo can't price correctly).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0004_asset_manual_price"
down_revision: str | None = "0003_multiuser"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assets",
        sa.Column(
            "manual_price",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    # Drop the server default — application controls the value going forward.
    op.alter_column("assets", "manual_price", server_default=None)


def downgrade() -> None:
    op.drop_column("assets", "manual_price")
