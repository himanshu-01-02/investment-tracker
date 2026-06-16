"""Pydantic schemas for the imports API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.services.importers import ImportSummary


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
