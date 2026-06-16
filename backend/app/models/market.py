from datetime import date
from decimal import Decimal

from sqlalchemy import Numeric
from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import Currency

MONEY = Numeric(20, 4)
RATE = Numeric(18, 8)


class Price(TimestampedBase, table=True):
    """Daily close price per asset, native currency. Composite PK = (asset_id, as_of)."""

    __tablename__ = "prices"

    asset_id: int = Field(foreign_key="assets.id", primary_key=True)
    as_of: date = Field(primary_key=True)
    close_native: Decimal = Field(sa_type=MONEY)
    currency: Currency = Field(default=Currency.INR, max_length=8)


class FxRate(TimestampedBase, table=True):
    """Daily FX rate. Composite PK = (as_of, pair). pair format: 'USDINR'."""

    __tablename__ = "fx_rates"

    as_of: date = Field(primary_key=True)
    pair: str = Field(primary_key=True, max_length=8)
    rate: Decimal = Field(sa_type=RATE)
