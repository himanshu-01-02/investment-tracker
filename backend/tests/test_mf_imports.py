"""MF Central Excel import, the single "Mutual Funds" account, and
duplicate detection across statements."""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.services.importers import amfi_lookup
from app.services.importers.amfi_lookup import AmfiScheme, _tokenise
from tests.test_importers import ZERODHA_CSV, _auth_client

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

HDFC_MID = "HDFC Mid Cap Fund - Direct Plan - Growth Option"
HDFC_MID_ISIN = "INF179K01XQ0"
MOTILAL = "Motilal Oswal Midcap Fund - Regular Plan Growth"


def _scheme(code: str, isin: str, name: str, nav: str | None = None) -> AmfiScheme:
    return AmfiScheme(
        code=code, isin=isin, name=name, tokens=_tokenise(name),
        nav=Decimal(nav) if nav else None,
    )


@pytest.fixture(autouse=True)
def _amfi(monkeypatch: pytest.MonkeyPatch) -> None:
    pool = [
        _scheme("118989", HDFC_MID_ISIN, HDFC_MID, "233.24"),
        _scheme("105758", "INF179K01CR2", "HDFC Mid Cap Fund - Regular Plan - Growth Option"),
        # AMFI publishes these four with no plan/option columns.
        _scheme("127039", "INF247L01411", "Motilal Oswal Midcap Fund", "104.94"),
        _scheme("127040", "INF247L01437", "Motilal Oswal Midcap Fund", "47.42"),
        _scheme("127042", "INF247L01445", "Motilal Oswal Midcap Fund", "121.55"),
        _scheme("127044", "INF247L01460", "Motilal Oswal Midcap Fund", "49.58"),
    ]
    monkeypatch.setattr(amfi_lookup, "_load_amfi_index", lambda *a, **kw: pool)
    amfi_lookup.reset_cache()


def _title_rows(ws) -> None:
    ws.append(["Name", "Test Investor"])
    ws.append(["Mobile Number", "+910000000000"])
    ws.append(["PAN", "ABCDE1234F"])
    ws.append([" ", " "])
    ws.append(["From Date", "01-Jan-2024"])
    ws.append(["To Date", "24-Dec-2026"])
    ws.append([])


def _mfcentral_xlsx(tx_rows: list[list[str]]) -> bytes:
    wb = Workbook()
    pf = wb.active
    pf.title = "Portfolio Details"
    _title_rows(pf)
    pf.append(["Total Investments", "Current Portfolio Value", "Profit/Loss"])
    pf.append([3000.0, 3500.0, 500.0])
    pf.append([])
    pf.append(["Scheme Name", "AMC Name", "Category", "Folio No.", "Invested Value",
               "Current Value", "Returns", "Units"])
    pf.append([HDFC_MID + " ", "HDFC Mutual Fund", "Equity", "12345678", "2000",
               "2332.40", "332.40", "10.000"])
    pf.append([MOTILAL, "Motilal Oswal Mutual Fund", "Equity", "91011121314", "1000",
               "1049.40", "49.40", "10.000"])
    tx = wb.create_sheet("Transaction Details")
    _title_rows(tx)
    tx.append(["Scheme Name", "Transaction Description", "Date", "NAV", "Units", "Amount"])
    for r in tx_rows:
        tx.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


STANDARD_ROWS = [
    [HDFC_MID + " ", "Purchase Online", "05-Aug-2025", "200.000", "5.000", "1000.00"],
    [HDFC_MID + " ", "SIP Purchase - Instalment 1/120 - ARN-000000/E000000",
     "05-Sep-2025", "200.000", "5.000", "1000.00"],
    [HDFC_MID + " ", "Address Updated from KRA Data", "06-Sep-2025", "", "", ""],
    [HDFC_MID + " ", "Registration of Nominee", "07-Sep-2025", "", "", ""],
    [MOTILAL, "Systematic Investment (1/12)", "10-Sep-2025", "100.000", "10.000", "1000.00"],
]

# Coin tradebook for the same HDFC fund: the same two purchases MF Central lists.
COIN_CSV = b"""symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time
HDFC MID CAP FUND - DIRECT PLAN - GROWTH OPTION,INF179K01XQ0,2025-08-05,BSE,MF,,buy,false,5.000,200.000,C1,O1,2025-08-05T00:00:00
HDFC MID CAP FUND - DIRECT PLAN - GROWTH OPTION,INF179K01XQ0,2025-09-04,BSE,MF,,buy,false,5.000,200.000,C2,O2,2025-09-04T00:00:00
"""


