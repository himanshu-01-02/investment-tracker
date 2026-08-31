"""Build the grounded PORTFOLIO_CONTEXT payload for the LLM.

Every number here is computed in Python from DB rows so the model never has a
reason (or opportunity) to invent one. Assets are referenced only by
``asset_id`` -- names are included for the LLM to write natural-language
findings, but never PII (email, user id, account names).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from sqlmodel import Session, select

from app.models.asset import Asset
from app.models.enums import Currency, TransactionType
from app.models.transaction import Transaction
from app.services.analytics import (
    _to_inr,
    _user_tx_stmt,
    compute_allocation,
    compute_per_asset_xirr,
    compute_summary,
    enrich_holdings,
    latest_fx_inr,
)

ZERO = Decimal(0)


# LTCG boundary for Indian equity / equity MF, in days.
LTCG_DAYS_EQUITY = 365

# Broad sector guess from AssetClass -- coarse but good enough to correlate
# with news headlines. The LLM is told to treat this as best-effort.
_ASSET_CLASS_TO_SECTOR: dict[str, str] = {
    "equity_in": "Indian equities (broad)",
    "equity_us": "US equities (broad)",
    "etf_in": "Indian broad-market ETF",
    "etf_us": "US broad-market ETF",
    "mf_equity": "Mutual fund (equity)",
    "mf_debt": "Mutual fund (debt)",
    "mf_hybrid": "Mutual fund (hybrid)",
    "gold_etf": "Gold",
    "reit": "REIT / real estate",
}


def _q(x: Decimal | None, places: int = 2) -> float | None:
    if x is None:
        return None
    return float(round(x, places))


def _earliest_buy_date(txs: list[Transaction], asset_id: int) -> date | None:
    buys = [
        t.trade_date
        for t in txs
        if t.asset_id == asset_id
        and t.type in (TransactionType.BUY, TransactionType.SIP, TransactionType.BONUS)
    ]
    return min(buys) if buys else None


def _heuristic_verdict(
    xirr_pct: float | None,
    unreal_pct: float | None,
    weight_pct: float,
) -> str:
    """Deterministic pre-classification the LLM can sanity-check against."""
    if unreal_pct is not None and unreal_pct < -25:
        return "EXIT_CANDIDATE"
    if weight_pct > 20:
        return "TRIM"
    if xirr_pct is not None and xirr_pct < 0:
        return "REVIEW"
    if unreal_pct is not None and unreal_pct < -15:
        return "REVIEW"
    if xirr_pct is not None and xirr_pct < 6:
        return "REVIEW"
    return "KEEP"


def build_portfolio_context(session: Session, *, user_id: int) -> dict[str, Any]:
    """Return a JSON-serialisable dict summarising the user's portfolio.

    Shape (see prompts.py for the contract seen by the LLM):
      {
        "as_of": "YYYY-MM-DD",
        "base_currency": "INR",
        "fx_inr_used": float|null,
        "totals": {...},
        "current_allocation_pct": {"EQUITY": ..., "MF_EQUITY": ..., ...},
        "concentration_top5_pct": float,
        "user_sectors": [...],
        "holdings": [ {asset_id, name, asset_class, weight_pct, xirr_pct,
                       unrealized_pnl_pct, holding_period_days, ...} ]
      }
    """
    summary = compute_summary(session, user_id=user_id)
    enriched, fx_inr = enrich_holdings(session, user_id=user_id)
    per_asset_xirr = compute_per_asset_xirr(session, user_id=user_id)

    total_value = summary.total_value_inr
    total_value_f = float(total_value) if total_value > 0 else 0.0

    # Transactions per asset -- for holding-period / LTCG classification.
    txs = list(session.exec(_user_tx_stmt(user_id)).all())
    today = date.today()

    holdings_out: list[dict[str, Any]] = []
    sectors: set[str] = set()

    for e in enriched:
        if e.asset.id is None:
            continue
        aid = e.asset.id
        ccy: Currency = e.asset.currency

        invested_inr = _to_inr(e.h.total_cost_native, ccy, fx_inr)
        mv_inr = e.market_value_inr
        weight_pct = (
            float(mv_inr) * 100.0 / total_value_f
            if mv_inr is not None and total_value_f > 0
            else 0.0
        )
        unreal_pct: float | None = None
        if invested_inr is not None and invested_inr > 0 and mv_inr is not None:
            unreal_pct = float((mv_inr - invested_inr) / invested_inr * 100)

        xirr_val = per_asset_xirr.get(aid)
        xirr_pct = float(xirr_val * 100) if xirr_val is not None else None

        earliest = _earliest_buy_date(txs, aid)
        holding_days = (today - earliest).days if earliest else 0
        ltcg_eligible = (
            e.asset.asset_class.startswith("equity_") or e.asset.asset_class.startswith("mf_")
        ) and holding_days >= LTCG_DAYS_EQUITY

        verdict_hint = _heuristic_verdict(
            xirr_pct,
            unreal_pct,
            weight_pct,
        )

        sector = _ASSET_CLASS_TO_SECTOR.get(e.asset.asset_class, "other")
        sectors.add(sector)

        holdings_out.append(
            {
                "asset_id": aid,
                "name": e.asset.name,
                "ticker": e.asset.ticker,
                "asset_class": e.asset.asset_class,
                "sector_hint": sector,
                "native_currency": str(ccy),
                "qty": _q(e.h.qty, 4),
                "avg_cost_native": _q(e.h.avg_cost_native, 4),
                "last_price_native": _q(e.last_price_native, 4),
                "invested_inr": _q(invested_inr, 2),
                "market_value_inr": _q(mv_inr, 2),
                "unrealized_pnl_pct": (
                    round(unreal_pct, 2) if unreal_pct is not None else None
                ),
                "weight_pct": round(weight_pct, 2),
                "xirr_pct": round(xirr_pct, 2) if xirr_pct is not None else None,
                "holding_period_days": holding_days,
                "ltcg_eligible": bool(ltcg_eligible),
                "verdict_hint": verdict_hint,
            }
        )

    holdings_out.sort(key=lambda h: h["market_value_inr"] or 0, reverse=True)

    # Allocation dict + top-5 concentration.
    buckets = compute_allocation(session, user_id=user_id, dimension="asset_class")
    total_alloc = sum((b.value_inr for b in buckets), ZERO)
    alloc_pct: dict[str, float] = {}
    if total_alloc > 0:
        for b in buckets:
            alloc_pct[b.label] = float(round(b.value_inr / total_alloc * 100, 2))

    top5 = sum(sorted((h["weight_pct"] for h in holdings_out), reverse=True)[:5])

    return {
        "as_of": today.isoformat(),
        "base_currency": "INR",
        "fx_inr_used": _q(fx_inr, 4),
        "totals": {
            "invested_inr": _q(summary.total_invested_inr, 2),
            "value_inr": _q(summary.total_value_inr, 2),
            "unrealized_pnl_inr": _q(summary.unrealized_pnl_inr, 2),
            "realized_pnl_inr": _q(summary.realized_pnl_inr, 2),
            "dividends_inr": _q(summary.dividends_inr, 2),
            "xirr_pct": (
                round(float(summary.xirr) * 100, 2) if summary.xirr is not None else None
            ),
            "ppf_balance_inr": _q(summary.ppf_balance_inr, 2),
            "gold_value_inr": _q(summary.gold_value_inr, 2),
            "gold_grams": _q(summary.gold_grams, 4),
        },
        "current_allocation_pct": alloc_pct,
        "concentration_top5_pct": round(top5, 2),
        "user_sectors": sorted(sectors),
        "holdings": holdings_out,
        "missing_prices_count": summary.missing_prices,
    }


def flagged_holdings(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Return holdings pre-classified as needing attention.

    Useful for the local heuristic fallback when the LLM is unavailable and
    for tests. Uses the ``verdict_hint`` field written by
    :func:`build_portfolio_context`.
    """
    return [h for h in ctx.get("holdings", []) if h.get("verdict_hint") != "KEEP"]


def sector_weight_pct(ctx: dict[str, Any]) -> dict[str, float]:
    """Sector -> % of total value, aggregated from ``sector_hint``."""
    totals: dict[str, float] = defaultdict(float)
    for h in ctx.get("holdings", []):
        totals[h.get("sector_hint", "other")] += float(h.get("weight_pct") or 0)
    return {k: round(v, 2) for k, v in totals.items()}


__all__ = [
    "build_portfolio_context",
    "flagged_holdings",
    "sector_weight_pct",
]
