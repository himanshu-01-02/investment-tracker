"""Tests for statement importers + reminders + revert flow."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app


def _auth_client() -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    client.__enter__()
    client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.com", "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


ZERODHA_CSV = b"""symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time
RELIANCE,INE002A01018,2024-01-15,NSE,EQ,EQ,buy,false,10,2500.50,T100001,O900001,2024-01-15T09:30:00
RELIANCE,INE002A01018,2024-02-20,NSE,EQ,EQ,buy,false,5,2700.00,T100002,O900002,2024-02-20T10:00:00
GOLDBEES,INF204KB14I2,2024-03-10,NSE,EQ,EQ,buy,false,100,55.25,T100003,O900003,2024-03-10T11:00:00
RELIANCE,INE002A01018,2024-04-05,NSE,EQ,EQ,sell,false,8,2800.00,T100004,O900004,2024-04-05T12:30:00
"""

VESTED_CSV = b"""Date,Symbol,Side,Quantity,Price,Commission,Trade ID
2024-05-01,AAPL,Buy,10,180.50,1.00,V-1001
2024-06-15,AAPL,Buy,5,200.00,1.00,V-1002
2024-07-20,MSFT,Buy,3,420.00,1.50,V-1003
"""

# Real Zerodha MF tradebook shape: symbol = full fund name (50+ chars,
# overflows the 32-char ticker column), segment="MF". Used to crash with 500.
ZERODHA_MF_CSV = b"""symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time
HDFC SMALL CAP FUND - DIRECT PLAN - GROWTH OPTION,INF179KA1RW5,2025-08-19,BSE,MF,,buy,false,18.523,161.951,M100001,M900001,2025-08-19T00:00:00
HDFC MID CAP FUND - DIRECT PLAN - GROWTH OPTION,INF179K01XQ0,2025-08-18,BSE,MF,,buy,false,11.737,212.990,M100002,M900002,2025-08-18T00:00:00
NIPPON INDIA SMALL CAP FUND DIRECT PLAN GROWTH PLAN GROWTH,INF204K01K15,2025-08-20,BSE,MF,,buy,false,15.776,190.156,M100003,M900003,2025-08-20T00:00:00
"""


def _file(name: str, data: bytes, ctype: str = "text/csv"):
    return ("file", (name, io.BytesIO(data), ctype))


def test_zerodha_import_creates_assets_transactions_and_holdings() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha Demat", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()

        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("tradebook.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source"] == "zerodha_csv"
        assert body["duplicate"] is False
        assert body["summary"]["rows_processed"] == 4
        assert body["summary"]["assets_created"] == 2  # RELIANCE, GOLDBEES
        assert body["summary"]["transactions_created"] == 4
        assert body["summary"]["transactions_skipped"] == 0

        # Holdings: RELIANCE qty = 10+5-8 = 7, GOLDBEES qty = 100.
        r = client.get("/api/v1/holdings", headers=h)
        items = {i["asset_name"]: i for i in r.json()["items"]}
        assert Decimal(items["RELIANCE"]["qty"]) == Decimal("7")
        assert Decimal(items["GOLDBEES"]["qty"]) == Decimal("100")

        # Re-uploading the exact same bytes is a no-op (duplicate=True, summary unchanged).
        r2 = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("tradebook.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        assert r2.status_code == 201
        assert r2.json()["duplicate"] is True
        assert r2.json()["id"] == body["id"]
    finally:
        client.__exit__(None, None, None)


def test_zerodha_mf_tradebook_long_names() -> None:
    """Zerodha MF tradebook rows have fund names >32 chars in the 'symbol' column.
    Earlier the parser stuffed those into Asset.ticker (max_length=32) → 500."""
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha MF", "broker_type": "zerodha_coin"},
            headers=h,
        ).json()
        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("tradebook-mf.csv", io.BytesIO(ZERODHA_MF_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["summary"]["assets_created"] == 3
        assert body["summary"]["transactions_created"] == 3

        # Assets should be classified as MF and have name preserved but ticker null.
        assets = client.get("/api/v1/assets", headers=h).json()
        names = {a["name"] for a in assets}
        assert "HDFC SMALL CAP FUND - DIRECT PLAN - GROWTH OPTION" in names
        for a in assets:
            assert a["ticker"] is None
            assert a["asset_class"] == "mf_equity"
    finally:
        client.__exit__(None, None, None)


def test_zerodha_import_skips_known_external_refs() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        # Pre-create one of the assets + a transaction matching trade_id T100001.
        a = client.post(
            "/api/v1/assets",
            json={"name": "RELIANCE", "ticker": "RELIANCE", "isin": "INE002A01018",
                  "asset_class": "equity_in", "exchange": "NSE"},
            headers=h,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"], "asset_id": a["id"], "type": "BUY",
                "trade_date": "2024-01-15", "qty": "10", "price_native": "2500.50",
                "external_ref": "zerodha:trade:T100001",
            },
            headers=h,
        )

        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("tb.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        s = r.json()["summary"]
        assert s["transactions_created"] == 3
        assert s["transactions_skipped"] == 1
    finally:
        client.__exit__(None, None, None)


def test_zerodha_import_rejects_malformed_csv() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("bad.csv", io.BytesIO(b"foo,bar\n1,2\n"), "text/csv")},
            headers=h,
        )
        assert r.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_vested_import_usd() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Vested", "broker_type": "vested", "currency": "USD"},
            headers=h,
        ).json()
        r = client.post(
            f"/api/v1/imports/vested?account_id={acc['id']}",
            files={"file": ("trades.csv", io.BytesIO(VESTED_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        assert r.json()["source"] == "vested_csv"
        assert r.json()["summary"]["assets_created"] == 2
        assert r.json()["summary"]["transactions_created"] == 3

        # Holdings should be USD-denominated.
        items = client.get("/api/v1/holdings", headers=h).json()["items"]
        aapl = next(i for i in items if i["asset_name"] == "AAPL")
        assert aapl["currency"] == "USD"
        assert Decimal(aapl["qty"]) == Decimal("15")
    finally:
        client.__exit__(None, None, None)


def test_revert_import_deletes_transactions() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        imp = client.post(
            f"/api/v1/imports/zerodha?account_id={acc['id']}",
            files={"file": ("tb.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        ).json()

        # Pre-revert: 4 transactions exist for this account.
        txs = client.get(
            f"/api/v1/transactions?account_id={acc['id']}", headers=h
        ).json()
        assert len(txs) == 4

        r = client.post(f"/api/v1/imports/{imp['id']}/revert", headers=h)
        assert r.status_code == 200
        assert r.json()["reverted_at"] is not None

        # Post-revert: no transactions.
        txs = client.get(
            f"/api/v1/transactions?account_id={acc['id']}", headers=h
        ).json()
        assert len(txs) == 0

        # Reverting twice is a 409.
        r2 = client.post(f"/api/v1/imports/{imp['id']}/revert", headers=h)
        assert r2.status_code == 409
    finally:
        client.__exit__(None, None, None)


def test_reminders_lists_overdue_accounts() -> None:
    client, h = _auth_client()
    try:
        # Empty placeholder account (zero transactions) \u2014 must NOT be flagged
        # as "never imported"; that nags the user forever for accounts they
        # may have created and abandoned.
        client.post(
            "/api/v1/accounts",
            json={"name": "Empty Placeholder", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        # Stale Zerodha account: imported once, then we artificially age its
        # last_imported_at to be older than the threshold.
        stale = client.post(
            "/api/v1/accounts",
            json={"name": "Zerodha A", "broker_type": "zerodha_demat"},
            headers=h,
        ).json()
        client.post(
            f"/api/v1/imports/zerodha?account_id={stale['id']}",
            files={"file": ("tb.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        # Vested with recent import \u2014 not overdue.
        a2 = client.post(
            "/api/v1/accounts",
            json={"name": "Vested", "broker_type": "vested", "currency": "USD"},
            headers=h,
        ).json()
        client.post(
            f"/api/v1/imports/vested?account_id={a2['id']}",
            files={"file": ("v.csv", io.BytesIO(VESTED_CSV), "text/csv")},
            headers=h,
        )
        # PPF account is excluded from reminders entirely.
        client.post(
            "/api/v1/accounts",
            json={"name": "PPF", "broker_type": "ppf"},
            headers=h,
        )

        # Age the stale account beyond the threshold.
        from datetime import datetime, timedelta, timezone

        from sqlmodel import Session, select

        from app.core.db import engine
        from app.models.account import Account

        with Session(engine) as s:
            acc = s.exec(
                select(Account).where(Account.id == stale["id"])
            ).first()
            assert acc is not None
            acc.last_imported_at = datetime.now(timezone.utc) - timedelta(days=30)
            s.add(acc)
            s.commit()

        r = client.get("/api/v1/imports/reminders", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["threshold_days"] == 15
        names = [o["name"] for o in body["overdue"]]
        assert "Zerodha A" in names
        assert "Empty Placeholder" not in names  # empty \u2192 suppressed
        assert "Vested" not in names  # recent
        assert "PPF" not in names  # broker_type excluded

        z = next(o for o in body["overdue"] if o["name"] == "Zerodha A")
        assert z["last_imported_at"] is not None
        assert z["days_since"] is not None and z["days_since"] >= 15
    finally:
        client.__exit__(None, None, None)


def test_imports_require_auth() -> None:
    client = TestClient(app)
    with client:
        for path in ["/api/v1/imports", "/api/v1/imports/reminders"]:
            assert client.get(path).status_code == 401
