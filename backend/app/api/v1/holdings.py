from fastapi import APIRouter
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.account import Account
from app.models.asset import Asset
from app.models.transaction import Transaction
from app.schemas.holding import HoldingRead, HoldingsResponse
from app.services.analytics import excluded_asset_ids, latest_prices_by_asset
from app.services.holdings import compute_holdings

router = APIRouter(prefix="/holdings", tags=["holdings"])


@router.get("", response_model=HoldingsResponse)
def get_holdings(
    session: SessionDep,
    user: CurrentUser,
    account_id: int | None = None,
    include_closed: bool = False,
) -> HoldingsResponse:
    """Compute current holdings on the fly via FIFO engine.

    ``include_closed=False`` (default) hides assets where qty == 0 (sold out).
    Realized P&L on closed positions is still preserved in the DB; future
    aggregate endpoints will surface it.
    """
    stmt = (
        select(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .where(Account.user_id == user.id)
    )
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    txs = list(session.exec(stmt).all())

    results = compute_holdings(txs, strict=False)
    if not results:
        return HoldingsResponse(items=[])

    asset_ids = list(results.keys())
    assets = {
        a.id: a
        for a in session.exec(select(Asset).where(Asset.id.in_(asset_ids))).all()  # type: ignore[union-attr]
    }
    prices = latest_prices_by_asset(session)
    excluded_ids = excluded_asset_ids(session, user.id)  # type: ignore[arg-type]

    items: list[HoldingRead] = []
    for asset_id, h in results.items():
        if not include_closed and h.qty == 0:
            continue
        a = assets.get(asset_id)
        if a is None:
            continue  # orphan transaction; shouldn't happen with FK constraints.
        p = prices.get(asset_id)
        items.append(
            HoldingRead(
                asset_id=asset_id,
                asset_name=a.name,
                ticker=a.ticker,
                isin=a.isin,
                asset_class=a.asset_class,
                currency=h.currency,
                qty=h.qty,
                avg_cost_native=h.avg_cost_native,
                total_cost_native=h.total_cost_native,
                realized_pnl_native=h.realized_pnl_native,
                dividends_received_native=h.dividends_received_native,
                latest_price_native=p.close_native if p else None,
                latest_price_as_of=p.as_of if p else None,
                manual_price=bool(a.manual_price),
                excluded_from_portfolio=asset_id in excluded_ids,
            )
        )
    items.sort(key=lambda i: i.asset_name.lower())
    return HoldingsResponse(items=items)
