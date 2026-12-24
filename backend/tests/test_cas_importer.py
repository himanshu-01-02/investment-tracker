"""CAS PDF importer tests.

We mock ``casparser.read_cas_pdf`` so we don't need a real (encrypted) PDF in
the repo. The mock returns a hand-built ``CASData`` model with two folios
across two AMCs and a representative mix of transaction types.
"""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import casparser
from casparser.exceptions import CASParseError
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.importers import ParseError
from app.services.importers.cas import parse_cas_pdf


def _build_cas_data(*, cas_type: str = "DETAILED"):
    """Construct a casparser CASData model with deterministic content."""
    from casparser.types import (
        CASData,
        CASFileType,
        FileType,
        Folio,
        InvestorInfo,
        Scheme,
        SchemeValuation,
        StatementPeriod,
        TransactionData,
        TransactionType as CTxType,
    )

    folio_hdfc = Folio(
        folio="9999999/00",
        amc="HDFC ASSET MANAGEMENT COMPANY LIMITED",
        PAN="ABCDE1234F",
        schemes=[
            Scheme(
                scheme="HDFC Top 100 Fund - Direct Plan - Growth",
                rta_code="H1234",
                rta="CAMS",
                type="EQUITY",
                isin="INF179K01YV8",
                amfi="119551",
                open=Decimal("0"),
                close=Decimal("60.000"),
                close_calculated=Decimal("60.000"),
                valuation=SchemeValuation(
                    date=date(2024, 12, 31),
                    nav=Decimal("1100.0000"),
                    value=Decimal("66000.0000"),
                ),
                transactions=[
                    TransactionData(
                        date=date(2024, 1, 15),
                        description="Purchase",
                        amount=Decimal("50000.00"),
                        units=Decimal("50.000"),
                        nav=Decimal("1000.0000"),
                        balance=Decimal("50.000"),
                        type=CTxType.PURCHASE,
                    ),
                    TransactionData(
                        date=date(2024, 4, 1),
                        description="SIP Installment",
                        amount=Decimal("10000.00"),
                        units=Decimal("10.000"),
                        nav=Decimal("1000.0000"),
                        balance=Decimal("60.000"),
                        type=CTxType.PURCHASE_SIP,
                    ),
                    # Tax row — must be skipped & counted as a warning.
                    TransactionData(
                        date=date(2024, 4, 1),
                        description="Stamp Duty",
                        amount=Decimal("0.50"),
                        units=Decimal("0.000"),
                        nav=Decimal("0"),
                        balance=Decimal("60.000"),
                        type=CTxType.STAMP_DUTY_TAX,
                    ),
                ],
            )
        ],
    )

    folio_axis = Folio(
        folio="1111111/22",
        amc="AXIS MUTUAL FUND",
        PAN="ABCDE1234F",
        schemes=[
            Scheme(
                scheme="Axis Liquid Fund - Direct Growth",
                rta_code="A001",
                rta="KFINTECH",
                type="DEBT",
                isin="INF846K01CC8",
                amfi="120505",
                open=Decimal("0"),
                close=Decimal("0"),
                close_calculated=Decimal("0"),
                valuation=SchemeValuation(
                    date=date(2024, 12, 31),
                    nav=Decimal("2500.0000"),
                    value=Decimal("0.0000"),
                ),
                transactions=[
                    TransactionData(
                        date=date(2024, 6, 1),
                        description="Purchase",
                        amount=Decimal("25000.00"),
                        units=Decimal("10.000"),
                        nav=Decimal("2500.0000"),
                        balance=Decimal("10.000"),
                        type=CTxType.PURCHASE,
                    ),
                    TransactionData(
                        date=date(2024, 9, 1),
                        description="Redemption",
                        amount=Decimal("26000.00"),
                        units=Decimal("-10.000"),  # casparser reports negative units
                        nav=Decimal("2600.0000"),
                        balance=Decimal("0.000"),
                        type=CTxType.REDEMPTION,
                    ),
                ],
            )
        ],
    )

    return CASData(
        statement_period=StatementPeriod(from_="01-Jan-2024", to="31-Dec-2024"),
        folios=[folio_hdfc, folio_axis],
        investor_info=InvestorInfo(name="TEST USER", email="t@x.com", address="", mobile=""),
        cas_type=getattr(CASFileType, cas_type),
        file_type=FileType.CAMS,
        parse_warnings=[],
    )


# ---------- parser-level tests ----------


