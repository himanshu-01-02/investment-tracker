"""USD/INR FX provider.

Primary: ``api.frankfurter.app`` — free, unlimited, no API key, ECB-backed
rates published on business days. Endpoint::

    https://api.frankfurter.app/latest?from=USD&to=INR

Response shape::

    {"amount": 1.0, "base": "USD", "date": "2024-06-14", "rates": {"INR": 83.5}}

Fallback: yfinance ``INR=X`` (USD→INR FX pair). Used only if the HTTP call
fails or returns an unusable payload — e.g. on weekends/holidays when ECB
hasn't published, or when frankfurter is briefly unreachable.

The previous provider (``api.exchangerate.host``) started requiring a paid
API access key in mid-2024, which is why it was replaced.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime
from decimal import Decimal

import httpx

from app.services.prices import FxRow, ProviderError, ProviderResult

log = logging.getLogger(__name__)

LATEST_URL = "https://api.frankfurter.app/latest"


def _fetch_yf_usdinr() -> tuple[date, Decimal] | None:
    """Sync yfinance fallback. Returns (date, rate) or None."""
    import yfinance as yf

    t = yf.Ticker("INR=X")
    df = t.history(period="5d", auto_adjust=False)
    if df is None or df.empty:
        return None
    last_idx = df.index[-1]
    as_of = last_idx.date() if hasattr(last_idx, "date") else date.today()
    rate = Decimal(str(float(df.iloc[-1]["Close"])))
    return as_of, rate


async def _try_frankfurter(client: httpx.AsyncClient) -> ProviderResult:
    resp = await client.get(LATEST_URL, params={"from": "USD", "to": "INR"})
    resp.raise_for_status()
    body = resp.json()
    rate_raw = body.get("rates", {}).get("INR")
    date_raw = body.get("date")
    if rate_raw is None or date_raw is None:
        raise ProviderError(f"Unexpected FX payload: {body}")
    try:
        as_of: date = datetime.strptime(date_raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ProviderError(f"Bad date in FX response: {date_raw!r}") from exc
    rate = Decimal(str(rate_raw))
    return ProviderResult(
        source="frankfurter",
        fx=[FxRow(as_of=as_of, pair="USDINR", rate=rate)],
    )


async def fetch_usd_inr(
    client: httpx.AsyncClient | None = None, *, timeout: float = 30.0
) -> ProviderResult:
    own = client is None
    client = client or httpx.AsyncClient(timeout=timeout)
    try:
        try:
            return await _try_frankfurter(client)
        except (httpx.HTTPError, ProviderError) as exc:
            log.warning("frankfurter FX failed (%s); falling back to yfinance INR=X", exc)
            try:
                yf_result = await asyncio.to_thread(_fetch_yf_usdinr)
            except Exception as fb_exc:  # noqa: BLE001
                raise ProviderError(
                    f"FX fetch failed: frankfurter={exc}; yfinance={fb_exc}"
                ) from fb_exc
            if yf_result is None:
                raise ProviderError(
                    f"FX fetch failed: frankfurter={exc}; yfinance returned no data"
                ) from exc
            as_of, rate = yf_result
            return ProviderResult(
                source="yfinance_inrx",
                fx=[FxRow(as_of=as_of, pair="USDINR", rate=rate)],
            )
    finally:
        if own:
            await client.aclose()
