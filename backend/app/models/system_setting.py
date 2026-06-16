from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models.base import utcnow


class SystemSetting(SQLModel, table=True):
    """Singleton key/value store for app-wide values that aren't per-user.

    Currently used for the auto-refreshed gold spot price (``gold_spot_inr_per_gram``)
    so every user picks it up unless they've set a manual override on
    ``user_settings.gold_price_per_gram_inr``.
    """

    __tablename__ = "system_settings"

    key: str = Field(primary_key=True, max_length=64)
    value: str = Field(max_length=200)
    updated_at: datetime = Field(default_factory=utcnow, nullable=False)
