"""Gold spot price provider.

Pulls the latest USD/oz close for ``GC=F`` (COMEX gold futures) via yfinance,
converts to INR/gram using the most recent ``USDINR`` row in ``fx_rates``, and
writes the result to ``system_settings.gold_spot_inr_per_gram``.

Per-user manual overrides on ``user_settings.gold_price_per_gram_inr`` still
take precedence in :func:`app.services.analytics.compute_gold_summary`.
"""

from __future__ import annotations

import asyncio
import logging
from decimal import Decimal

from sqlmodel import Session, select

from app.models.base import utcnow
from app.models.market import FxRate
from app.models.system_setting import SystemSetting
from app.services.prices import ProviderError, ProviderResult
from app.services.prices.fx import fetch_usd_inr
from app.services.prices.persist import persist_provider_result

log = logging.getLogger(__name__)

GOLD_TICKER = "GC=F"
GRAMS_PER_TROY_OZ = Decimal("31.1034768")


def _fetch_gc_close() -> Decimal | None:
    """Sync yfinance call. Returns last close in USD/oz or None."""
    import yfinance as yf

    t = yf.Ticker(GOLD_TICKER)
    df = t.history(period="5d", auto_adjust=False)
    if df is None or df.empty:
        return None
    last = df.iloc[-1]
    return Decimal(str(float(last["Close"])))


async def _ensure_usdinr(client) -> None:
    """Fetch + persist USDINR if no row exists yet.

    Lets ``/admin/refresh/gold`` succeed on a fresh DB without requiring the
    caller to invoke FX first.
    """
    from app.core import db as db_module

    with Session(db_module.engine) as s:
        existing = s.exec(
            select(FxRate).where(FxRate.pair == "USDINR").order_by(FxRate.as_of.desc())
        ).first()
        if existing is not None:
            return

    log.info("no USDINR row found — bootstrapping FX before gold conversion")
    fx_result = await fetch_usd_inr(client)
    with Session(db_module.engine) as s:
        persist_provider_result(s, fx_result)


async def fetch_gold_spot(client=None) -> ProviderResult:
    """Refresh the global gold spot price (₹/g).

    If no USDINR row exists yet, this transparently runs the FX provider
    first so a freshly-bootstrapped instance can compute gold on the very
    first refresh.
    """
    from app.core import db as db_module

    await _ensure_usdinr(client)

    try:
        usd_per_oz = await asyncio.to_thread(_fetch_gc_close)
    except Exception as exc:  # pragma: no cover - tolerated
        raise ProviderError(f"yfinance gold fetch failed: {exc}") from exc
    if usd_per_oz is None:
        raise ProviderError("yfinance returned no gold history")

    with Session(db_module.engine) as s:
        fx = s.exec(
            select(FxRate).where(FxRate.pair == "USDINR").order_by(FxRate.as_of.desc())
        ).first()
        if fx is None:
            raise ProviderError(
                "USDINR fetch failed; cannot convert gold spot to INR"
            )
        usdinr = Decimal(str(fx.rate))
        inr_per_gram = (usd_per_oz * usdinr) / GRAMS_PER_TROY_OZ
        # quantize to 2 dp for storage
        inr_per_gram = inr_per_gram.quantize(Decimal("0.01"))

        existing = s.get(SystemSetting, "gold_spot_inr_per_gram")
        if existing is None:
            s.add(
                SystemSetting(
                    key="gold_spot_inr_per_gram",
                    value=str(inr_per_gram),
                    updated_at=utcnow(),
                )
            )
        else:
            existing.value = str(inr_per_gram)
            existing.updated_at = utcnow()
            s.add(existing)
        s.commit()

    log.info(
        "gold spot refreshed: %s USD/oz × %s USDINR / %s g = ₹%s/g",
        usd_per_oz,
        usdinr,
        GRAMS_PER_TROY_OZ,
        inr_per_gram,
    )
    return ProviderResult(
        source="gold_yf",
        notes=f"₹{inr_per_gram}/g (from {usd_per_oz} USD/oz × {usdinr})",
    )
