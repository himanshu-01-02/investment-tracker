"""Persist provider results into ``prices`` and ``fx_rates``.

Idempotent: composite primary keys mean a re-run of the same day overwrites
existing values via ``ON CONFLICT DO UPDATE`` (Postgres) or merge (SQLite).
We use ORM-level upsert via ``session.merge`` for portability.
"""

from __future__ import annotations

from sqlmodel import Session, select

from app.models.asset import Asset
from app.models.market import FxRate, Price
from app.services.prices import ProviderResult


def persist_provider_result(session: Session, result: ProviderResult) -> dict[str, int]:
    """Apply ``result`` to the DB. Returns counts {prices_upserted, fx_upserted}."""
    prices_n = 0
    fx_n = 0

    # Build asset lookup once per call (ISIN preferred, ticker fallback).
    asset_by_isin = {a.isin: a for a in session.exec(select(Asset)).all() if a.isin}
    asset_by_ticker = {
        (a.ticker, a.currency): a
        for a in session.exec(select(Asset)).all()
        if a.ticker
    }

    for p in result.prices:
        asset: Asset | None = None
        if p.isin and p.isin in asset_by_isin:
            asset = asset_by_isin[p.isin]
        elif p.ticker:
            for k, a in asset_by_ticker.items():
                if k[0] == p.ticker:
                    asset = a
                    break
        if asset is None or asset.id is None:
            continue  # we only store prices for assets the user actually holds

        row = Price(
            asset_id=asset.id,
            as_of=p.as_of,
            close_native=p.close_native,
            currency=asset.currency,
        )
        session.merge(row)
        prices_n += 1

    for f in result.fx:
        session.merge(FxRate(as_of=f.as_of, pair=f.pair, rate=f.rate))
        fx_n += 1

    session.commit()
    return {"prices_upserted": prices_n, "fx_upserted": fx_n}
