"""phase 8b: assets.excluded_from_portfolio flag

Revision ID: 0005_asset_excluded
Revises: 0004_asset_manual_price
Create Date: 2026-06-15 12:00:00.000000

Adds a boolean ``excluded_from_portfolio`` column to ``assets``. When True, the
asset is hidden from portfolio summary / allocation / XIRR aggregates ù use
this for delisted, suspended, or otherwise non-tradeable stocks that still sit
in the user's demat (e.g. small-caps that don't appear in Zerodha Kite Holdings).
The asset is still listed on the Holdings page (with a badge) so the user can
find it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0005_asset_excluded"
down_revision: str | None = "0004_asset_manual_price"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assets",
        sa.Column(
            "excluded_from_portfolio",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.alter_column("assets", "excluded_from_portfolio", server_default=None)
    op.create_index(
        "ix_assets_excluded_from_portfolio",
        "assets",
        ["excluded_from_portfolio"],
    )


def downgrade() -> None:
    op.drop_index("ix_assets_excluded_from_portfolio", table_name="assets")
    op.drop_column("assets", "excluded_from_portfolio")
