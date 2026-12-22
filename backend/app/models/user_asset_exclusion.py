from datetime import datetime

from sqlmodel import Field, SQLModel

from app.models.base import utcnow


class UserAssetExclusion(SQLModel, table=True):
    """One row per (user, asset) the user has excluded from portfolio aggregates.

    Assets are a shared catalog, so the exclusion flag has to live per user:
    one user hiding a delisted stock must not change anyone else's totals.
    """

    __tablename__ = "user_asset_exclusions"

    user_id: int = Field(foreign_key="users.id", primary_key=True, ondelete="CASCADE")
    asset_id: int = Field(foreign_key="assets.id", primary_key=True, ondelete="CASCADE")
    created_at: datetime = Field(default_factory=utcnow, nullable=False)
