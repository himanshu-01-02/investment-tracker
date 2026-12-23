"""Admin routes for manual provider refresh + listing latest data."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.api.deps import AdminUser, CurrentUser, SessionDep
from app.core.config import get_settings
from app.models.asset import Asset
from app.models.market import FxRate, Price
from app.models.user_settings import UserSettings
from app.services.prices.scheduler import (
    PROVIDERS,
    is_provider_running,
    read_last_ok,
    run_provider,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


def _staleness_threshold_seconds(name: str) -> int:
    s = get_settings()
    if name == "fx":
        return s.stale_fx_minutes * 60
    if name == "equity":
        return s.stale_equity_minutes * 60
    if name == "gold":
        return s.stale_gold_minutes * 60
    if name == "amfi":
        return s.stale_amfi_hours * 3600
    return 24 * 3600


async def _run_provider_safe(name: str) -> None:
    """Background-task wrapper: log but never raise."""
    try:
        await run_provider(name)
    except Exception:  # noqa: BLE001
        log.exception("background refresh of %s crashed", name)


class RefreshResponse(BaseModel):
    source: str
    status: str
    prices_upserted: int | None = None
    fx_upserted: int | None = None
    detail: str | None = None
    note: str | None = None


class LatestPrice(BaseModel):
    asset_id: int
    as_of: date
    close_native: Decimal
    currency: str


class LatestFx(BaseModel):
    pair: str
    as_of: date
    rate: Decimal


class ManualPriceRequest(BaseModel):
    asset_id: int
    close_native: Decimal
    as_of: date | None = None


class ManualPriceResponse(BaseModel):
    asset_id: int
    as_of: date
    close_native: Decimal
    currency: str


class ProviderStatus(BaseModel):
    source: str
    last_ok: datetime | None
    age_seconds: int | None
    is_stale: bool
    threshold_seconds: int
    in_progress: bool


class RefreshStatusResponse(BaseModel):
    now: datetime
    providers: list[ProviderStatus]


class AutoRefreshResponse(BaseModel):
    triggered: list[str]
    skipped: list[str]
    in_progress: list[str]


@router.get("/refresh/status", response_model=RefreshStatusResponse)
def refresh_status(session: SessionDep, _user: CurrentUser) -> RefreshStatusResponse:
    now = datetime.now(timezone.utc)
    providers: list[ProviderStatus] = []
    for name in sorted(PROVIDERS.keys()):
        last = read_last_ok(session, name)
        threshold = _staleness_threshold_seconds(name)
        if last is None:
            age: int | None = None
            stale = True
        else:
            age = max(0, int((now - last).total_seconds()))
            stale = age > threshold
        providers.append(
            ProviderStatus(
                source=name,
                last_ok=last,
                age_seconds=age,
                is_stale=stale,
                threshold_seconds=threshold,
                in_progress=is_provider_running(name),
            )
        )
    return RefreshStatusResponse(now=now, providers=providers)


@router.post("/refresh/auto", response_model=AutoRefreshResponse)
async def refresh_auto(
    background: BackgroundTasks,
    session: SessionDep,
    _user: CurrentUser,
) -> AutoRefreshResponse:
    """Kick off background refresh for any stale provider; return immediately.

    Idempotent: if a provider is already running (lock held), it's reported as
    ``in_progress`` and not re-scheduled.
    """
    now = datetime.now(timezone.utc)
    triggered: list[str] = []
    skipped: list[str] = []
    in_progress: list[str] = []

    # FX must run before gold (gold conversion needs latest USDINR). If both
    # are stale, we still fire them as independent tasks — the FX writer
    # commits before the gold reader queries, and even if not, the gold task
    # falls back to the previous FX rate (good enough for the next tick).
    loop = asyncio.get_running_loop()
    for name in sorted(PROVIDERS.keys()):
        if is_provider_running(name):
            in_progress.append(name)
            continue
        last = read_last_ok(session, name)
        threshold = _staleness_threshold_seconds(name)
        stale = last is None or (now - last).total_seconds() > threshold
        if not stale:
            skipped.append(name)
            continue
        # Schedule via FastAPI BackgroundTasks; runs after response is sent.
        # We pass ``loop`` so the worker thread can post the coroutine back to
        # the main event loop where ``asyncio.Lock`` was originally bound.
        background.add_task(_schedule_refresh, name, loop)
        triggered.append(name)
    return AutoRefreshResponse(
        triggered=triggered, skipped=skipped, in_progress=in_progress
    )


def _schedule_refresh(name: str, loop: asyncio.AbstractEventLoop) -> None:
    """Schedule ``_run_provider_safe(name)`` on the main event loop.

    Runs in a worker thread (FastAPI executes sync BackgroundTasks in a
    threadpool), so we use ``run_coroutine_threadsafe`` to hand the coroutine
    back to the main loop where module-level ``asyncio.Lock`` objects are
    bound. We don't wait for completion — the refresh runs in the background.
    """
    try:
        asyncio.run_coroutine_threadsafe(_run_provider_safe(name), loop)
    except Exception:  # noqa: BLE001
        log.exception("failed to schedule background refresh for %s", name)


# NB: this catch-all path is declared AFTER the literal /refresh/auto and
# /refresh/status routes above so FastAPI matches those first.
@router.post("/refresh/{source}", response_model=RefreshResponse)
async def refresh_source(
    source: str, _admin: AdminUser
) -> RefreshResponse:
    if source not in PROVIDERS:
        raise HTTPException(
            status_code=404, detail=f"Unknown source. Available: {sorted(PROVIDERS.keys())}"
        )
    result = await run_provider(source)
    return RefreshResponse.model_validate(result)


@router.get("/prices/latest", response_model=list[LatestPrice])
def latest_prices(session: SessionDep, _user: CurrentUser) -> list[LatestPrice]:
    """One row per asset with the most recent ``as_of``."""
    rows = session.exec(select(Price).order_by(Price.asset_id, Price.as_of.desc())).all()  # type: ignore[union-attr]
    seen: set[int] = set()
    out: list[LatestPrice] = []
    for r in rows:
        if r.asset_id in seen:
            continue
        seen.add(r.asset_id)
        out.append(
            LatestPrice(
                asset_id=r.asset_id,
                as_of=r.as_of,
                close_native=r.close_native,
                currency=r.currency,
            )
        )
    return out


@router.get("/fx/latest", response_model=list[LatestFx])
def latest_fx(session: SessionDep, _user: CurrentUser) -> list[LatestFx]:
    rows = session.exec(select(FxRate).order_by(FxRate.pair, FxRate.as_of.desc())).all()  # type: ignore[union-attr]
    seen: set[str] = set()
    out: list[LatestFx] = []
    for r in rows:
        if r.pair in seen:
            continue
        seen.add(r.pair)
        out.append(LatestFx(pair=r.pair, as_of=r.as_of, rate=r.rate))
    return out


@router.post("/prices/manual", response_model=ManualPriceResponse, status_code=201)
def set_manual_price(
    body: ManualPriceRequest, session: SessionDep, _admin: AdminUser
) -> ManualPriceResponse:
    """Set or override the latest price for one asset (e.g. illiquid stocks Yahoo lacks).

    Also flips ``asset.manual_price`` to True, so the daily yfinance refresh
    leaves this asset alone going forward.
    """
    asset = session.get(Asset, body.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    as_of = body.as_of or date.today()
    if body.close_native < 0:
        raise HTTPException(status_code=422, detail="close_native must be >= 0")
    row = Price(
        asset_id=asset.id,  # type: ignore[arg-type]
        as_of=as_of,
        close_native=body.close_native,
        currency=asset.currency,
    )
    session.merge(row)
    asset.manual_price = True
    session.add(asset)
    session.commit()
    return ManualPriceResponse(
        asset_id=asset.id,  # type: ignore[arg-type]
        as_of=as_of,
        close_native=body.close_native,
        currency=asset.currency,
    )


@router.delete("/prices/manual/{asset_id}", status_code=204)
def clear_manual_price(
    asset_id: int, session: SessionDep, _admin: AdminUser
) -> None:
    """Re-enable yfinance auto-refresh for an asset previously overridden manually.

    Existing stored prices are kept; the next equity refresh will overwrite them.
    """
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.manual_price:
        asset.manual_price = False
        session.add(asset)
        session.commit()


# ---- per-user settings (currently just manual gold spot price) ----


class SettingsRead(BaseModel):
    gold_price_per_gram_inr: Decimal | None = None


class SettingsUpdate(BaseModel):
    gold_price_per_gram_inr: Decimal | None = None


@router.get("/settings", response_model=SettingsRead)
def get_settings(session: SessionDep, user: CurrentUser) -> SettingsRead:
    row = session.get(UserSettings, user.id)
    if row is None:
        return SettingsRead()
    return SettingsRead(gold_price_per_gram_inr=row.gold_price_per_gram_inr)


@router.patch("/settings", response_model=SettingsRead)
def update_settings(
    body: SettingsUpdate, session: SessionDep, user: CurrentUser
) -> SettingsRead:
    if body.gold_price_per_gram_inr is not None and body.gold_price_per_gram_inr < 0:
        raise HTTPException(status_code=422, detail="gold_price_per_gram_inr must be >= 0")
    row = session.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id, gold_price_per_gram_inr=body.gold_price_per_gram_inr)
    else:
        row.gold_price_per_gram_inr = body.gold_price_per_gram_inr
    session.add(row)
    session.commit()
    session.refresh(row)
    return SettingsRead(gold_price_per_gram_inr=row.gold_price_per_gram_inr)


# ---- live market indices for the dashboard ticker bar ----


class MarketIndex(BaseModel):
    symbol: str
    label: str
    value: Decimal | None
    change_pct: float | None
    currency: str


# Symbols sourced from Yahoo Finance.
_TICKER_DEFS: list[tuple[str, str, str, str]] = [
    # (display symbol, label, yfinance symbol, currency)
    ("NIFTY", "NIFTY 50", "^NSEI", "INR"),
    ("SENSEX", "SENSEX", "^BSESN", "INR"),
    ("USDINR", "USD/INR", "INR=X", "INR"),
    ("GOLD", "GOLD (USD/oz)", "GC=F", "USD"),
    ("CRUDE", "CRUDE OIL", "CL=F", "USD"),
]

# Module-level TTL cache (single process; matches scheduler's pattern).
_INDICES_CACHE: dict[str, object] = {"at": None, "data": None}
_INDICES_TTL_SECONDS = 60


def _fetch_index_quote(yf_symbol: str) -> tuple[Decimal | None, float | None]:
    """Sync yfinance call for a single index. Returns (last_close, day_pct)."""
    import yfinance as yf

    try:
        t = yf.Ticker(yf_symbol)
        df = t.history(period="5d", auto_adjust=False)
        if df is None or df.empty:
            return None, None
        last = float(df["Close"].iloc[-1])
        prev = float(df["Close"].iloc[-2]) if len(df) >= 2 else last
        pct = ((last - prev) / prev * 100.0) if prev else 0.0
        return Decimal(str(round(last, 4))), round(pct, 2)
    except Exception:  # noqa: BLE001
        log.exception("failed to fetch %s", yf_symbol)
        return None, None


async def _fetch_all_indices() -> list[MarketIndex]:
    loop = asyncio.get_running_loop()

    async def one(symbol: str, label: str, yf_symbol: str, currency: str) -> MarketIndex:
        value, pct = await loop.run_in_executor(None, _fetch_index_quote, yf_symbol)
        return MarketIndex(
            symbol=symbol, label=label, value=value, change_pct=pct, currency=currency
        )

    results = await asyncio.gather(*[one(*d) for d in _TICKER_DEFS])
    return list(results)


@router.get("/market/indices", response_model=list[MarketIndex])
async def market_indices(_user: CurrentUser) -> list[MarketIndex]:
    """Live-ish market indices for the dashboard ticker bar.

    Cached for ``_INDICES_TTL_SECONDS`` to keep yfinance calls cheap and stay
    well under any rate limits.
    """
    now = datetime.now(timezone.utc)
    cached_at = _INDICES_CACHE.get("at")
    cached_data = _INDICES_CACHE.get("data")
    if (
        isinstance(cached_at, datetime)
        and isinstance(cached_data, list)
        and (now - cached_at).total_seconds() < _INDICES_TTL_SECONDS
    ):
        return cached_data  # type: ignore[return-value]

    data = await _fetch_all_indices()
    _INDICES_CACHE["at"] = now
    _INDICES_CACHE["data"] = data
    return data
