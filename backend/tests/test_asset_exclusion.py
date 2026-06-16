"""Tests for the excluded_from_portfolio flag + write-off (manual price = 0) flow."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


def _auth_client() -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    client.__enter__()
    client.post(
        "/api/v1/auth/register",
        json={"email": "ex@example.com", "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "ex@example.com", "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


def _seed_two_holdings(client: TestClient, h: dict[str, str]) -> dict[str, int]:
    """Seed: account + 2 stocks (HEALTHY, DELISTED) with BUYs and current prices."""
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Z", "broker_type": "zerodha_demat"},
        headers=h,
    ).json()
    healthy = client.post(
        "/api/v1/assets",
        json={
            "ticker": "HEALTHY", "name": "Healthy Co",
            "asset_class": "equity_in", "currency": "INR",
        },
        headers=h,
    ).json()
    delisted = client.post(
        "/api/v1/assets",
        json={
            "ticker": "DELISTED", "name": "Delisted Co",
            "asset_class": "equity_in", "currency": "INR",
        },
        headers=h,
    ).json()
    bought_on = (date.today() - timedelta(days=400)).isoformat()
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": healthy["id"],
            "type": "BUY", "trade_date": bought_on,
            "qty": "100", "price_native": "1000",
        },
        headers=h,
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": delisted["id"],
            "type": "BUY", "trade_date": bought_on,
            "qty": "6000", "price_native": "3.05",
        },
        headers=h,
    )
    # Set prices: HEALTHY at fair 1500; DELISTED at a wildly wrong 11700 (Yahoo glitch).
    client.post(
        "/api/v1/admin/prices/manual",
        headers=h,
        json={"asset_id": healthy["id"], "close_native": "1500"},
    )
    client.post(
        "/api/v1/admin/prices/manual",
        headers=h,
        json={"asset_id": delisted["id"], "close_native": "11700"},
    )
    return {"account_id": acc["id"], "healthy": healthy["id"], "delisted": delisted["id"]}


def test_summary_inflated_by_bad_price_then_fixed_by_exclude() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)

        # Before exclusion: portfolio summary is wildly inflated by DELISTED.
        before = client.get("/api/v1/analytics/summary", headers=h).json()
        # 100 * 1500 + 6000 * 11700 = 150,000 + 70,200,000 = 70,350,000
        assert Decimal(before["total_value_inr"]) == Decimal("70350000.0000")

        # User excludes the delisted stock.
        r = client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": True},
        )
        assert r.status_code == 200, r.text
        assert r.json()["excluded_from_portfolio"] is True

        # After exclusion: summary now reflects only HEALTHY.
        after = client.get("/api/v1/analytics/summary", headers=h).json()
        # Only 100 * 1500 = 150,000.
        assert Decimal(after["total_value_inr"]) == Decimal("150000.0000")
        # Invested also drops (DELISTED's 18,300 cost is excluded).
        assert Decimal(after["total_invested_inr"]) == Decimal("100000.0000")
        # Unrealized = 150,000 - 100,000 = 50,000.
        assert Decimal(after["unrealized_pnl_inr"]) == Decimal("50000.0000")
    finally:
        client.__exit__(None, None, None)


def test_holdings_endpoint_still_lists_excluded_with_flag() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)

        client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": True},
        )

        items = client.get("/api/v1/holdings", headers=h).json()["items"]
        # Both still listed (Holdings page is the only place the user can find/manage it).
        names = {i["asset_name"]: i for i in items}
        assert "Delisted Co" in names
        assert names["Delisted Co"]["excluded_from_portfolio"] is True
        assert names["Healthy Co"]["excluded_from_portfolio"] is False
    finally:
        client.__exit__(None, None, None)


def test_allocation_excludes_flagged_assets() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)

        client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": True},
        )

        alloc = client.get("/api/v1/analytics/allocation?dimension=asset_class", headers=h).json()
        # Only one bucket (equity_in) and its value reflects only HEALTHY.
        assert len(alloc["buckets"]) == 1
        assert Decimal(alloc["buckets"][0]["value_inr"]) == Decimal("150000.0000")
    finally:
        client.__exit__(None, None, None)


def test_per_asset_xirr_skips_excluded() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)
        client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": True},
        )
        rows = client.get("/api/v1/analytics/xirr", headers=h).json()
        names = {r["asset_name"] for r in rows}
        # DELISTED is excluded from per-asset XIRR results.
        assert "Delisted Co" not in names
    finally:
        client.__exit__(None, None, None)


def test_unexclude_restores_in_totals() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)

        # Exclude, then re-include.
        client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": True},
        )
        client.patch(
            f"/api/v1/assets/{ids['delisted']}",
            headers=h,
            json={"excluded_from_portfolio": False},
        )
        s = client.get("/api/v1/analytics/summary", headers=h).json()
        # Back to inflated value.
        assert Decimal(s["total_value_inr"]) == Decimal("70350000.0000")
    finally:
        client.__exit__(None, None, None)


def test_manual_price_zero_writeoff() -> None:
    """Setting price to 0 is now allowed (write-off for delisted/worthless stock)."""
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)
        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": ids["delisted"], "close_native": "0"},
        )
        assert r.status_code == 201
        # Holdings now show 0 latest price for DELISTED.
        items = client.get("/api/v1/holdings", headers=h).json()["items"]
        d = next(i for i in items if i["asset_name"] == "Delisted Co")
        assert Decimal(d["latest_price_native"]) == Decimal("0")
    finally:
        client.__exit__(None, None, None)


def test_manual_price_negative_still_rejected() -> None:
    client, h = _auth_client()
    try:
        ids = _seed_two_holdings(client, h)
        r = client.post(
            "/api/v1/admin/prices/manual",
            headers=h,
            json={"asset_id": ids["delisted"], "close_native": "-10"},
        )
        assert r.status_code == 422
    finally:
        client.__exit__(None, None, None)
