"""Tax-helper service.

Indian tax treatment of capital gains depends on holding period and asset
class. For Phase 6 we provide the raw split — STCG vs LTCG — by Indian
financial year, leaving the tax-rate application to user/CA.

Holding-period thresholds (per current rules; constants are tunable):
* Listed Indian equity / equity MF / equity ETF → ≥1 year = LTCG.
* Debt MF, REIT, gold ETF, US equity → ≥3 years = LTCG (unless overridden).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlmodel import Session, select

from app.models.account import Account
from app.models.asset import Asset
from app.models.enums import AssetClass
from app.models.transaction import Transaction
from app.services.holdings import RealizedFill, compute_holdings

LTCG_DAYS_EQUITY = 365
LTCG_DAYS_OTHER = 365 * 3

_EQUITY_LIKE: set[AssetClass] = {
    AssetClass.EQUITY_IN,
    AssetClass.ETF_IN,
    AssetClass.MF_EQUITY,
}


def _ltcg_threshold(asset_class: AssetClass) -> int:
    return LTCG_DAYS_EQUITY if asset_class in _EQUITY_LIKE else LTCG_DAYS_OTHER


def _fy_for_date(d: date) -> str:
    if d.month >= 4:
        return f"{d.year}-{(d.year + 1) % 100:02d}"
    return f"{d.year - 1}-{d.year % 100:02d}"


@dataclass
class CGainRow:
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
    bucket: str  # "STCG" or "LTCG"


@dataclass
class CGainReport:
    fy: str
    rows: list[CGainRow]
    stcg_total: Decimal
    ltcg_total: Decimal


def compute_cgains(
    session: Session, *, user_id: int, fy: str | None = None
) -> CGainReport:
    """All realized fills for the given user, optionally filtered to one FY."""
    txs = list(
        session.exec(
            select(Transaction)
            .join(Account, Account.id == Transaction.account_id)
            .where(Account.user_id == user_id)
        ).all()
    )
    holdings = compute_holdings(txs)
    assets = {a.id: a for a in session.exec(select(Asset)).all() if a.id}

    rows: list[CGainRow] = []
    for asset_id, h in holdings.items():
        a = assets.get(asset_id)
        if a is None:
            continue
        threshold = _ltcg_threshold(a.asset_class)
        for fill in h.realized_fills:
            holding_days = (fill.sale_date - fill.purchase_date).days
            row_fy = _fy_for_date(fill.sale_date)
            if fy is not None and row_fy != fy:
                continue
            bucket = "LTCG" if holding_days >= threshold else "STCG"
            rows.append(
                CGainRow(
                    asset_id=asset_id,
                    asset_name=a.name,
                    ticker=a.ticker,
                    asset_class=a.asset_class,
                    sale_date=fill.sale_date,
                    purchase_date=fill.purchase_date,
                    holding_days=holding_days,
                    qty=fill.qty,
                    cost_basis=fill.cost_basis,
                    proceeds=fill.proceeds,
                    gain=fill.gain,
                    bucket=bucket,
                )
            )

    rows.sort(key=lambda r: (r.sale_date, r.asset_id))
    stcg = sum((r.gain for r in rows if r.bucket == "STCG"), Decimal(0))
    ltcg = sum((r.gain for r in rows if r.bucket == "LTCG"), Decimal(0))
    return CGainReport(
        fy=fy or "ALL",
        rows=rows,
        stcg_total=stcg,
        ltcg_total=ltcg,
    )


def _fill_belongs_to_fy(fill: RealizedFill, fy: str) -> bool:
    return _fy_for_date(fill.sale_date) == fy