def test_parse_cas_normalises_folios_schemes_and_transactions() -> None:
    fake = _build_cas_data()
    with patch("casparser.read_cas_pdf", return_value=fake):
        stmt = parse_cas_pdf(b"fake-pdf-bytes", password="ABCDE1234F")

    assert stmt.source == "cams_cas_pdf"
    # Every folio goes into the single "Mutual Funds" account; the folio is
    # kept on each transaction's notes.
    assert [a.name for a in stmt.accounts.values()] == ["Mutual Funds"]
    assert {t.account_key for t in stmt.transactions} == {"mutual_funds"}
    assert any("Hdfc folio 9999999/00" in (t.notes or "") for t in stmt.transactions)
    assert any("Axis folio 1111111/22" in (t.notes or "") for t in stmt.transactions)

    # Two unique schemes → two ParsedAssets.
    assert len(stmt.assets) == 2
    isins = {a.isin for a in stmt.assets.values()}
    assert isins == {"INF179K01YV8", "INF846K01CC8"}

    # 2 HDFC (PURCHASE, PURCHASE_SIP) + 2 Axis (PURCHASE, REDEMPTION) = 4 txns
    # (the STAMP_DUTY_TAX row is skipped and recorded as a warning).
    assert len(stmt.transactions) == 4
    types = sorted(t.type.value for t in stmt.transactions)
    # SELL for redemption, BUY/SIP for the rest.
    assert types == ["BUY", "BUY", "SELL", "SIP"]

    # Redemption qty must be positive in our model (direction = SELL).
    sell = next(t for t in stmt.transactions if t.type.value == "SELL")
    assert sell.qty == Decimal("10.000")

    # Skipped tax row recorded in warnings.
    assert any("STT" in w or "stamp" in w.lower() or "tax" in w.lower() for w in stmt.warnings)


def test_parse_cas_rejects_summary_cas() -> None:
    fake = _build_cas_data(cas_type="SUMMARY")
    with patch("casparser.read_cas_pdf", return_value=fake):
        with pytest.raises(ParseError, match="Summary"):
            parse_cas_pdf(b"x", password="ABCDE1234F")


def test_parse_cas_rejects_nsdl_cas() -> None:
    from casparser.types import (
        DematAccount,
        FileType,
        InvestorInfo,
        NSDLCASData,
        StatementPeriod,
    )

    fake = NSDLCASData(
        accounts=[
            DematAccount(
                name="ZERODHA BROKING LIMITED",
                type="CDSL",
                dp_id="12081600",
                client_id="00000000",
                folios=0,
                balance=Decimal("0"),
                owners=[],
                equities=[],
                mutual_funds=[],
                bonds=[],
            )
        ],
        statement_period=StatementPeriod(from_="01-Jan-2024", to="31-Dec-2024"),
        investor_info=InvestorInfo(name="TEST USER", email="t@x.com", address="", mobile=""),
        file_type=FileType.NSDL,
    )
    with patch("casparser.read_cas_pdf", return_value=fake):
        with pytest.raises(ParseError, match="NSDL/CDSL"):
            parse_cas_pdf(b"x", password="ABCDE1234F")


def test_parse_cas_wrong_password_raises_parse_error() -> None:
    from casparser.exceptions import IncorrectPasswordError

    with patch("casparser.read_cas_pdf", side_effect=IncorrectPasswordError("bad")):
        with pytest.raises(ParseError, match="password"):
            parse_cas_pdf(b"x", password="WRONG")


# ---------- end-to-end endpoint tests ----------


def _register_and_login(client: TestClient, email: str = "owner@example.com") -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "supersecret123"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "supersecret123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_cas_endpoint_creates_accounts_assets_and_transactions() -> None:
    fake = _build_cas_data()
    with TestClient(app) as client:
        h = _register_and_login(client)
        with patch("casparser.read_cas_pdf", return_value=fake):
            r = client.post(
                "/api/v1/imports/cas",
                data={"password": "ABCDE1234F"},
                files={"file": ("cas.pdf", io.BytesIO(b"fake-pdf-bytes"), "application/pdf")},
                headers=h,
            )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source"] == "cams_cas_pdf"
        assert body["duplicate"] is False
        s = body["summary"]
        assert s["accounts_created"] == 1
        assert s["accounts_matched"] == 0
        assert s["assets_created"] == 2
        assert s["transactions_created"] == 4
        assert s["transactions_skipped"] == 0
        assert s["warnings"]  # at least one (the skipped tax row)

        # One shared MF account now exists under the user.
        accounts = client.get("/api/v1/accounts", headers=h).json()
        names = sorted(a["name"] for a in accounts)
        assert names == ["Mutual Funds"]
        for a in accounts:
            assert a["broker_type"] == "mutual_fund"

        # Holdings reflect the txns: HDFC has 60 units net, Axis is fully redeemed.
        items = {i["asset_name"]: i for i in client.get("/api/v1/holdings", headers=h).json()["items"]}
        assert "HDFC Top 100 Fund - Direct Plan - Growth" in items
        assert Decimal(items["HDFC Top 100 Fund - Direct Plan - Growth"]["qty"]) == Decimal("60")
        # Axis has qty=0 → hidden by default (include_closed=False).
        assert "Axis Liquid Fund - Direct Growth" not in items


