"""Pydantic schemas for transactions."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import Currency, TransactionType


class TransactionBase(BaseModel):
    account_id: int
    asset_id: int
    type: TransactionType
    trade_date: date
    qty: Decimal = Field(default=Decimal(0), ge=0)
    price_native: Decimal = Field(default=Decimal(0), ge=0)
    amount_native: Decimal = Field(default=Decimal(0), ge=0)
    fees_native: Decimal = Field(default=Decimal(0), ge=0)
    native_currency: Currency = Currency.INR
    external_ref: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=500)


class TransactionCreate(TransactionBase):
    pass


class TransactionUpdate(BaseModel):
    trade_date: date | None = None
    qty: Decimal | None = Field(default=None, ge=0)
    price_native: Decimal | None = Field(default=None, ge=0)
    amount_native: Decimal | None = Field(default=None, ge=0)
    fees_native: Decimal | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)
    # account/asset/type/external_ref are immutable after creation.


class TransactionRead(TransactionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    import_id: int | None
    created_at: datetime
    updated_at: datetime
