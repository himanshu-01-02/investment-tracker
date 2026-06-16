"""Pydantic schemas for assets."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AssetClass, Currency


class AssetBase(BaseModel):
    isin: str | None = Field(default=None, max_length=20)
    ticker: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    asset_class: AssetClass
    exchange: str | None = Field(default=None, max_length=16)
    currency: Currency = Currency.INR
    excluded_from_portfolio: bool = False


class AssetCreate(AssetBase):
    pass


class AssetUpdate(BaseModel):
    isin: str | None = Field(default=None, max_length=20)
    ticker: str | None = Field(default=None, max_length=32)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    asset_class: AssetClass | None = None
    exchange: str | None = Field(default=None, max_length=16)
    currency: Currency | None = None
    excluded_from_portfolio: bool | None = None


class AssetRead(AssetBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
