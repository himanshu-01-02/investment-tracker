"""Pluggable APScheduler that drives daily price/FX refresh.

The scheduler is started in ``main.lifespan`` only when not in a test
environment (controlled by ``settings.scheduler_enabled``). Jobs catch
provider errors and log them — a failed source must never crash the app.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlmodel import Session

from app.core import db as db_module
from app.services.prices import ProviderError, ProviderResult
from app.services.prices.amfi import fetch_amfi_navs
from app.services.prices.equity import fetch_equity_prices
from app.services.prices.fx import fetch_usd_inr
from app.services.prices.gold import fetch_gold_spot
from app.services.prices.persist import persist_provider_result

log = logging.getLogger(__name__)

ProviderFn = Callable[[httpx.AsyncClient], Awaitable[ProviderResult]]

PROVIDERS: dict[str, ProviderFn] = {
    "amfi": lambda c: fetch_amfi_navs(c),
    "fx": lambda c: fetch_usd_inr(c),
    "equity": lambda c: fetch_equity_prices(c),
    "gold": lambda c: fetch_gold_spot(c),
}


async def run_provider(name: str) -> dict[str, int | str]:
    """Run a single provider end-to-end; safe for both scheduler + admin route."""
    fn = PROVIDERS.get(name)
    if fn is None:
        raise ValueError(f"Unknown provider: {name}")
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            result = await fn(client)
        except ProviderError as exc:
            log.warning("provider %s failed: %s", name, exc)
            return {"source": name, "status": "error", "detail": str(exc)}
    with Session(db_module.engine) as session:
        counts = persist_provider_result(session, result)
    log.info("provider %s ok: %s (%s)", name, counts, result.notes or "")
    return {"source": name, "status": "ok", "note": result.notes or "", **counts}


def build_scheduler() -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone="Asia/Kolkata")
    # AMFI publishes around 9–10 PM IST; fetch at 22:30 IST.
    sched.add_job(run_provider, "cron", hour=22, minute=30, args=["amfi"], id="amfi_daily")
    # FX once daily at 06:00 IST (after global rollover).
    sched.add_job(run_provider, "cron", hour=6, minute=0, args=["fx"], id="fx_daily")
    # NSE/BSE close at 15:30 IST; refresh at 18:00 IST to catch settled closes.
    sched.add_job(run_provider, "cron", hour=18, minute=0, args=["equity"], id="equity_daily")
    # Gold spot follows FX + GC=F, so run after both: 19:00 IST.
    sched.add_job(run_provider, "cron", hour=19, minute=0, args=["gold"], id="gold_daily")
    return sched
