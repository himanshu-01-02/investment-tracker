from datetime import datetime

from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import BrokerType, Currency


class Account(TimestampedBase, table=True):
    __tablename__ = "accounts"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str = Field(max_length=100, index=True)
    broker_type: BrokerType = Field(max_length=32, index=True)
    currency: Currency = Field(default=Currency.INR, max_length=8)
    last_imported_at: datetime | None = Field(default=None)
    notes: str | None = Field(default=None, max_length=500)