def _account(client: TestClient, h: dict[str, str], name: str, broker_type: str) -> int:
    return client.post(
        "/api/v1/accounts", json={"name": name, "broker_type": broker_type}, headers=h
    ).json()["id"]


def _upload_mfcentral(client: TestClient, h: dict[str, str], data: bytes):
    return client.post(
        "/api/v1/imports/mfcentral",
        files={"file": ("cas_detailed_report.xlsx", io.BytesIO(data), XLSX)},
        headers=h,
    )


def _holdings(client: TestClient, h: dict[str, str]) -> list[dict]:
    return client.get("/api/v1/holdings?include_closed=true", headers=h).json()["items"]


def _units_by_isin(client: TestClient, h: dict[str, str]) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for i in _holdings(client, h):
        key = i["isin"] or i["asset_name"]
        out[key] = out.get(key, Decimal(0)) + Decimal(i["qty"])
    return out


def test_mfcentral_xlsx_imports_into_one_mutual_funds_account() -> None:
    client, h = _auth_client()
    try:
        r = _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS))
        assert r.status_code == 201, r.text
        s = r.json()["summary"]
        assert r.json()["source"] == "mfcentral_xlsx"
        assert s["transactions_created"] == 3  # admin rows skipped
        assert s["accounts_created"] == 1

        accounts = client.get("/api/v1/accounts", headers=h).json()
        assert [(a["name"], a["broker_type"]) for a in accounts] == [
            ("Mutual Funds", "mutual_fund")
        ]

        txs = client.get("/api/v1/transactions", headers=h).json()
        txs = txs["items"] if isinstance(txs, dict) else txs
        assert sorted(t["type"] for t in txs) == ["BUY", "SIP", "SIP"]
        assert any(t.get("notes") == "Folio 12345678" for t in txs)

        # Both schemes resolved to an AMFI ISIN: HDFC by name, Motilal (four
        # unlabelled AMFI variants) by its NAV of 1049.40 / 10 ≈ 104.94.
        units = _units_by_isin(client, h)
        assert units[HDFC_MID_ISIN] == Decimal("10")
        assert units["INF247L01411"] == Decimal("10")
        assert not s["warnings"]

        # Same file again → duplicate import, nothing added.
        assert _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS)).json()["duplicate"]
    finally:
        client.__exit__(None, None, None)


def test_newer_mfcentral_report_only_adds_new_rows() -> None:
    client, h = _auth_client()
    try:
        _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS))
        newer = STANDARD_ROWS + [
            [HDFC_MID + " ", "SIP Purchase - Instalment 2/120 - ARN-000000/E000000",
             "06-Oct-2025", "210.000", "4.762", "1000.00"],
        ]
        r = _upload_mfcentral(client, h, _mfcentral_xlsx(newer))
        assert r.json()["summary"]["transactions_created"] == 1
        assert r.json()["summary"]["transactions_skipped"] == 3
        assert _units_by_isin(client, h)[HDFC_MID_ISIN] == Decimal("14.762")
    finally:
        client.__exit__(None, None, None)


def test_fund_rename_between_reports_does_not_reimport_rows() -> None:
    client, h = _auth_client()
    try:
        _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS))
        renamed = "HDFC Mid Cap Fund - Direct Plan - Growth Option (formerly HDFC Mid-Cap Opp)"
        rows = [[renamed if r[0].strip() == HDFC_MID else r[0], *r[1:]] for r in STANDARD_ROWS]
        r = _upload_mfcentral(client, h, _mfcentral_xlsx(rows))
        assert r.json()["summary"]["transactions_created"] == 0
        assert _units_by_isin(client, h)[HDFC_MID_ISIN] == Decimal("10")
    finally:
        client.__exit__(None, None, None)


