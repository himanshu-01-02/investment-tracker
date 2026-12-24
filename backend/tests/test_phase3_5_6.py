"""Tests for Phase 3 (price providers + scheduler) and Phase 5 (analytics)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest

from app.services.prices.amfi import fetch_amfi_navs, parse_amfi_navs
from app.services.prices.scheduler import run_provider


SAMPLE_NAV_TXT = """\
Open Ended Schemes(Equity Scheme - Large Cap Fund)
ABC AMC Ltd
Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date
119551;INF209KB1Z37;INF209KB1Z45;ABC Bluechip Fund - Growth;124.5678;15-Jan-2024
119552;INF209KB1Z53;;ABC Bluechip Fund - Direct Growth;130.1234;15-Jan-2024

Open Ended Schemes(Debt Scheme - Liquid Fund)
ABC AMC Ltd
Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date
119553;INF209KB1Z61;;ABC Liquid Fund - Growth;1024.5000;15-Jan-2024
"""


def test_amfi_parse_extracts_growth_isins() -> None:
    rows = parse_amfi_navs(SAMPLE_NAV_TXT)
    assert len(rows) == 3
    isins = {r.isin for r in rows}
    assert isins == {"INF209KB1Z37", "INF209KB1Z53", "INF209KB1Z61"}
    r0 = next(r for r in rows if r.isin == "INF209KB1Z37")
    assert r0.close_native == Decimal("124.5678")
    assert r0.as_of == date(2024, 1, 15)


# Current NAVAll layout: plan and option split into their own columns.
SAMPLE_NAV_TXT_V2 = """\
Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Equity Scheme - Mid Cap Fund)
118989;INF179K01XQ0;-;HDFC Mid Cap Fund;Direct Plan;Growth Option;233.24;23-Dec-2026
118988;-;INF179K01XP2;HDFC Mid Cap Fund;Direct Plan;IDCW Option;82.819;23-Dec-2026
"""


def test_amfi_parse_handles_plan_option_columns() -> None:
    rows = {r.isin: r for r in parse_amfi_navs(SAMPLE_NAV_TXT_V2)}
    assert set(rows) == {"INF179K01XQ0", "INF179K01XP2"}  # "-" is not an ISIN
    assert rows["INF179K01XQ0"].close_native == Decimal("233.24")
    assert rows["INF179K01XQ0"].as_of == date(2026, 12, 23)
    assert rows["INF179K01XQ0"].ticker == "118989"


def test_amfi_parse_skips_header_and_garbage() -> None:
    bad = "garbage line with no semicolons\nfoo;bar;baz\n"
    assert parse_amfi_navs(bad) == []


@pytest.mark.asyncio
async def test_run_provider_amfi_persists_only_known_assets(session) -> None:
    # Pre-create an asset with one of the sample ISINs.
    from app.models.asset import Asset
    from app.models.enums import AssetClass, Currency

    a = Asset(
        isin="INF209KB1Z37",
        ticker="ABC-BLUECHIP",
        name="ABC Bluechip",
        asset_class=AssetClass.MF_EQUITY,
        currency=Currency.INR,
    )
    session.add(a)
    session.commit()

    mock_resp = AsyncMock()
    mock_resp.text = SAMPLE_NAV_TXT
    mock_resp.raise_for_status = lambda: None

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_resp)):
        result = await run_provider("amfi")
    assert result["status"] == "ok"
    # Only the matching ISIN should have been upserted (1 row).
    assert result["prices_upserted"] == 1


@pytest.mark.asyncio
async def test_run_provider_amfi_persists_by_ticker_when_isin_missing(session) -> None:
    # Pre-create an asset with AMFI scheme code as ticker and no ISIN.
    from app.models.asset import Asset
    from app.models.enums import AssetClass, Currency

    a = Asset(
        ticker="119551",
        name="ABC Bluechip",
        asset_class=AssetClass.MF_EQUITY,
        currency=Currency.INR,
    )
    session.add(a)
    session.commit()

    mock_resp = AsyncMock()
    mock_resp.text = SAMPLE_NAV_TXT
    mock_resp.raise_for_status = lambda: None

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_resp)):
        result = await run_provider("amfi")
    assert result["status"] == "ok"
    assert result["prices_upserted"] == 1


@pytest.mark.asyncio
async def test_fetch_amfi_navs_follows_redirects() -> None:
    mock_resp = AsyncMock()
    mock_resp.raise_for_status = lambda: None
    mock_resp.text = SAMPLE_NAV_TXT

    async def fake_get(url, follow_redirects=False):
        assert url == "https://www.amfiindia.com/spages/NAVAll.txt"
        assert follow_redirects is True
        return mock_resp

    with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=fake_get)):
        result = await fetch_amfi_navs()

    assert result.source == "amfi"
    assert len(result.prices) == 3


@pytest.mark.asyncio
async def test_run_provider_unknown_raises() -> None:
    with pytest.raises(ValueError):
        await run_provider("nonexistent-source")


# -------- analytics --------

def test_summary_with_no_data_is_zero(session, user) -> None:
    from app.services.analytics import compute_summary

    s = compute_summary(session, user_id=user.id)
    assert s.total_invested_inr == Decimal(0)
    assert s.total_value_inr == Decimal(0)
    assert s.xirr is None


def test_summary_with_holdings_and_prices(session, user) -> None:
    """End-to-end: account → asset → BUYs → latest price → enriched summary + XIRR."""
    from datetime import datetime

    from app.models.account import Account
    from app.models.asset import Asset
    from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
    from app.models.market import Price
    from app.models.transaction import Transaction
    from app.services.analytics import compute_summary

    acc = Account(name="Z", broker_type=BrokerType.ZERODHA_DEMAT, currency=Currency.INR, user_id=user.id)
    session.add(acc)
    session.commit()
    a = Asset(
        ticker="REL", name="Reliance",
        asset_class=AssetClass.EQUITY_IN, currency=Currency.INR,
    )
    session.add(a)
    session.commit()
    today = date.today()
    # Bought 100 @ 1000 a year ago, total cost 100,000.
    session.add(
        Transaction(
            account_id=acc.id, asset_id=a.id, type=TransactionType.BUY,
            trade_date=today - timedelta(days=400),
            qty=Decimal(100), price_native=Decimal(1000), native_currency=Currency.INR,
        )
    )
    # Latest price 1500 → mv 150,000, unrealized +50,000
    session.add(Price(asset_id=a.id, as_of=today, close_native=Decimal(1500), currency=Currency.INR))
    session.commit()

    s = compute_summary(session, user_id=user.id)
    assert s.total_invested_inr == Decimal(100000)
    assert s.total_value_inr == Decimal(150000)
    assert s.unrealized_pnl_inr == Decimal(50000)
    assert s.missing_prices == 0
    assert s.xirr is not None
    assert s.xirr > Decimal("0.10")  # >10% annualized for a +50% in ~400 days


def test_allocation_by_asset_class(session, user) -> None:
    from app.models.account import Account
    from app.models.asset import Asset
    from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
    from app.models.market import Price
    from app.models.transaction import Transaction
    from app.services.analytics import compute_allocation

    acc = Account(name="Z", broker_type=BrokerType.ZERODHA_DEMAT, currency=Currency.INR, user_id=user.id)
    session.add(acc); session.commit()
    eq = Asset(ticker="EQ", name="Eq", asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    etf = Asset(ticker="ETF", name="ETF", asset_class=AssetClass.ETF_IN, currency=Currency.INR)
    session.add(eq); session.add(etf); session.commit()
    today = date.today()
    session.add(Transaction(account_id=acc.id, asset_id=eq.id, type=TransactionType.BUY,
        trade_date=today, qty=Decimal(10), price_native=Decimal(100), native_currency=Currency.INR))
    session.add(Transaction(account_id=acc.id, asset_id=etf.id, type=TransactionType.BUY,
        trade_date=today, qty=Decimal(10), price_native=Decimal(50), native_currency=Currency.INR))
    session.add(Price(asset_id=eq.id, as_of=today, close_native=Decimal(120), currency=Currency.INR))
    session.add(Price(asset_id=etf.id, as_of=today, close_native=Decimal(60), currency=Currency.INR))
    session.commit()

    buckets = compute_allocation(session, user_id=user.id)
    by_class = {b.key: b.value_inr for b in buckets}
    assert by_class["equity_in"] == Decimal(1200)
    assert by_class["etf_in"] == Decimal(600)


# -------- tax --------

def test_cgains_split_stcg_vs_ltcg(session, user) -> None:
    """Equity sold within 365 days = STCG; held longer = LTCG."""
    from app.models.account import Account
    from app.models.asset import Asset
    from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
    from app.models.transaction import Transaction
    from app.services.tax import compute_cgains

    acc = Account(name="Z", broker_type=BrokerType.ZERODHA_DEMAT, currency=Currency.INR, user_id=user.id)
    session.add(acc); session.commit()
    a = Asset(ticker="REL", name="Reliance",
              asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    session.add(a); session.commit()

    # Lot 1: bought 2 years ago.
    session.add(Transaction(
        account_id=acc.id, asset_id=a.id, type=TransactionType.BUY,
        trade_date=date(2022, 1, 10), qty=Decimal(10), price_native=Decimal(100),
        native_currency=Currency.INR,
    ))
    # Lot 2: bought 3 months before sale (will be STCG when sold).
    session.add(Transaction(
        account_id=acc.id, asset_id=a.id, type=TransactionType.BUY,
        trade_date=date(2024, 1, 10), qty=Decimal(10), price_native=Decimal(150),
        native_currency=Currency.INR,
    ))
    # Sell 12 units on 2024-04-15 → consumes Lot1 fully (10) + 2 from Lot2.
    # Lot1 holding days = 2*365 + few = LTCG. Lot2 = ~95 days = STCG.
    session.add(Transaction(
        account_id=acc.id, asset_id=a.id, type=TransactionType.SELL,
        trade_date=date(2024, 4, 15), qty=Decimal(12), price_native=Decimal(200),
        native_currency=Currency.INR,
    ))
    session.commit()

    rep = compute_cgains(session, user_id=user.id, fy="2024-25")
    assert len(rep.rows) == 2
    buckets = {r.bucket for r in rep.rows}
    assert buckets == {"STCG", "LTCG"}

    ltcg = next(r for r in rep.rows if r.bucket == "LTCG")
    stcg = next(r for r in rep.rows if r.bucket == "STCG")
    # LTCG: 10 units, cost 1000, proceeds = 10/12 * (12*200) = 2000. Gain 1000.
    assert ltcg.qty == Decimal(10)
    assert ltcg.cost_basis == Decimal(1000)
    assert ltcg.proceeds == Decimal(2000)
    assert ltcg.gain == Decimal(1000)
    # STCG: 2 units, cost 300 (2*150), proceeds = 2/12*2400 = 400. Gain 100.
    # Decimal division induces rounding noise; compare with tolerance.
    assert stcg.qty == Decimal(2)
    assert stcg.cost_basis == Decimal(300)
    assert abs(stcg.proceeds - Decimal(400)) < Decimal("0.0001")
    assert abs(stcg.gain - Decimal(100)) < Decimal("0.0001")

    assert rep.stcg_total - Decimal(100) < Decimal("0.0001")
    assert rep.ltcg_total == Decimal(1000)


# -------- goals --------

def test_goal_progress(session, user) -> None:
    from app.models.account import Account
    from app.models.asset import Asset
    from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
    from app.models.goal_alert import Goal
    from app.models.market import Price
    from app.models.transaction import Transaction
    from app.api.v1.goals import goal_progress

    acc = Account(name="Z", broker_type=BrokerType.ZERODHA_DEMAT, currency=Currency.INR, user_id=user.id)
    session.add(acc); session.commit()
    a = Asset(ticker="EQ", name="Eq", asset_class=AssetClass.EQUITY_IN, currency=Currency.INR)
    session.add(a); session.commit()
    today = date.today()
    session.add(Transaction(account_id=acc.id, asset_id=a.id, type=TransactionType.BUY,
        trade_date=today, qty=Decimal(10), price_native=Decimal(1000),
        native_currency=Currency.INR))
    session.add(Price(asset_id=a.id, as_of=today, close_native=Decimal(1500), currency=Currency.INR))
    g = Goal(name="2L", target_amount_inr=Decimal(20000), target_date=date(2030, 1, 1), user_id=user.id)
    session.add(g); session.commit()

    p = goal_progress(g.id, session, user=user)
    assert p.current_value_inr == Decimal(15000)
    assert p.progress_pct == Decimal(75)
    assert p.remaining_inr == Decimal(5000)
