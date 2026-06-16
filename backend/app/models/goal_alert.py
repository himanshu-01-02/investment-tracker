from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Numeric
from sqlmodel import Field

from app.models.base import TimestampedBase

MONEY = Numeric(20, 4)


class Goal(TimestampedBase, table=True):
    """User-defined target (e.g., '1 Cr by 2035')."""

    __tablename__ = "goals"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str = Field(max_length=200)
    target_amount_inr: Decimal = Field(sa_type=MONEY)
    target_date: date
    # Subset of asset classes contributing to this goal; None = whole portfolio.
    asset_class_filter: list[str] | None = Field(default=None, sa_type=JSON)
    notes: str | None = Field(default=None, max_length=500)


class Alert(TimestampedBase, table=True):
    """Phase 6 will activate these. Schema provisioned now to avoid a churned migration."""

    __tablename__ = "alerts"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    type: str = Field(max_length=32, index=True)  # price_above, price_below, sip_due, goal
    payload: dict[str, Any] = Field(sa_type=JSON)
    channel: str = Field(default="telegram", max_length=16)  # telegram, email, both
    active: bool = Field(default=True)