@pytest.mark.parametrize("coin_first", [True, False])
def test_coin_tradebook_and_mfcentral_do_not_double_count(coin_first: bool) -> None:
    client, h = _auth_client()
    try:
        coin_acc = _account(client, h, "Zerodha Coin", "zerodha_coin")

        def upload_coin():
            return client.post(
                f"/api/v1/imports/zerodha?account_id={coin_acc}",
                files={"file": ("coin.csv", io.BytesIO(COIN_CSV), "text/csv")},
                headers=h,
            )

        if coin_first:
            assert upload_coin().json()["summary"]["transactions_created"] == 2
            r = _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS))
        else:
            _upload_mfcentral(client, h, _mfcentral_xlsx(STANDARD_ROWS))
            r = upload_coin()
        s = r.json()["summary"]
        # The two HDFC purchases are in both files; one Coin row is dated a
        # day before MF Central's allotment date and still matches.
        assert s["transactions_created"] == (1 if coin_first else 0)
        assert any("another statement" in w for w in s["warnings"])

        # Coin MF rows went to the shared MF account, not the Coin account.
        txs = client.get("/api/v1/transactions", headers=h).json()
        txs = txs["items"] if isinstance(txs, dict) else txs
        assert all(t["account_id"] != coin_acc for t in txs)
        assert _units_by_isin(client, h)[HDFC_MID_ISIN] == Decimal("10")
    finally:
        client.__exit__(None, None, None)


def test_same_tradebook_into_two_accounts_is_not_double_counted() -> None:
    client, h = _auth_client()
    try:
        a = _account(client, h, "Zerodha A", "zerodha_demat")
        b = _account(client, h, "Zerodha B", "zerodha_demat")
        client.post(
            f"/api/v1/imports/zerodha?account_id={a}",
            files={"file": ("tb.csv", io.BytesIO(ZERODHA_CSV), "text/csv")},
            headers=h,
        )
        # Different bytes (extra newline) so the file-hash check doesn't catch it.
        r = client.post(
            f"/api/v1/imports/zerodha?account_id={b}",
            files={"file": ("tb2.csv", io.BytesIO(ZERODHA_CSV + b"\n"), "text/csv")},
            headers=h,
        )
        assert r.json()["summary"]["transactions_created"] == 0
        assert r.json()["summary"]["transactions_skipped"] == 4
    finally:
        client.__exit__(None, None, None)


def test_identical_same_day_orders_from_one_broker_are_both_kept() -> None:
    client, h = _auth_client()
    try:
        acc = _account(client, h, "Zerodha", "zerodha_demat")
        csv_data = (
            b"symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\n"
            b"ITC,INE154A01025,2025-01-10,NSE,EQ,EQ,buy,false,10,450,T1,O1,2025-01-10T09:30:00\n"
            b"ITC,INE154A01025,2025-01-10,NSE,EQ,EQ,buy,false,10,450,T2,O2,2025-01-10T11:00:00\n"
        )
        r = client.post(
            f"/api/v1/imports/zerodha?account_id={acc}",
            files={"file": ("tb.csv", io.BytesIO(csv_data), "text/csv")},
            headers=h,
        )
        assert r.json()["summary"]["transactions_created"] == 2
        assert _units_by_isin(client, h)["INE154A01025"] == Decimal("20")
    finally:
        client.__exit__(None, None, None)


def test_mfcentral_rejects_non_excel_and_missing_sheet() -> None:
    client, h = _auth_client()
    try:
        r = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("x.pdf", io.BytesIO(b"%PDF-1.4 not excel"), "application/pdf")},
            headers=h,
        )
        assert r.status_code == 422 and "Excel" in r.json()["detail"]

        wb = Workbook()
        wb.active.title = "Something Else"
        buf = io.BytesIO()
        wb.save(buf)
        r = _upload_mfcentral(client, h, buf.getvalue())
        assert r.status_code == 422 and "Transaction Details" in r.json()["detail"]
    finally:
        client.__exit__(None, None, None)


def test_mfcentral_handles_redemption_and_unknown_rows() -> None:
    client, h = _auth_client()
    try:
        rows = STANDARD_ROWS + [
            [HDFC_MID + " ", "Redemption - ELECTRONIC PAYMENT", "01-Nov-2025", "220.000",
             "-2.000", "-440.00"],
            [HDFC_MID + " ", "Some New Row Type 42", "02-Nov-2025", "220.000", "1.000", "220.00"],
        ]
        s = _upload_mfcentral(client, h, _mfcentral_xlsx(rows)).json()["summary"]
        assert s["transactions_created"] == 4
        assert any("Some New Row Type ##" in w for w in s["warnings"])
        assert _units_by_isin(client, h)[HDFC_MID_ISIN] == Decimal("8")
    finally:
        client.__exit__(None, None, None)
