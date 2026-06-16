"""Integration tests for Phase 2 CRUD endpoints + holdings derivation.

Each test creates its own auth context. ``_auth_client`` registers the admin
once and returns an authenticated TestClient + token.
"""

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


def _auth_client() -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    client.__enter__()  # trigger lifespan
    client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.com", "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


def test_account_crud_round_trip() -> None:
    client, h = _auth_client()
    try:
        # Create
        r = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha Demat", "broker_type": "zerodha_demat"},
            headers=h,
        )
        assert r.status_code == 201, r.text
        acc = r.json()
        assert acc["broker_type"] == "zerodha_demat"

        # Update
        r = client.patch(
            f"/api/v1/accounts/{acc['id']}",
            json={"name": "Zerodha Primary", "notes": "main demat"},
            headers=h,
        )
        assert r.status_code == 200
        assert r.json()["name"] == "Zerodha Primary"

        # List
        r = client.get("/api/v1/accounts", headers=h)
        assert r.status_code == 200
        assert any(a["id"] == acc["id"] for a in r.json())

        # Delete
        r = client.delete(f"/api/v1/accounts/{acc['id']}", headers=h)
        assert r.status_code == 204
        r = client.get(f"/api/v1/accounts/{acc['id']}", headers=h)
        assert r.status_code == 404
    finally:
        client.__exit__(None, None, None)


def test_holdings_endpoint_e2e() -> None:
    """Buy 100 @ 50, buy 100 @ 80, sell 120 @ 100 — assert FIFO P&L wired up."""
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        asset = client.post(
            "/api/v1/assets",
            json={"name": "Reliance", "ticker": "RELIANCE",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=h,
        ).json()

        for tx in [
            {"type": "BUY", "trade_date": "2024-01-01", "qty": "100", "price_native": "50"},
            {"type": "BUY", "trade_date": "2024-02-01", "qty": "100", "price_native": "80"},
            {"type": "SELL", "trade_date": "2024-03-01", "qty": "120", "price_native": "100"},
        ]:
            r = client.post(
                "/api/v1/transactions",
                json={"account_id": acc["id"], "asset_id": asset["id"], **tx},
                headers=h,
            )
            assert r.status_code == 201, r.text

        r = client.get("/api/v1/holdings", headers=h)
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 1
        item = items[0]
        # Remaining 80 units, total cost 6400, realized 5400.
        assert item["asset_id"] == asset["id"]
        assert Decimal(item["qty"]) == Decimal("80")
        assert Decimal(item["total_cost_native"]) == Decimal("6400")
        assert Decimal(item["realized_pnl_native"]) == Decimal("5400")
    finally:
        client.__exit__(None, None, None)


def test_transaction_idempotency_via_external_ref() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        asset = client.post(
            "/api/v1/assets",
            json={"name": "ITC", "ticker": "ITC",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=h,
        ).json()

        body = {
            "account_id": acc["id"],
            "asset_id": asset["id"],
            "type": "BUY",
            "trade_date": "2024-04-01",
            "qty": "10",
            "price_native": "400",
            "external_ref": "zerodha-tradebook-row-12345",
        }
        r1 = client.post("/api/v1/transactions", json=body, headers=h)
        assert r1.status_code == 201
        r2 = client.post("/api/v1/transactions", json=body, headers=h)
        assert r2.status_code == 409  # duplicate external_ref under same account
    finally:
        client.__exit__(None, None, None)


def test_ppf_account_type_validation() -> None:
    client, h = _auth_client()
    try:
        # Wrong type for PPF entry
        non_ppf = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        r = client.post(
            "/api/v1/ppf/entries",
            json={
                "account_id": non_ppf["id"],
                "entry_date": "2025-04-15",
                "kind": "DEPOSIT",
                "amount": "150000",
            },
            headers=h,
        )
        assert r.status_code == 400

        # Right type works; FY auto-derived to "2025-26".
        ppf = client.post(
            "/api/v1/accounts",
            json={"name": "PPF SBI", "broker_type": "ppf"},
            headers=h,
        ).json()
        r = client.post(
            "/api/v1/ppf/entries",
            json={
                "account_id": ppf["id"],
                "entry_date": "2025-04-15",
                "kind": "DEPOSIT",
                "amount": "150000",
            },
            headers=h,
        )
        assert r.status_code == 201, r.text
        assert r.json()["fy"] == "2025-26"
    finally:
        client.__exit__(None, None, None)


def test_gold_holding_account_type_validation() -> None:
    client, h = _auth_client()
    try:
        gold_acc = client.post(
            "/api/v1/accounts",
            json={"name": "Locker", "broker_type": "physical_gold"},
            headers=h,
        ).json()
        r = client.post(
            "/api/v1/gold/holdings",
            json={
                "account_id": gold_acc["id"],
                "form": "coin",
                "grams": "10",
                "purity": "0.9999",
                "purchase_date": "2024-10-15",
                "purchase_price_inr": "75000",
                "making_charges_inr": "500",
                "gst_inr": "2250",
            },
            headers=h,
        )
        assert r.status_code == 201, r.text
        assert r.json()["form"] == "coin"
    finally:
        client.__exit__(None, None, None)


def test_endpoints_require_auth() -> None:
    client = TestClient(app)
    with client:
        for path in [
            "/api/v1/accounts",
            "/api/v1/assets",
            "/api/v1/transactions",
            "/api/v1/holdings",
            "/api/v1/ppf/entries",
            "/api/v1/gold/holdings",
        ]:
            assert client.get(path).status_code == 401
