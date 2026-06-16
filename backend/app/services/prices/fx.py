"""USD/INR FX provider via exchangerate.host.

Free, unlimited, no API key. Endpoint: ``https://api.exchangerate.host/latest``
with ``base=USD`` and ``symbols=INR``.

Response shape:
    {"success": true, "base": "USD", "date": "2024-01-15", "rates": {"INR": 83.123}}
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import httpx

from app.services.prices import FxRow, ProviderError, ProviderResult

LATEST_URL = "https://api.exchangerate.host/latest"


async def fetch_usd_inr(
    client: httpx.AsyncClient | None = None, *, timeout: float = 30.0
) -> ProviderResult:
    own = client is None
    client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await client.get(LATEST_URL, params={"base": "USD", "symbols": "INR"})
        resp.raise_for_status()
        body = resp.json()
    except httpx.HTTPError as exc:
        raise ProviderError(f"FX fetch failed: {exc}") from exc
    finally:
        if own:
            await client.aclose()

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
        source="exchangerate.host",
        fx=[FxRow(as_of=as_of, pair="USDINR", rate=rate)],
    )
