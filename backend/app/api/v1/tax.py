"""Tax (capital-gains) endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, SessionDep
from app.schemas.analytics import CGainReportRead, CGainRowRead
from app.services.tax import compute_cgains

router = APIRouter(prefix="/tax", tags=["tax"])


@router.get("/cgains", response_model=CGainReportRead)
def capital_gains(
    session: SessionDep,
    user: CurrentUser,
    fy: str | None = Query(None, description="Indian FY, e.g. 2024-25; omit for all years"),
) -> CGainReportRead:
    rep = compute_cgains(session, user_id=user.id, fy=fy)
    return CGainReportRead(
        fy=rep.fy,
        rows=[
            CGainRowRead(
                asset_id=r.asset_id,
                asset_name=r.asset_name,
                ticker=r.ticker,
                asset_class=r.asset_class,
                sale_date=r.sale_date,
                purchase_date=r.purchase_date,
                holding_days=r.holding_days,
                qty=r.qty,
                cost_basis=r.cost_basis,
                proceeds=r.proceeds,
                gain=r.gain,
                bucket=r.bucket,
            )
            for r in rep.rows
        ],
        stcg_total=rep.stcg_total,
        ltcg_total=rep.ltcg_total,
    )
