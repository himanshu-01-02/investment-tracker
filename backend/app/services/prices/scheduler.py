"""Pluggable APScheduler that drives price/FX refresh.

The scheduler is started in ``main.lifespan`` only when not in a test
environment (controlled by ``settings.scheduler_enabled``). Jobs catch
provider errors and log them — a failed source must never crash the app.

Two trigger modes:

* ``settings.prices_intraday_enabled = True`` (default) — fetch market data
  multiple times per day during typical India market hours.
* ``settings.prices_intraday_enabled = False`` — fall back to one daily fetch
  per source (legacy behaviour).

Each provider also writes a ``prices_last_ok_<name>`` timestamp into
``system_settings`` on success, used by ``/admin/refresh/auto`` to decide
whether to refresh on dashboard load.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlmodel import Session
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core import db as db_module
from app.core.config import get_settings
from app.models.base import utcnow
from app.models.system_setting import SystemSetting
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

# Per-provider locks so an on-demand /admin/refresh call can't collide with
# the scheduled cron firing of the same provider.
_LOCKS: dict[str, asyncio.Lock] = {name: asyncio.Lock() for name in PROVIDERS}

LAST_OK_KEY_PREFIX = "prices_last_ok_"


def last_ok_key(name: str) -> str:
    return f"{LAST_OK_KEY_PREFIX}{name}"


def _write_last_ok(name: str) -> None:
    """Record the success timestamp for a provider in ``system_settings``."""
    ts = utcnow().isoformat()
    with Session(db_module.engine) as s:
        existing = s.get(SystemSetting, last_ok_key(name))
        if existing is None:
            s.add(SystemSetting(key=last_ok_key(name), value=ts, updated_at=utcnow()))
        else:
            existing.value = ts
            existing.updated_at = utcnow()
            s.add(existing)
        s.commit()


def read_last_ok(session: Session, name: str) -> datetime | None:
    """Return the last successful fetch time for a provider, or ``None``."""
    row = session.get(SystemSetting, last_ok_key(name))
    if row is None:
        return None
    try:
        dt = datetime.fromisoformat(row.value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


async def run_provider(name: str) -> dict[str, int | str]:
    """Run a single provider end-to-end; safe for both scheduler + admin route.

    Acquires the per-provider lock so concurrent invocations (e.g. cron + admin
    button) serialize. Retries transient failures via tenacity. On success,
    records ``prices_last_ok_<name>`` in ``system_settings``.
    """
    fn = PROVIDERS.get(name)
    if fn is None:
        raise ValueError(f"Unknown provider: {name}")

    lock = _LOCKS[name]
    async with lock:
        started = time.monotonic()
        try:
            result = await _fetch_with_retries(name, fn)
        except ProviderError as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            log.warning(
                "provider %s failed after %d ms: %s", name, duration_ms, exc
            )
            return {"source": name, "status": "error", "detail": str(exc)}

        with Session(db_module.engine) as session:
            counts = persist_provider_result(session, result)
        _write_last_ok(name)
        duration_ms = int((time.monotonic() - started) * 1000)
        log.info(
            "provider %s ok in %d ms: %s (%s)",
            name,
            duration_ms,
            counts,
            result.notes or "",
        )
        return {"source": name, "status": "ok", "note": result.notes or "", **counts}


async def _fetch_with_retries(name: str, fn: ProviderFn) -> ProviderResult:
    """Run ``fn`` with up to 3 attempts on transient errors."""
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, ProviderError)),
        reraise=True,
    ):
        with attempt:
            async with httpx.AsyncClient(timeout=60.0) as client:
                try:
                    return await fn(client)
                except ProviderError:
                    log.info(
                        "provider %s attempt %d/3 failed; retrying",
                        name,
                        attempt.retry_state.attempt_number,
                    )
                    raise
    raise ProviderError(f"provider {name} exhausted retries")


def is_provider_running(name: str) -> bool:
    """True if the per-provider lock is currently held (fetch in flight)."""
    lock = _LOCKS.get(name)
    return lock is not None and lock.locked()


def build_scheduler() -> AsyncIOScheduler:
    """Build (but don't start) the APScheduler instance.

    Every job uses ``coalesce=True`` + a 5-minute misfire grace so missed fires
    don't pile up after sleep/restart, and so a slow run won't cause the next
    tick to queue behind it.
    """
    settings = get_settings()
    sched = AsyncIOScheduler(timezone="Asia/Kolkata")
    job_defaults: dict[str, object] = {
        "coalesce": True,
        "misfire_grace_time": 300,
        "max_instances": 1,
    }

    if settings.prices_intraday_enabled:
        # USDINR — hourly, every day at HH:05.
        sched.add_job(
            run_provider,
            CronTrigger(minute=5, timezone="Asia/Kolkata"),
            args=["fx"],
            id="fx_hourly",
            **job_defaults,
        )
        # NSE/BSE equities — every 30 min Mon–Fri, 09:00–15:59 IST,
        # plus a settled close fetch at 18:00 IST.
        sched.add_job(
            run_provider,
            CronTrigger(
                day_of_week="mon-fri",
                hour="9-15",
                minute="*/30",
                timezone="Asia/Kolkata",
            ),
            args=["equity"],
            id="equity_intraday",
            **job_defaults,
        )
        sched.add_job(
            run_provider,
            CronTrigger(
                day_of_week="mon-fri", hour=18, minute=0, timezone="Asia/Kolkata"
            ),
            args=["equity"],
            id="equity_close",
            **job_defaults,
        )
        # Gold spot — hourly, every day at HH:20 (after FX has had a chance
        # to refresh at HH:05; gold conversion needs the latest USDINR).
        sched.add_job(
            run_provider,
            CronTrigger(minute=20, timezone="Asia/Kolkata"),
            args=["gold"],
            id="gold_hourly",
            **job_defaults,
        )
    else:
        # Legacy single-shot daily schedule.
        sched.add_job(
            run_provider,
            CronTrigger(hour=6, minute=0, timezone="Asia/Kolkata"),
            args=["fx"],
            id="fx_daily",
            **job_defaults,
        )
        sched.add_job(
            run_provider,
            CronTrigger(hour=18, minute=0, timezone="Asia/Kolkata"),
            args=["equity"],
            id="equity_daily",
            **job_defaults,
        )
        sched.add_job(
            run_provider,
            CronTrigger(hour=19, minute=0, timezone="Asia/Kolkata"),
            args=["gold"],
            id="gold_daily",
            **job_defaults,
        )

    # AMFI publishes once a day around 21:00–22:00 IST; daily fetch is enough
    # in both modes.
    sched.add_job(
        run_provider,
        CronTrigger(hour=22, minute=30, timezone="Asia/Kolkata"),
        args=["amfi"],
        id="amfi_daily",
        **job_defaults,
    )
    return sched
