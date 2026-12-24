"""Dividend import: Zerodha Console dividend report (XLSX/CSV) + Vested CSV rows."""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from tests.test_importers import ZERODHA_CSV, _auth_client

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _tax_pnl_xlsx() -> bytes:
    """Mimic Console's Tax P&L workbook: an unrelated first sheet, then an
    Equity Dividends sheet with title rows above the table and a total row."""
    wb = Workbook()
    wb.active.title = "Equity"
    wb.active.append(["Symbol", "ISIN", "Entry Date", "Exit Date", "Quantity"])
    ws = wb.create_sheet("Equity Dividends")
    ws.append(["Client ID", "AB1234"])
    ws.append(["Dividends from 2024-04-01 to 2025-03-31"])
    ws.append([])
    ws.append(
        ["Symbol", "ISIN", "Ex-Date", "Quantity", "Dividend Per Share", "Net Dividend Amount"]
    )
    ws.append(["RELIANCE", "INE002A01018", datetime(2024, 8, 19), 7, 10.0, 70.0])
    ws.append(["ITC", "INE154A01025", datetime(2024, 6, 4), 100, 7.5, 750.0])
    ws.append([None, None, None, None, None, None])
    ws.append(["Total Dividend Amount", None, None, None, None, 820.0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _zerodha_account(client: TestClient, h: dict[str, str]) -> int:
    return client.post(
        "/api/v1/accounts",
        json={"name": "Zerodha Demat", "broker_type": "zerodha_demat"},
        headers=h,
    ).json()["id"]


def _holdings_by_name(client: TestClient, h: dict[str, str]) -> dict[str, dict]:
    items = client.get("/api/v1/holdings?include_closed=true", headers=h).json()["items"]
    return {i["asset_name"]: i for i in items}


def test_zerodha_dividends_xlsx_attaches_to_tradebook_assets() -> None:
    client, h = _auth_client()
    try:
        acc_id = _zerodha_account(client, h)
        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc_id}",
            files={"file": ("tradebook.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text

        data = _tax_pnl_xlsx()
        r = client.post(
            f"/api/v1/imports/zerodha/dividends?account_id={acc_id}",
            files={"file": ("taxpnl.xlsx", io.BytesIO(data), XLSX_MIME)},
            headers=h,
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source"] == "zerodha_dividends"
        assert body["summary"]["transactions_created"] == 2
        # RELIANCE matched the tradebook asset by ISIN; only ITC is new.
        assert body["summary"]["assets_created"] == 1

        items = _holdings_by_name(client, h)
        assert Decimal(items["RELIANCE"]["dividends_received_native"]) == Decimal("70")
        assert Decimal(items["RELIANCE"]["qty"]) == Decimal("7")  # unchanged by dividend
        assert Decimal(items["ITC"]["dividends_received_native"]) == Decimal("750")

        summary = client.get("/api/v1/analytics/summary", headers=h).json()
        assert Decimal(summary["dividends_inr"]) == Decimal("820")

        # Same file again → duplicate, no double counting.
        r2 = client.post(
            f"/api/v1/imports/zerodha/dividends?account_id={acc_id}",
            files={"file": ("taxpnl.xlsx", io.BytesIO(data), XLSX_MIME)},
            headers=h,
        )
        assert r2.json()["duplicate"] is True
        summary = client.get("/api/v1/analytics/summary", headers=h).json()
        assert Decimal(summary["dividends_inr"]) == Decimal("820")
    finally:
        client.__exit__(None, None, None)


def test_zerodha_dividends_csv_computes_amount_and_dedupes_overlap() -> None:
    client, h = _auth_client()
    try:
        acc_id = _zerodha_account(client, h)
        csv_a = (
            b"Symbol,ISIN,Ex-Date,Quantity,Dividend Per Share\n"
            b"INFY,INE009A01021,25-Oct-2024,20,21\n"
        )
        r = client.post(
            f"/api/v1/imports/zerodha/dividends?account_id={acc_id}",
            files={"file": ("div.csv", io.BytesIO(csv_a), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        assert r.json()["summary"]["transactions_created"] == 1

        # A later export overlapping the first row only adds the new one.
        csv_b = csv_a + b"INFY,INE009A01021,30-May-2025,20,22\n"
        r = client.post(
            f"/api/v1/imports/zerodha/dividends?account_id={acc_id}",
            files={"file": ("div2.csv", io.BytesIO(csv_b), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        assert r.json()["summary"]["transactions_created"] == 1
        assert r.json()["summary"]["transactions_skipped"] == 1

        items = _holdings_by_name(client, h)
        assert Decimal(items["INFY"]["dividends_received_native"]) == Decimal("860")  # 420 + 440
    finally:
        client.__exit__(None, None, None)


def test_zerodha_dividends_rejects_file_without_table() -> None:
    client, h = _auth_client()
    try:
        acc_id = _zerodha_account(client, h)
        r = client.post(
            f"/api/v1/imports/zerodha/dividends?account_id={acc_id}",
            files={"file": ("tradebook.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        assert r.status_code == 422
        assert "No dividend table" in r.json()["detail"]
    finally:
        client.__exit__(None, None, None)


def test_vested_csv_records_dividends_and_skips_tax_rows() -> None:
    client, h = _auth_client()
    try:
        acc = client.post(
            "/api/v1/accounts",
            json={"name": "Vested", "broker_type": "vested", "currency": "USD"},
            headers=h,
        ).json()
        csv_data = (
            b"Date,Symbol,Side,Quantity,Price,Total,Commission,Trade ID\n"
            b"2024-05-01,AAPL,Buy,10,180.50,1805.00,1.00,V-1001\n"
            b"2024-08-15,AAPL,Dividend,0,0,2.50,0,V-D1\n"
            b"2024-08-15,AAPL,Dividend Tax,0,0,-0.63,0,V-D2\n"
        )
        r = client.post(
            f"/api/v1/imports/vested?account_id={acc['id']}",
            files={"file": ("trades.csv", io.BytesIO(csv_data), "text/csv")},
            headers=h,
        )
        assert r.status_code == 201, r.text
        summary = r.json()["summary"]
        assert summary["transactions_created"] == 2
        assert any("dividend tax" in w for w in summary["warnings"])

        aapl = _holdings_by_name(client, h)["AAPL"]
        assert Decimal(aapl["qty"]) == Decimal("10")
        assert Decimal(aapl["dividends_received_native"]) == Decimal("2.50")
    finally:
        client.__exit__(None, None, None)


def test_dividend_import_requires_auth() -> None:
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/imports/zerodha/dividends?account_id=1",
            files={"file": ("d.csv", io.BytesIO(b"x"), "text/csv")},
        )
        assert r.status_code == 401
