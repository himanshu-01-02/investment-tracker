from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Numeric, UniqueConstraint
from sqlmodel import Field

from app.models.base import TimestampedBase

QTY = Numeric(22, 8)
MONEY = Numeric(20, 4)


class HoldingsSnapshot(TimestampedBase, table=True):
    """Nightly snapshot of qty / cost / value per (account, asset, date) — used
    for the corpus-over-time chart in Phase 5 without recomputing FIFO every render."""

    __tablename__ = "holdings_snapshot"

    as_of: date = Field(primary_key=True)
    account_id: int = Field(foreign_key="accounts.id", primary_key=True)
    asset_id: int = Field(foreign_key="assets.id", primary_key=True)
    qty: Decimal = Field(sa_type=QTY)
    avg_cost_native: Decimal = Field(sa_type=MONEY)
    market_value_inr: Decimal = Field(sa_type=MONEY)


class Import(TimestampedBase, table=True):
    """Audit trail of every CAS / CSV / manual-bulk import. Hash provides idempotency."""

    __tablename__ = "imports"
    __table_args__ = (
        UniqueConstraint("user_id", "file_hash", name="uq_imports_user_file_hash"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    source: str = Field(max_length=32, index=True)  # cas, zerodha_csv, vested_csv, manual
    file_hash: str = Field(max_length=128, index=True)
    raw_path: str | None = Field(default=None, max_length=500)
    parsed_result: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    reverted_at: datetime | None = Field(default=None)
