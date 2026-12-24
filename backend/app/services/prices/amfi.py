"""AMFI mutual-fund NAV provider.

Source: https://www.amfiindia.com/spages/NAVAll.txt — pipe-delimited daily NAV
file for every active Indian mutual fund scheme. ~4 MB. Free, public, no key.

Format (header + repeated section blocks):
    <empty>
    Open Ended Schemes(Equity Scheme - ...)
    AMC Name
    Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date
    119551;INF209KB1Z37;INF209KB1Z45;Aditya Birla...;124.5678;15-Jan-2024
    ...
We extract one PriceRow per scheme using the **growth-option ISIN** when present
(falling back to the dividend-payout ISIN), and the latest NAV on its row.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx

from app.services.prices import PriceRow, ProviderError, ProviderResult

NAV_URL = "https://www.amfiindia.com/spages/NAVAll.txt"


def parse_amfi_navs(text: str) -> list[PriceRow]:
    rows: list[PriceRow] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or ";" not in line:
            continue
        parts = line.split(";")
        # Data rows have 6 columns (code;isin;isin;name;nav;date) or, since
        # AMFI split out plan/option, 8 (code;isin;isin;name;plan;option;nav;date).
        # Metadata/header rows have fewer.
        if len(parts) >= 8:
            scheme_code, isin_growth, isin_reinv = parts[:3]
            nav_str, date_str = parts[6], parts[7]
        elif len(parts) >= 6:
            scheme_code, isin_growth, isin_reinv, _name, nav_str, date_str = parts[:6]
        else:
            continue
        if not scheme_code.strip().isdigit():
            continue  # skip the column-header line
        # AMFI writes "-" for a missing ISIN.
        isin = next(
            (i.strip() for i in (isin_growth, isin_reinv) if i.strip() not in ("", "-")), None
        )
        if not isin:
            continue
        try:
            nav = Decimal(nav_str.strip())
        except InvalidOperation:
            continue
        try:
            as_of = datetime.strptime(date_str.strip(), "%d-%b-%Y").date()
        except ValueError:
            continue
        rows.append(
            PriceRow(
                as_of=as_of,
                close_native=nav,
                isin=isin,
                ticker=scheme_code.strip() or None,
            )
        )
    return rows


async def fetch_amfi_navs(
    client: httpx.AsyncClient | None = None, *, timeout: float = 60.0
) -> ProviderResult:
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=timeout)
    try:
        resp = await client.get(NAV_URL, follow_redirects=True)
        resp.raise_for_status()
        text = resp.text
    except httpx.HTTPError as exc:
        raise ProviderError(f"AMFI fetch failed: {exc}") from exc
    finally:
        if own_client:
            await client.aclose()

    rows = parse_amfi_navs(text)
    if not rows:
        raise ProviderError("AMFI response parsed to zero rows; format may have changed")
    return ProviderResult(source="amfi", prices=rows, notes=f"{len(rows)} schemes")
