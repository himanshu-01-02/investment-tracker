from datetime import date
from decimal import Decimal

from sqlalchemy import Numeric
from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import GoldForm

GRAMS = Numeric(12, 4)
MONEY = Numeric(20, 4)
PURITY = Numeric(5, 4)  # 0.9999 max


class GoldHolding(TimestampedBase, table=True):
    """A single physical gold lot the user owns. Sales handled as separate rows in v2."""

    __tablename__ = "gold_holdings"

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounts.id", index=True)
    form: GoldForm = Field(max_length=16)
    grams: Decimal = Field(sa_type=GRAMS)
    purity: Decimal = Field(default=Decimal("0.9999"), sa_type=PURITY)
    purchase_date: date
    purchase_price_inr: Decimal = Field(sa_type=MONEY)  # gross paid (excl. making + GST)
    making_charges_inr: Decimal = Field(default=Decimal(0), sa_type=MONEY)
    gst_inr: Decimal = Field(default=Decimal(0), sa_type=MONEY)
    notes: str | None = Field(default=None, max_length=500)
