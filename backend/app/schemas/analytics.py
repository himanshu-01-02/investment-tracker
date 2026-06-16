"""Pydantic schemas for analytics + tax + goals."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AssetClass


# -------- analytics --------

class PortfolioSummaryRead(BaseModel):
    total_invested_inr: Decimal
    total_value_inr: Decimal
    unrealized_pnl_inr: Decimal
    realized_pnl_inr: Decimal
    dividends_inr: Decimal
    fx_inr_used: Decimal | None
    missing_prices: int
    xirr: Decimal | None
    tradable_value_inr: Decimal = Decimal(0)
    ppf_balance_inr: Decimal = Decimal(0)
    gold_value_inr: Decimal = Decimal(0)
    gold_grams: Decimal = Decimal(0)
    gold_spot_per_gram_inr: Decimal | None = None
    gold_uses_cost_basis: bool = False
    gold_spot_source: str | None = None
    gold_spot_updated_at: datetime | None = None


class AllocationBucketRead(BaseModel):
    key: str
    label: str
    value_inr: Decimal


class AllocationResponse(BaseModel):
    dimension: str
    total_inr: Decimal
    buckets: list[AllocationBucketRead]


class AssetXirrRead(BaseModel):
    asset_id: int
    asset_name: str
    xirr: Decimal | None


# -------- tax --------

class CGainRowRead(BaseModel):
    asset_id: int
    asset_name: str
    ticker: str | None
    asset_class: AssetClass
    sale_date: date
    purchase_date: date
    holding_days: int
    qty: Decimal
    cost_basis: Decimal
    proceeds: Decimal
    gain: Decimal
    bucket: str


class CGainReportRead(BaseModel):
    fy: str
    rows: list[CGainRowRead]
    stcg_total: Decimal
    ltcg_total: Decimal


# -------- goals --------

class GoalBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    target_amount_inr: Decimal = Field(gt=0)
    target_date: date
    asset_class_filter: list[AssetClass] | None = None
    notes: str | None = Field(default=None, max_length=500)


class GoalCreate(GoalBase):
    pass


class GoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    target_amount_inr: Decimal | None = Field(default=None, gt=0)
    target_date: date | None = None
    asset_class_filter: list[AssetClass] | None = None
    notes: str | None = Field(default=None, max_length=500)


class GoalRead(GoalBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class GoalProgressRead(BaseModel):
    goal: GoalRead
    current_value_inr: Decimal
    progress_pct: Decimal  # 0–100
    remaining_inr: Decimal
    days_remaining: int
