"""Pydantic schemas for accounts."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import BrokerType, Currency


class AccountBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    broker_type: BrokerType
    currency: Currency = Currency.INR
    notes: str | None = Field(default=None, max_length=500)


class AccountCreate(AccountBase):
    pass


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    currency: Currency | None = None
    notes: str | None = Field(default=None, max_length=500)
    # broker_type intentionally not updatable — would break referential semantics.


class AccountRead(AccountBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_imported_at: datetime | None
    created_at: datetime
    updated_at: datetime
