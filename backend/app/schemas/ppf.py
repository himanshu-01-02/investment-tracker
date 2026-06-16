"""Pydantic schemas for PPF entries."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PpfEntryKind


def _fy_for_date(d: date) -> str:
    """Indian financial year for a date (FY runs Apr 1 – Mar 31)."""
    if d.month >= 4:
        return f"{d.year}-{(d.year + 1) % 100:02d}"
    return f"{d.year - 1}-{d.year % 100:02d}"


class PpfEntryBase(BaseModel):
    account_id: int
    entry_date: date
    kind: PpfEntryKind = PpfEntryKind.DEPOSIT
    amount: Decimal = Field(gt=0)
    fy: str | None = Field(default=None, max_length=8)  # auto-derived if omitted
    notes: str | None = Field(default=None, max_length=500)


class PpfEntryCreate(PpfEntryBase):
    def resolved_fy(self) -> str:
        return self.fy or _fy_for_date(self.entry_date)


class PpfEntryUpdate(BaseModel):
    entry_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=500)


class PpfEntryRead(PpfEntryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fy: str
    created_at: datetime
    updated_at: datetime


__all__ = [
    "PpfEntryCreate",
    "PpfEntryRead",
    "PpfEntryUpdate",
]
