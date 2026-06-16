"""phase 9b: system_settings (singleton key/value app config).

Revision ID: 0007_system_settings
Revises: 0006_user_settings
Create Date: 2026-06-15 14:00:00.000000

Used right now to cache the auto-refreshed gold spot price so every user
picks it up unless they've set a manual override.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0007_system_settings"
down_revision: str | None = "0006_user_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.String(length=200), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
