"""Multi-user data isolation tests.

Each user must see ONLY their own accounts, transactions, holdings, goals,
imports, etc. — never another user's. These tests exercise both the HTTP API
(end-to-end with two real auth contexts) and the service layer (using direct
DB fixtures) to catch any place a user_id filter was forgotten.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "supersecret123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_two_users_have_isolated_accounts_and_holdings() -> None:
    """User A's account and transactions must be completely invisible to user B."""
    with TestClient(app) as client:
        ha = _register_and_login(client, "alice@example.com")
        hb = _register_and_login(client, "bob@example.com")

        # Alice creates an account + asset + a BUY transaction.
        acc_a = client.post(
            "/api/v1/accounts",
            json={"name": "Alice's Zerodha", "broker_type": "zerodha_demat"},
            headers=ha,
        ).json()
        asset = client.post(
            "/api/v1/assets",
            json={"name": "Reliance", "ticker": "RELIANCE",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=ha,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc_a["id"], "asset_id": asset["id"],
                "type": "BUY", "trade_date": "2024-01-01",
                "qty": "10", "price_native": "1000",
            },
            headers=ha,
        )

        # Bob creates his own account + transaction.
        acc_b = client.post(
            "/api/v1/accounts",
            json={"name": "Bob's Vested", "broker_type": "vested", "currency": "USD"},
            headers=hb,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc_b["id"], "asset_id": asset["id"],
                "type": "BUY", "trade_date": "2024-02-01",
                "qty": "5", "price_native": "180",
            },
            headers=hb,
        )

        # Alice lists accounts → only sees her own.
        ra = client.get("/api/v1/accounts", headers=ha).json()
        assert [a["name"] for a in ra] == ["Alice's Zerodha"]

        # Bob lists accounts → only sees his own.
        rb = client.get("/api/v1/accounts", headers=hb).json()
        assert [a["name"] for a in rb] == ["Bob's Vested"]

        # Bob tries to GET Alice's account → 404 (not 403, to not leak existence).
        r = client.get(f"/api/v1/accounts/{acc_a['id']}", headers=hb)
        assert r.status_code == 404

        # Bob tries to PATCH Alice's account → 404.
        r = client.patch(
            f"/api/v1/accounts/{acc_a['id']}",
            json={"name": "Hacked"},
            headers=hb,
        )
        assert r.status_code == 404

        # Bob tries to DELETE Alice's account → 404.
        r = client.delete(f"/api/v1/accounts/{acc_a['id']}", headers=hb)
        assert r.status_code == 404

        # Holdings are isolated. Alice's holdings: 10 RELIANCE @ avg 1000.
        items_a = client.get("/api/v1/holdings", headers=ha).json()["items"]
        assert len(items_a) == 1
        assert Decimal(items_a[0]["qty"]) == Decimal("10")

        # Bob's holdings: 5 RELIANCE (his own tx, independent quantity).
        items_b = client.get("/api/v1/holdings", headers=hb).json()["items"]
        assert len(items_b) == 1
        assert Decimal(items_b[0]["qty"]) == Decimal("5")


def test_user_cannot_create_transaction_under_anothers_account() -> None:
    """Bob must not be able to attach a transaction to Alice's account."""
    with TestClient(app) as client:
        ha = _register_and_login(client, "alice@example.com")
        hb = _register_and_login(client, "bob@example.com")

        acc_a = client.post(
            "/api/v1/accounts",
            json={"name": "Alice's", "broker_type": "zerodha_demat"},
            headers=ha,
        ).json()
        asset = client.post(
            "/api/v1/assets",
            json={"name": "ITC", "ticker": "ITC",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=hb,
        ).json()

        # Bob tries to write into Alice's account.
        r = client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc_a["id"], "asset_id": asset["id"],
                "type": "BUY", "trade_date": "2024-01-01",
                "qty": "1", "price_native": "400",
            },
            headers=hb,
        )
        assert r.status_code == 404  # ensure_owned_account hides existence


def test_two_users_have_isolated_goals_and_analytics() -> None:
    """Goals listing and the analytics summary must be per-user."""
    with TestClient(app) as client:
        ha = _register_and_login(client, "alice@example.com")
        hb = _register_and_login(client, "bob@example.com")

        # Alice creates a goal.
        client.post(
            "/api/v1/goals",
            json={
                "name": "Alice's 1cr",
                "target_amount_inr": "10000000",
                "target_date": "2035-01-01",
            },
            headers=ha,
        )

        # Bob creates a different goal.
        client.post(
            "/api/v1/goals",
            json={
                "name": "Bob's 50L",
                "target_amount_inr": "5000000",
                "target_date": "2030-01-01",
            },
            headers=hb,
        )

        names_a = [g["name"] for g in client.get("/api/v1/goals", headers=ha).json()]
        names_b = [g["name"] for g in client.get("/api/v1/goals", headers=hb).json()]
        assert names_a == ["Alice's 1cr"]
        assert names_b == ["Bob's 50L"]

        # Alice has a transaction; Bob has none. Their summaries must differ.
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Z", "broker_type": "zerodha_demat"},
            headers=ha,
        ).json()
        asset = client.post(
            "/api/v1/assets",
            json={"name": "REL", "ticker": "REL",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=ha,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"], "asset_id": asset["id"],
                "type": "BUY", "trade_date": "2024-01-01",
                "qty": "10", "price_native": "500",
            },
            headers=ha,
        )

        sa = client.get("/api/v1/analytics/summary", headers=ha).json()
        sb = client.get("/api/v1/analytics/summary", headers=hb).json()
        assert Decimal(sa["total_invested_inr"]) == Decimal("5000")
        assert Decimal(sb["total_invested_inr"]) == Decimal("0")
