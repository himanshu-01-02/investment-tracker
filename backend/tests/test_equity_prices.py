"""Tests for the equity (yfinance) price provider + manual price override."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.asset import Asset
from app.models.enums import AssetClass, Currency
from app.services.prices import PriceRow
from app.services.prices.equity import _yf_symbol, fetch_equity_prices


def test_yf_symbol_defaults_to_nse() -> None:
    assert _yf_symbol("HDFCBANK", None) == "HDFCBANK.NS"
    assert _yf_symbol("HDFCBANK", "NSE") == "HDFCBANK.NS"
    assert _yf_symbol("GOLDBEES", "") == "GOLDBEES.NS"


def test_yf_symbol_uses_bo_for_bse() -> None:
    assert _yf_symbol("CMMIPL", "BSE") == "CMMIPL.BO"


def test_yf_symbol_preserves_qualified_ticker() -> None:
    assert _yf_symbol("RELIANCE.NS", "NSE") == "RELIANCE.NS"


def test_yf_symbol_no_suffix_for_us_equity() -> None:
    # Vested-style US tickers must hit Yahoo as bare "AAPL", not "AAPL.NS".
    assert _yf_symbol("AAPL", None, AssetClass.EQUITY_US) == "AAPL"
    assert _yf_symbol("MSFT", "NASDAQ", AssetClass.EQUITY_US) == "MSFT"
    assert _yf_symbol("VOO", None, AssetClass.ETF_US) == "VOO"


@pytest.mark.asyncio
async def test_fetch_equity_prices_includes_us_assets(session) -> None:
    aapl = Asset(
        ticker="AAPL", name="Apple Inc.",
        asset_class=AssetClass.EQUITY_US, currency=Currency.USD,
    )
    inr = Asset(
        ticker="HDFCBANK", name="HDFC Bank",
        asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
    )
    session.add(aapl)
    session.add(inr)
    session.commit()

    calls: list[str] = []

    def fake_fetch(symbol: str):
        calls.append(symbol)
        return date(2024, 1, 15), Decimal("190.25")

    with patch("app.services.prices.equity._fetch_one", side_effect=fake_fetch):
        result = await fetch_equity_prices()

    assert sorted(calls) == ["AAPL", "HDFCBANK.NS"]
    tickers = {p.ticker for p in result.prices}
    assert tickers == {"AAPL", "HDFCBANK"}


@pytest.mark.asyncio
async def test_fetch_equity_prices_skips_non_equity_assets(session) -> None:
    # An MF asset must NOT trigger a yfinance call.
    mf = Asset(
        isin="INF209KB1Z37", ticker="ABCBLU", name="ABC Bluechip",
        asset_class=AssetClass.MF_EQUITY, currency=Currency.INR,
    )
    eq = Asset(
        ticker="HDFCBANK", name="HDFC Bank",
        asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
    )
    session.add(mf)
    session.add(eq)
    session.commit()

    calls: list[str] = []

    def fake_fetch(symbol: str):
        calls.append(symbol)
        return date(2024, 1, 15), Decimal("1500.50")

    with patch("app.services.prices.equity._fetch_one", side_effect=fake_fetch):
        result = await fetch_equity_prices()

    assert calls == ["HDFCBANK.NS"]
    assert result.source == "equity_yf"
    assert len(result.prices) == 1
    assert result.prices[0].ticker == "HDFCBANK"
    assert result.prices[0].close_native == Decimal("1500.50")


@pytest.mark.asyncio
async def test_fetch_equity_prices_tolerates_individual_failures(session) -> None:
    a1 = Asset(ticker="HDFCBANK", name="HDFC Bank",
               asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    a2 = Asset(ticker="GOLDBEES", name="Gold BeES",
               asset_class=AssetClass.GOLD_ETF, currency=Currency.INR)
    a3 = Asset(ticker="OBSCURE", name="Delisted Co",
               asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    session.add(a1)
    session.add(a2)
    session.add(a3)
    session.commit()

    def fake_fetch(symbol: str):
        if symbol == "OBSCURE.NS":
            return None  # yfinance returned empty
        return date(2024, 1, 15), Decimal("100")

    with patch("app.services.prices.equity._fetch_one", side_effect=fake_fetch):
        result = await fetch_equity_prices()

    tickers = sorted(r.ticker for r in result.prices)
    assert tickers == ["GOLDBEES", "HDFCBANK"]
    assert "1 failed" in (result.notes or "")


@pytest.mark.asyncio
async def test_fetch_equity_prices_raises_when_all_fail(session) -> None:
    from app.services.prices import ProviderError

    a = Asset(ticker="GHOST", name="Ghost",
              asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    session.add(a)
    session.commit()

    with patch("app.services.prices.equity._fetch_one", return_value=None):
        with pytest.raises(ProviderError):
            await fetch_equity_prices()


@pytest.mark.asyncio
async def test_fetch_equity_prices_returns_empty_when_no_assets(session) -> None:
    result = await fetch_equity_prices()
    assert result.prices == []
    assert "no eligible" in (result.notes or "")


@pytest.mark.asyncio
async def test_run_provider_equity_persists_prices(session) -> None:
    from app.services.prices.scheduler import run_provider

    eq = Asset(
        ticker="HDFCBANK", name="HDFC Bank",
        asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
    )
    session.add(eq)
    session.commit()

    fake_result_rows = [
        PriceRow(as_of=date(2024, 1, 15), close_native=Decimal("1500"), ticker="HDFCBANK"),
    ]

    async def fake_fetch(_client=None):
        from app.services.prices import ProviderResult
        return ProviderResult(source="equity_yf", prices=fake_result_rows, notes="1 ok")

    with patch("app.services.prices.scheduler.fetch_equity_prices", side_effect=fake_fetch):
        result = await run_provider("equity")

    assert result["status"] == "ok"
    assert result["prices_upserted"] == 1


# -------- manual price endpoint --------

def _auth_client() -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    client.__enter__()
    client.post(
        "/api/v1/auth/register",
        json={"email": "px@example.com", "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "px@example.com", "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


def test_manual_price_creates_row() -> None:
    client, h = _auth_client()
    try:
        # Need an asset; create via transaction (asset auto-created by importer/manual).
        # Simpler: insert directly via the DB session used by the app.
        from app.core import db as db_module
        from sqlmodel import Session
        with Session(db_module.engine) as s:
            a = Asset(ticker="CMMIPL", name="CMMIPL",
                      asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
            s.add(a)
            s.commit()
            s.refresh(a)
            asset_id = a.id

        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": asset_id, "close_native": "250.75"},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["asset_id"] == asset_id
        assert body["currency"] == "INR"
        assert Decimal(body["close_native"]) == Decimal("250.75")
        assert body["as_of"] == date.today().isoformat()

        # And it shows up in latest prices
        r2 = client.get("/api/v1/admin/prices/latest", headers=h)
        assert r2.status_code == 200
        assert any(row["asset_id"] == asset_id for row in r2.json())
    finally:
        client.__exit__(None, None, None)


def test_manual_price_404_for_unknown_asset() -> None:
    client, h = _auth_client()
    try:
        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": 99999, "close_native": "100"},
        )
        assert r.status_code == 404
    finally:
        client.__exit__(None, None, None)


def test_manual_price_rejects_negative() -> None:
    client, h = _auth_client()
    try:
        from app.core import db as db_module
        from sqlmodel import Session
        with Session(db_module.engine) as s:
            a = Asset(ticker="X", name="X",
                      asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
            s.add(a)
            s.commit()
            asset_id = a.id

        # Zero is allowed (write-off case for delisted stocks).
        r0 = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": asset_id, "close_native": "0"},
        )
        assert r0.status_code == 201

        # Negative is still rejected.
        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": asset_id, "close_native": "-1"},
        )
        assert r.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_manual_price_requires_auth() -> None:
    client = TestClient(app)
    client.__enter__()
    try:
        r = client.post(
            "/api/v1/admin/prices/manual",
            json={"asset_id": 1, "close_native": "100"},
        )
        assert r.status_code == 401
    finally:
        client.__exit__(None, None, None)


# -------- manual_price flag interaction --------

@pytest.mark.asyncio
async def test_fetch_equity_skips_assets_with_manual_price(session) -> None:
    auto = Asset(ticker="HDFCBANK", name="HDFC Bank",
                 asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
                 manual_price=False)
    overridden = Asset(ticker="CMMIPL", name="CMMIPL",
                       asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
                       manual_price=True)
    session.add(auto)
    session.add(overridden)
    session.commit()

    calls: list[str] = []

    def fake_fetch(symbol: str):
        calls.append(symbol)
        return date(2024, 1, 15), Decimal("100")

    with patch("app.services.prices.equity._fetch_one", side_effect=fake_fetch):
        result = await fetch_equity_prices()

    assert calls == ["HDFCBANK.NS"]  # CMMIPL was skipped
    assert {r.ticker for r in result.prices} == {"HDFCBANK"}


def test_setting_manual_price_flips_flag_on_asset() -> None:
    client, h = _auth_client()
    try:
        from app.core import db as db_module
        from sqlmodel import Session
        with Session(db_module.engine) as s:
            a = Asset(ticker="CMMIPL", name="CMMIPL",
                      asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
            s.add(a)
            s.commit()
            s.refresh(a)
            asset_id = a.id
            assert a.manual_price is False

        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": asset_id, "close_native": "245.30"},
        )
        assert r.status_code == 201

        with Session(db_module.engine) as s:
            a = s.get(Asset, asset_id)
            assert a is not None
            assert a.manual_price is True
    finally:
        client.__exit__(None, None, None)


def test_clear_manual_price_unflips_flag() -> None:
    client, h = _auth_client()
    try:
        from app.core import db as db_module
        from sqlmodel import Session
        with Session(db_module.engine) as s:
            a = Asset(ticker="CMMIPL", name="CMMIPL",
                      asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
                      manual_price=True)
            s.add(a)
            s.commit()
            s.refresh(a)
            asset_id = a.id

        r = client.delete(f"/api/v1/admin/prices/manual/{asset_id}", headers=h)
        assert r.status_code == 204

        with Session(db_module.engine) as s:
            a = s.get(Asset, asset_id)
            assert a is not None
            assert a.manual_price is False
    finally:
        client.__exit__(None, None, None)


def test_clear_manual_price_404_for_unknown() -> None:
    client, h = _auth_client()
    try:
        r = client.delete("/api/v1/admin/prices/manual/99999", headers=h)
        assert r.status_code == 404
    finally:
        client.__exit__(None, None, None)


def test_holdings_endpoint_exposes_latest_price_and_manual_flag() -> None:
    """End-to-end: BUY 10 @ 100, set manual price 150, /holdings shows it."""
    client, h = _auth_client()
    try:
        # Create account + asset + buy via API
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Z", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        a = client.post(
            "/api/v1/assets",
            json={
                "ticker": "CMMIPL",
                "name": "CMMIPL",
                "asset_class": "equity_in",
                "currency": "INR",
            },
            headers=h,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"], "asset_id": a["id"],
                "type": "BUY", "trade_date": "2024-01-01",
                "qty": "10", "price_native": "100",
            },
            headers=h,
        )

        # Set manual price.
        client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": a["id"], "close_native": "150"},
        )

        items = client.get("/api/v1/holdings", headers=h).json()["items"]
        assert len(items) == 1
        item = items[0]
        assert item["asset_id"] == a["id"]
        assert Decimal(item["latest_price_native"]) == Decimal("150")
        assert item["manual_price"] is True
        assert item["latest_price_as_of"] == date.today().isoformat()
    finally:
        client.__exit__(None, None, None)
