"""Dashboard combined-net-worth tests: PPF + physical gold rolled into summary."""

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
        json={"email": "nw@example.com", "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "nw@example.com", "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


def _make_equity(client: TestClient, h: dict[str, str]) -> dict[str, int]:
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Z", "broker_type": "zerodha_demat"},
        headers=h,
    ).json()
    asset = client.post(
        "/api/v1/assets",
        json={
            "ticker": "ACME", "name": "Acme",
            "asset_class": "equity_in", "currency": "INR",
        },
        headers=h,
    ).json()
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": asset["id"],
            "type": "BUY", "trade_date": (date.today() - timedelta(days=200)).isoformat(),
            "qty": "10", "price_native": "100",
        },
        headers=h,
    )
    client.post(
        "/api/v1/admin/prices/manual",
        headers=h,
        json={"asset_id": asset["id"], "close_native": "150"},
    )
    return {"account_id": acc["id"], "asset_id": asset["id"]}


def _make_ppf(client: TestClient, h: dict[str, str]) -> int:
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "PPF SBI", "broker_type": "ppf"},
        headers=h,
    ).json()
    # Deposit ₹150,000, plus a system interest entry of ₹10,000.
    client.post(
        "/api/v1/ppf/entries",
        json={
            "account_id": acc["id"],
            "entry_date": (date.today() - timedelta(days=180)).isoformat(),
            "kind": "DEPOSIT", "amount": "150000",
        },
        headers=h,
    )
    client.post(
        "/api/v1/ppf/entries",
        json={
            "account_id": acc["id"],
            "entry_date": (date.today() - timedelta(days=10)).isoformat(),
            "kind": "INTEREST", "amount": "10000",
        },
        headers=h,
    )
    return acc["id"]


def _make_gold(client: TestClient, h: dict[str, str]) -> int:
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Locker", "broker_type": "physical_gold"},
        headers=h,
    ).json()
    client.post(
        "/api/v1/gold/holdings",
        headers=h,
        json={
            "account_id": acc["id"],
            "form": "coin", "grams": "10", "purity": "0.999",
            "purchase_date": (date.today() - timedelta(days=300)).isoformat(),
            "purchase_price_inr": "50000",
            "making_charges_inr": "500", "gst_inr": "1500",
        },
    )
    return acc["id"]


def test_summary_combines_tradable_ppf_and_gold_at_cost() -> None:
    client, h = _auth_client()
    try:
        _make_equity(client, h)
        _make_ppf(client, h)
        _make_gold(client, h)

        s = client.get("/api/v1/analytics/summary", headers=h).json()
        # Tradable: 10 * 150 = 1,500.
        assert Decimal(s["tradable_value_inr"]) == Decimal("1500.0000")
        # PPF balance: 150,000 + 10,000 = 160,000.
        assert Decimal(s["ppf_balance_inr"]) == Decimal("160000.0000")
        # Gold (no spot set) → cost basis = 50,000 + 500 + 1,500 = 52,000.
        assert Decimal(s["gold_value_inr"]) == Decimal("52000.0000")
        assert s["gold_uses_cost_basis"] is True
        # Total = 1,500 + 160,000 + 52,000 = 213,500.
        assert Decimal(s["total_value_inr"]) == Decimal("213500.0000")
        # Invested: equity 10*100 + ppf deposits 150,000 + gold cost 52,000 = 203,000.
        assert Decimal(s["total_invested_inr"]) == Decimal("203000.0000")
        # Unrealized = total_value - invested.
        assert Decimal(s["unrealized_pnl_inr"]) == Decimal("10500.0000")
        assert Decimal(s["gold_grams"]) == Decimal("10.0000")
        assert s["gold_spot_per_gram_inr"] is None
    finally:
        client.__exit__(None, None, None)


