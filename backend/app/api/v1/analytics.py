"""Analytics endpoints."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Query
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.asset import Asset
from app.schemas.analytics import (
    AllocationBucketRead,
    AllocationResponse,
    AssetXirrRead,
    PortfolioSummaryRead,
)
from app.services.analytics import (
    compute_allocation,
    compute_per_asset_xirr,
    compute_summary,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=PortfolioSummaryRead)
def summary(session: SessionDep, user: CurrentUser) -> PortfolioSummaryRead:
    s = compute_summary(session, user_id=user.id)
    return PortfolioSummaryRead(
        total_invested_inr=s.total_invested_inr,
        total_value_inr=s.total_value_inr,
        unrealized_pnl_inr=s.unrealized_pnl_inr,
        realized_pnl_inr=s.realized_pnl_inr,
        dividends_inr=s.dividends_inr,
        fx_inr_used=s.fx_inr_used,
        missing_prices=s.missing_prices,
        xirr=s.xirr,
        tradable_value_inr=s.tradable_value_inr,
        ppf_balance_inr=s.ppf_balance_inr,
        gold_value_inr=s.gold_value_inr,
        gold_grams=s.gold_grams,
        gold_spot_per_gram_inr=s.gold_spot_per_gram_inr,
        gold_uses_cost_basis=s.gold_uses_cost_basis,
        gold_spot_source=s.gold_spot_source,
        gold_spot_updated_at=s.gold_spot_updated_at,
    )


@router.get("/allocation", response_model=AllocationResponse)
def allocation(
    session: SessionDep,
    user: CurrentUser,
    dimension: str = Query("asset_class", pattern="^(asset_class|account)$"),
) -> AllocationResponse:
    buckets = compute_allocation(session, user_id=user.id, dimension=dimension)
    total = sum((b.value_inr for b in buckets), Decimal(0))
    return AllocationResponse(
        dimension=dimension,
        total_inr=total,
        buckets=[
            AllocationBucketRead(key=b.key, label=b.label, value_inr=b.value_inr)
            for b in buckets
        ],
    )


@router.get("/xirr", response_model=list[AssetXirrRead])
def per_asset_xirr(session: SessionDep, user: CurrentUser) -> list[AssetXirrRead]:
    assets = {a.id: a for a in session.exec(select(Asset)).all() if a.id}
    out: list[AssetXirrRead] = []
    for asset_id, x in compute_per_asset_xirr(session, user_id=user.id).items():
        a = assets.get(asset_id)
        if a is None:
            continue
        out.append(AssetXirrRead(asset_id=asset_id, asset_name=a.name, xirr=x))
    out.sort(key=lambda r: r.asset_name.lower())
    return out
