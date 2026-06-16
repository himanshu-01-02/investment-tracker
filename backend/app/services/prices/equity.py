"""Indian equity / ETF price provider via yfinance.

Reads every Asset whose ``asset_class`` is equity-like (EQUITY_IN, ETF_IN,
GOLD_ETF) and has a ticker, derives a Yahoo Finance symbol (``HDFCBANK.NS``,
``GOLDBEES.NS``, ``RELIANCE.BO`` for BSE-only names), and fetches the most
recent close. Failures on individual tickers are tolerated — only an empty
result raises ``ProviderError``.

Yahoo data is delayed ~15 min and may rate-limit; that's acceptable for a
once-a-day end-of-day refresh. For tickers Yahoo doesn't have, use the manual
price endpoint.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from decimal import Decimal

from sqlmodel import Session, select

from app.services.prices import PriceRow, ProviderError, ProviderResult

log = logging.getLogger(__name__)


def _yf_symbol(ticker: str, exchange: str | None, asset_class: "AssetClass | None" = None) -> str:
    from app.models.enums import AssetClass as AC

    if "." in ticker:
        return ticker  # already qualified, e.g. "RELIANCE.NS" / "BRK.B"
    # US tickers (AAPL, MSFT, etc.) take no Yahoo suffix.
    if asset_class in {AC.EQUITY_US, AC.ETF_US}:
        return ticker
    if (exchange or "").upper() == "BSE":
        return f"{ticker}.BO"
    return f"{ticker}.NS"


def _fetch_one(symbol: str) -> tuple[date, Decimal] | None:
    """Sync yfinance call. Returns (as_of, close) or None if no data."""
    import yfinance as yf

    t = yf.Ticker(symbol)
    df = t.history(period="5d", auto_adjust=False)
    if df is None or df.empty:
        return None
    last = df.iloc[-1]
    idx = df.index[-1]
    as_of = idx.date() if hasattr(idx, "date") else idx
    close = Decimal(str(float(last["Close"])))
    return as_of, close


async def fetch_equity_prices(_client=None) -> ProviderResult:
    """Refresh prices for every equity/ETF asset with a ticker.

    The optional client arg is unused (yfinance manages its own HTTP); kept for
    signature-compatibility with the scheduler's ``ProviderFn`` type.
    """
    from app.core import db as db_module
    from app.models.asset import Asset
    from app.models.enums import AssetClass

    eligible = {
        AssetClass.EQUITY_IN,
        AssetClass.EQUITY_US,
        AssetClass.ETF_IN,
        AssetClass.ETF_US,
        AssetClass.GOLD_ETF,
    }
    with Session(db_module.engine) as s:
        assets = [
            a
            for a in s.exec(select(Asset)).all()
            if a.ticker and a.asset_class in eligible and not a.manual_price
        ]

    if not assets:
        return ProviderResult(source="equity_yf", prices=[], notes="no eligible assets")

    rows: list[PriceRow] = []
    failed: list[str] = []
    for a in assets:
        symbol = _yf_symbol(a.ticker or "", a.exchange, a.asset_class)
        try:
            res = await asyncio.to_thread(_fetch_one, symbol)
        except Exception as exc:  # pragma: no cover - tolerated
            log.warning("yfinance failed for %s: %s", symbol, exc)
            failed.append(symbol)
            continue
        if res is None:
            failed.append(symbol)
            continue
        as_of, close = res
        rows.append(PriceRow(as_of=as_of, close_native=close, ticker=a.ticker))

    if not rows:
        raise ProviderError(
            f"No equity prices fetched (tried {len(assets)}). "
            f"First failures: {', '.join(failed[:5])}"
        )

    note = f"{len(rows)} ok"
    if failed:
        note += f", {len(failed)} failed: {', '.join(failed[:5])}"
    return ProviderResult(source="equity_yf", prices=rows, notes=note)