def test_cas_endpoint_is_idempotent_on_duplicate_upload() -> None:
    fake = _build_cas_data()
    with TestClient(app) as client:
        h = _register_and_login(client)
        with patch("casparser.read_cas_pdf", return_value=fake):
            r1 = client.post(
                "/api/v1/imports/cas",
                data={"password": "ABCDE1234F"},
                files={"file": ("cas.pdf", io.BytesIO(b"same-bytes"), "application/pdf")},
                headers=h,
            )
            r2 = client.post(
                "/api/v1/imports/cas",
                data={"password": "ABCDE1234F"},
                files={"file": ("cas.pdf", io.BytesIO(b"same-bytes"), "application/pdf")},
                headers=h,
            )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r2.json()["duplicate"] is True
        assert r2.json()["id"] == r1.json()["id"]


def test_cas_endpoint_accepts_missing_password() -> None:
    fake = _build_cas_data()
    with TestClient(app) as client:
        h = _register_and_login(client)
        with patch("casparser.read_cas_pdf", return_value=fake):
            r = client.post(
                "/api/v1/imports/cas",
                files={"file": ("cas.pdf", io.BytesIO(b"fake-pdf-bytes"), "application/pdf")},
                headers=h,
            )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source"] == "cams_cas_pdf"
        assert body["duplicate"] is False


def test_parse_cas_pdf_supports_mf_central_fallback() -> None:
    fake = _build_cas_data()
    call_count = {"count": 0}

    def fake_read_cas_pdf(file, password, *args, **kwargs):
        call_count["count"] += 1
        if call_count["count"] == 1:
            raise CASParseError(
                "Could not identify the CAS issuer. Supported issuers are CAMS, KFintech, NSDL, and CDSL."
            )
        return fake

    with patch("casparser.read_cas_pdf", side_effect=fake_read_cas_pdf):
        with patch("app.services.importers.cas._read_text_sample", return_value="MF Central Consolidated Account Statement"):
            stmt = parse_cas_pdf(b"fake-pdf-bytes", password=None)

    assert stmt is not None
    assert call_count["count"] == 2


def test_cas_endpoint_dedupes_overlapping_periods() -> None:
    """A second CAS containing the same transactions (different bytes, e.g.
    expanded date range) must skip rows with matching external_ref."""
    fake = _build_cas_data()
    with TestClient(app) as client:
        h = _register_and_login(client)
        with patch("casparser.read_cas_pdf", return_value=fake):
            r1 = client.post(
                "/api/v1/imports/cas",
                data={"password": "ABCDE1234F"},
                files={"file": ("cas1.pdf", io.BytesIO(b"bytes-v1"), "application/pdf")},
                headers=h,
            )
            r2 = client.post(
                "/api/v1/imports/cas",
                data={"password": "ABCDE1234F"},
                files={"file": ("cas2.pdf", io.BytesIO(b"bytes-v2"), "application/pdf")},
                headers=h,
            )
        assert r1.status_code == 201
        assert r2.status_code == 201
        s2 = r2.json()["summary"]
        # Same parsed transactions → all should be deduped.
        assert s2["transactions_created"] == 0
        assert s2["transactions_skipped"] == 4
        # Accounts already exist → matched, not created.
        assert s2["accounts_created"] == 0
        assert s2["accounts_matched"] == 1


def test_cas_endpoint_requires_auth() -> None:
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/imports/cas",
            data={"password": "X"},
            files={"file": ("cas.pdf", io.BytesIO(b"x"), "application/pdf")},
        )
        assert r.status_code == 401


def test_cas_endpoint_wrong_password_returns_422() -> None:
    from casparser.exceptions import IncorrectPasswordError

    with TestClient(app) as client:
        h = _register_and_login(client)
        with patch("casparser.read_cas_pdf", side_effect=IncorrectPasswordError("bad")):
            r = client.post(
                "/api/v1/imports/cas",
                data={"password": "WRONG"},
                files={"file": ("cas.pdf", io.BytesIO(b"x"), "application/pdf")},
                headers=h,
            )
        assert r.status_code == 422
        assert "password" in r.json()["detail"].lower()
