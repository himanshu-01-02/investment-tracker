from datetime import datetime
from decimal import Decimal

from sqlalchemy import Numeric
from sqlmodel import Field, SQLModel

from app.models.base import utcnow

MONEY = Numeric(20, 4)


class UserSettings(SQLModel, table=True):
    """Per-user app settings (currently only the manual gold spot price).

    One row per user. Created lazily on first write; reads fall back to defaults
    when no row exists. Keeps the dashboard's gold valuation honest without
    requiring a daily metals-price feed.
    """

    __tablename__ = "user_settings"

    user_id: int = Field(foreign_key="users.id", primary_key=True)
    gold_price_per_gram_inr: Decimal | None = Field(default=None, sa_type=MONEY)
    updated_at: datetime = Field(default_factory=utcnow, nullable=False)
