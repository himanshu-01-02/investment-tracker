"""Admin routes for manual provider refresh + listing latest data."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.asset import Asset
from app.models.market import FxRate, Price
from app.models.user_settings import UserSettings
from app.services.prices.scheduler import PROVIDERS, run_provider

router = APIRouter(prefix="/admin", tags=["admin"])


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


@router.post("/refresh/{source}", response_model=RefreshResponse)
async def refresh_source(
    source: str, _user: CurrentUser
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
    body: ManualPriceRequest, session: SessionDep, _user: CurrentUser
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
    asset_id: int, session: SessionDep, _user: CurrentUser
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
