"""Pydantic schemas for the imports API."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.services.importers import ImportSummary


class MfcentralManualEntry(BaseModel):
    """One row of an MF Central manual entry. Mirrors the columns of the
    Summary PDF's SoA Holdings table so users can transcribe values exactly
    as they see them on screen."""

    folio: str = Field(min_length=4, max_length=20)
    scheme: str = Field(min_length=2, max_length=200)
    invested: Decimal = Field(gt=0, description="Invested Value (INR)")
    units: Decimal = Field(gt=0, description="Balance Units")
    nav: Decimal = Field(gt=0)
    nav_date: date
    isin: str | None = Field(
        default=None,
        max_length=20,
        description=(
            "Optional override. When the AMFI name-matcher misses or is "
            "ambiguous, paste the scheme's ISIN here so AMFI can refresh "
            "its NAV automatically."
        ),
    )
    scheme_code: str | None = Field(
        default=None,
        max_length=16,
        description="Optional override. Numeric AMFI scheme code.",
    )


class MfcentralManualRequest(BaseModel):
    as_of: date | None = Field(
        default=None,
        description="Snapshot date (defaults to today). Mirrors 'As on Date' in the PDF.",
    )
    entries: list[MfcentralManualEntry] = Field(min_length=1, max_length=500)


class ImportResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    file_hash: str
    created_at: datetime
    reverted_at: datetime | None
    summary: ImportSummary
    duplicate: bool = False


class ImportListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    file_hash: str
    created_at: datetime
    reverted_at: datetime | None
    summary: ImportSummary | None


class OverdueAccount(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account_id: int
    name: str
    broker_type: str
    last_imported_at: datetime | None
    days_since: int | None  # None when never imported


class RemindersResponse(BaseModel):
    threshold_days: int
    overdue: list[OverdueAccount]
