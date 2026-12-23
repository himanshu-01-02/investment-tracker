"""SQLModel ORM models. Importing this package registers every table on
``SQLModel.metadata`` for Alembic --autogenerate and SQLModel.metadata.create_all."""

from app.models.account import Account
from app.models.asset import Asset
from app.models.gold import GoldHolding
from app.models.goal_alert import Alert, Goal
from app.models.market import FxRate, Price
from app.models.ppf import PpfEntry
from app.models.refresh_token import RefreshToken
from app.models.snapshot import HoldingsSnapshot, Import
from app.models.system_setting import SystemSetting
from app.models.transaction import Transaction
from app.models.user import User
from app.models.user_asset_exclusion import UserAssetExclusion
from app.models.user_settings import UserSettings

__all__ = [
    "Account",
    "Alert",
    "Asset",
    "FxRate",
    "Goal",
    "GoldHolding",
    "HoldingsSnapshot",
    "Import",
    "PpfEntry",
    "Price",
    "RefreshToken",
    "SystemSetting",
    "Transaction",
    "UserAssetExclusion",
    "User",
    "UserSettings",
]
