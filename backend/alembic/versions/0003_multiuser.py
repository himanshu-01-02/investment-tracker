"""phase 7: per-user scoping on accounts, imports, goals, alerts

Revision ID: 0003_multiuser
Revises: 0002_phase2
Create Date: 2026-06-14 00:00:00.000000

Adds a `user_id` FK to the four top-level user-owned tables. Existing rows (if
any) are backfilled to the lowest-id active user before the column is made
NOT NULL — this lets you upgrade a single-user instance without losing data.
If there are no users yet (fresh DB), the migration is a no-op for backfill
and the columns end up empty/NOT NULL only on new inserts.
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0003_multiuser"
down_revision: str | None = "0002_phase2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SCOPED_TABLES = ("accounts", "imports", "goals", "alerts")


def upgrade() -> None:
    bind = op.get_bind()
    first_user_id_row = bind.execute(
        sa.text("SELECT id FROM users WHERE is_active = TRUE ORDER BY id LIMIT 1")
    ).first()
    first_user_id = first_user_id_row[0] if first_user_id_row else None

    for table in SCOPED_TABLES:
        op.add_column(table, sa.Column("user_id", sa.Integer(), nullable=True))
        if first_user_id is not None:
            bind.execute(
                sa.text(f"UPDATE {table} SET user_id = :uid WHERE user_id IS NULL").bindparams(
                    uid=first_user_id
                )
            )
        # Drop any orphans (rows that exist without an owning user — only possible
        # on a brand-new install where there are no users yet AND someone has
        # somehow seeded rows before registering).
        bind.execute(sa.text(f"DELETE FROM {table} WHERE user_id IS NULL"))
        op.alter_column(table, "user_id", nullable=False)
        op.create_foreign_key(
            f"fk_{table}_user_id_users",
            table,
            "users",
            ["user_id"],
            ["id"],
        )
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])


def downgrade() -> None:
    for table in SCOPED_TABLES:
        op.drop_index(f"ix_{table}_user_id", table_name=table)
        op.drop_constraint(f"fk_{table}_user_id_users", table, type_="foreignkey")
        op.drop_column(table, "user_id")
