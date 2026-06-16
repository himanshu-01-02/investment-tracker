from datetime import date
from decimal import Decimal

from sqlalchemy import Numeric
from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import PpfEntryKind

MONEY = Numeric(20, 4)


class PpfEntry(TimestampedBase, table=True):
    """A row in a PPF account ledger. ``kind`` distinguishes user-entered
    deposits from system-generated annual interest accruals."""

    __tablename__ = "ppf_entries"

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounts.id", index=True)
    entry_date: date = Field(index=True)
    kind: PpfEntryKind = Field(max_length=16)
    amount: Decimal = Field(sa_type=MONEY)  # always INR
    fy: str = Field(max_length=8, index=True)  # e.g., "2025-26"
    notes: str | None = Field(default=None, max_length=500)
