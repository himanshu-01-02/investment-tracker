from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import AssetClass, Currency


class Asset(TimestampedBase, table=True):
    """Master asset reference. PPF and physical gold do NOT have rows here —
    they live in their own tables (`ppf_entries`, `gold_holdings`)."""

    __tablename__ = "assets"

    id: int | None = Field(default=None, primary_key=True)
    isin: str | None = Field(default=None, max_length=20, unique=True, index=True)
    ticker: str | None = Field(default=None, max_length=32, index=True)
    name: str = Field(max_length=200)
    asset_class: AssetClass = Field(max_length=32, index=True)
    exchange: str | None = Field(default=None, max_length=16)
    currency: Currency = Field(default=Currency.INR, max_length=8)
    manual_price: bool = Field(default=False)
    excluded_from_portfolio: bool = Field(default=False, index=True)