def test_gold_uses_manual_spot_when_set() -> None:
    client, h = _auth_client()
    try:
        _make_equity(client, h)
        _make_gold(client, h)

        # Set spot to ₹7,200/g.
        r = client.patch(
            "/api/v1/admin/settings",
            headers=h,
            json={"gold_price_per_gram_inr": "7200"},
        )
        assert r.status_code == 200
        assert Decimal(r.json()["gold_price_per_gram_inr"]) == Decimal("7200.0000")

        s = client.get("/api/v1/analytics/summary", headers=h).json()
        # Gold value = 10 * 7200 = 72,000 (overrides cost basis).
        assert Decimal(s["gold_value_inr"]) == Decimal("72000.0000")
        assert s["gold_uses_cost_basis"] is False
        assert Decimal(s["gold_spot_per_gram_inr"]) == Decimal("7200.0000")
        # Total = 1,500 + 72,000 = 73,500 (no PPF in this test).
        assert Decimal(s["total_value_inr"]) == Decimal("73500.0000")
    finally:
        client.__exit__(None, None, None)


def test_allocation_includes_ppf_and_gold_buckets() -> None:
    client, h = _auth_client()
    try:
        _make_equity(client, h)
        _make_ppf(client, h)
        _make_gold(client, h)

        alloc = client.get(
            "/api/v1/analytics/allocation?dimension=asset_class", headers=h
        ).json()
        keys = {b["key"] for b in alloc["buckets"]}
        assert "equity_in" in keys
        assert "ppf" in keys
        assert "physical_gold" in keys
        ppf_bucket = next(b for b in alloc["buckets"] if b["key"] == "ppf")
        assert Decimal(ppf_bucket["value_inr"]) == Decimal("160000.0000")
        gold_bucket = next(b for b in alloc["buckets"] if b["key"] == "physical_gold")
        assert Decimal(gold_bucket["value_inr"]) == Decimal("52000.0000")
        assert gold_bucket["label"] == "Physical gold"
        # Total reflects all three.
        assert Decimal(alloc["total_inr"]) == Decimal("213500.0000")
    finally:
        client.__exit__(None, None, None)


def test_allocation_by_account_also_includes_ppf_and_gold() -> None:
    client, h = _auth_client()
    try:
        _make_equity(client, h)
        ppf_acc_id = _make_ppf(client, h)
        gold_acc_id = _make_gold(client, h)

        alloc = client.get(
            "/api/v1/analytics/allocation?dimension=account", headers=h
        ).json()
        by_acc = {int(b["key"]): Decimal(b["value_inr"]) for b in alloc["buckets"]}
        assert by_acc[ppf_acc_id] == Decimal("160000.0000")
        assert by_acc[gold_acc_id] == Decimal("52000.0000")
    finally:
        client.__exit__(None, None, None)


def test_settings_get_returns_null_when_unset() -> None:
    client, h = _auth_client()
    try:
        r = client.get("/api/v1/admin/settings", headers=h)
        assert r.status_code == 200
        assert r.json() == {"gold_price_per_gram_inr": None}
    finally:
        client.__exit__(None, None, None)


def test_settings_clear_reverts_to_cost_basis() -> None:
    client, h = _auth_client()
    try:
        _make_gold(client, h)
        # Set, then clear.
        client.patch(
            "/api/v1/admin/settings", headers=h,
            json={"gold_price_per_gram_inr": "7200"},
        )
        client.patch(
            "/api/v1/admin/settings", headers=h,
            json={"gold_price_per_gram_inr": None},
        )
        s = client.get("/api/v1/analytics/summary", headers=h).json()
        assert s["gold_uses_cost_basis"] is True
        # Back to cost basis = 52,000.
        assert Decimal(s["gold_value_inr"]) == Decimal("52000.0000")
    finally:
        client.__exit__(None, None, None)


def test_settings_rejects_negative_gold_price() -> None:
    client, h = _auth_client()
    try:
        r = client.patch(
            "/api/v1/admin/settings", headers=h,
            json={"gold_price_per_gram_inr": "-5"},
        )
        assert r.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_summary_with_no_ppf_or_gold_unchanged() -> None:
    """Existing tradable-only users see the same totals as before (regression guard)."""
    client, h = _auth_client()
    try:
        _make_equity(client, h)
        s = client.get("/api/v1/analytics/summary", headers=h).json()
        assert Decimal(s["total_value_inr"]) == Decimal("1500.0000")
        assert Decimal(s["total_invested_inr"]) == Decimal("1000.0000")
        assert Decimal(s["ppf_balance_inr"]) == Decimal("0")
        assert Decimal(s["gold_value_inr"]) == Decimal("0")
        assert s["gold_uses_cost_basis"] is False
    finally:
        client.__exit__(None, None, None)
