"""Security tests for data shared between users.

Covers: admin-only routes that change shared data (asset catalog, stored
prices, provider refreshes), per-user portfolio exclusions, per-user import
idempotency, Google account linking, and the advisor's stale-news filter.
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app
from app.services.advisor.market import is_market_context_usable

CSV = b"""symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time
RELIANCE,INE002A01018,2024-01-15,NSE,EQ,EQ,buy,false,10,2500.50,T100001,O900001,2024-01-15T09:30:00
"""


def _login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret123"})
    tok = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "supersecret123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _holding(client: TestClient, h: dict[str, str], asset_id: int, qty: str) -> None:
    acc = client.post(
        "/api/v1/accounts", json={"name": "Z", "broker_type": "zerodha_demat"}, headers=h
    ).json()
    r = client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": asset_id, "type": "BUY",
            "trade_date": "2024-01-01", "qty": qty, "price_native": "100",
        },
        headers=h,
    )
    assert r.status_code == 201, r.text


def test_non_admin_cannot_change_shared_data() -> None:
    with TestClient(app) as client:
        admin = _login(client, "admin@example.com")  # first user becomes admin
        bob = _login(client, "bob@example.com")
        asset = client.post(
            "/api/v1/assets",
            json={"name": "ITC", "ticker": "ITC", "asset_class": "equity_in"},
            headers=bob,
        ).json()

        assert client.post("/api/v1/admin/refresh/fx", headers=bob).status_code == 403
        r = client.post(
            "/api/v1/admin/prices/manual",
            json={"asset_id": asset["id"], "close_native": "1"},
            headers=bob,
        )
        assert r.status_code == 403
        r = client.delete(f"/api/v1/admin/prices/manual/{asset['id']}", headers=bob)
        assert r.status_code == 403
        r = client.patch(f"/api/v1/assets/{asset['id']}", json={"name": "Hacked"}, headers=bob)
        assert r.status_code == 403
        assert client.delete(f"/api/v1/assets/{asset['id']}", headers=bob).status_code == 403

        # The admin can still do all of it.
        r = client.post(
            "/api/v1/admin/prices/manual",
            json={"asset_id": asset["id"], "close_native": "1"},
            headers=admin,
        )
        assert r.status_code == 201
        r = client.patch(f"/api/v1/assets/{asset['id']}", json={"name": "ITC Ltd"}, headers=admin)
        assert r.status_code == 200
        assert r.json()["name"] == "ITC Ltd"
        assert client.delete(f"/api/v1/assets/{asset['id']}", headers=admin).status_code == 204


def test_portfolio_exclusion_is_per_user() -> None:
    with TestClient(app) as client:
        alice = _login(client, "alice@example.com")
        bob = _login(client, "bob@example.com")
        asset = client.post(
            "/api/v1/assets",
            json={"name": "Delisted Co", "ticker": "DL", "asset_class": "equity_in"},
            headers=alice,
        ).json()
        _holding(client, alice, asset["id"], "10")
        _holding(client, bob, asset["id"], "5")

        # Bob (not an admin) may exclude the asset from *his* portfolio.
        r = client.patch(
            f"/api/v1/assets/{asset['id']}", json={"excluded_from_portfolio": True}, headers=bob
        )
        assert r.status_code == 200, r.text
        assert r.json()["excluded_from_portfolio"] is True

        sb = client.get("/api/v1/analytics/summary", headers=bob).json()
        sa = client.get("/api/v1/analytics/summary", headers=alice).json()
        assert Decimal(sb["total_invested_inr"]) == Decimal("0")
        assert Decimal(sa["total_invested_inr"]) == Decimal("1000")

        hb = client.get("/api/v1/holdings", headers=bob).json()["items"]
        ha = client.get("/api/v1/holdings", headers=alice).json()["items"]
        assert hb[0]["excluded_from_portfolio"] is True
        assert ha[0]["excluded_from_portfolio"] is False
        a_view = client.get(f"/api/v1/assets/{asset['id']}", headers=alice).json()
        assert a_view["excluded_from_portfolio"] is False


def test_two_users_can_import_the_same_file() -> None:
    with TestClient(app) as client:
        alice = _login(client, "alice@example.com")
        bob = _login(client, "bob@example.com")
        ids = []
        for h in (alice, bob):
            acc = client.post(
                "/api/v1/accounts", json={"name": "Z", "broker_type": "zerodha_demat"}, headers=h
            ).json()
            r = client.post(
                f"/api/v1/imports/zerodha?account_id={acc['id']}",
                files={"file": ("tb.csv", io.BytesIO(CSV), "text/csv")},
                headers=h,
            )
            assert r.status_code == 201, r.text
            assert r.json()["duplicate"] is False
            assert r.json()["summary"]["transactions_created"] == 1
            ids.append(r.json()["id"])
        assert ids[0] != ids[1]

        items = client.get("/api/v1/holdings", headers=bob).json()["items"]
        assert Decimal(items[0]["qty"]) == Decimal("10")


def test_google_login_does_not_link_unverified_email(monkeypatch) -> None:
    from app.api.v1 import auth as auth_module

    monkeypatch.setattr(
        auth_module,
        "verify_google_id_token",
        lambda _t: {"sub": "g-1", "email": "alice@example.com", "email_verified": False},
    )
    with TestClient(app) as client:
        _login(client, "alice@example.com")
        r = client.post("/api/v1/auth/google", json={"id_token": "dummy"})
        assert r.status_code == 409


def test_market_context_drops_stale_and_undated_headlines() -> None:
    now = datetime.now(UTC)
    ctx = {
        "fetched_at": now.isoformat(),
        "headlines": [
            {"title": "fresh", "published_at": (now - timedelta(hours=2)).isoformat()},
            {"title": "rfc2822", "published_at": (now - timedelta(hours=3)).strftime(
                "%a, %d %b %Y %H:%M:%S GMT"
            )},
            {"title": "old", "published_at": (now - timedelta(days=5)).isoformat()},
            {"title": "undated", "published_at": ""},
        ],
    }
    assert is_market_context_usable(ctx, max_age_hours=48) is True
    assert [h["title"] for h in ctx["headlines"]] == ["fresh", "rfc2822"]

    only_old = {"headlines": [{"title": "old", "published_at": "2020-01-01T00:00:00+00:00"}]}
    assert is_market_context_usable(only_old, max_age_hours=48) is False
