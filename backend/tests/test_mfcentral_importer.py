"""Tests for the MF Central CAS Summary importer.

We mock ``_extract_text_pages`` so we don't need to ship a real PDF in the
repo. The mock returns text matching what ``pdfplumber.extract_text()``
produces on the user's actual MF Central Summary PDF (see the attached
sample in chat history dated 15-Jun-2026).
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.main import app
from app.models.account import Account
from app.models.asset import Asset
from app.models.enums import AssetClass, BrokerType, TransactionType
from app.models.snapshot import Import
from app.models.transaction import Transaction
from app.services.importers import ParseError
from app.services.importers.mfcentral import (
    SOURCE,
    parse_mfcentral_pdf,
)

# Mirrors the layout of the user's MF Central Summary PDF (15-Jun-2026).
# Note the multi-line scheme name for NIPPON INDIA MULTI CAP and the
# parenthesised negative gain for Motilal Oswal Midcap.
# Mirrors the layout of the user's MF Central Summary PDF (15-Jun-2026) AS
# pdfplumber extracts it: visual columns are interleaved into 2 lines per row
# (scheme + 3 amounts on line A, then "(±%) folio units date nav" on line B).
# Wrapped scheme names (NIPPON) put the name on its own preceding lines and
# the amounts line then has no scheme prefix. Negative gain (Motilal) uses
# accounting parentheses.
_SAMPLE_TEXT = """\
Consolidated Account Summary
( As on Date: 15-Jun-2026 )
SoA Holdings Demat Holdings
Invested Value
(INR)
Market Value
(INR)
Gain/Loss
(Absolute)
Balance
Units Folio No. Scheme Details NAV Date NAV
ICICI Prudential Business Cycle Fund Growth 50,000.00 73,747.84 23,747.84
(+47.50%) 29407409 3,044.915 12-Jun-2026 24.22
quant Flexi Cap Fund - Regular Plan - Growth 54,997.36 61,848.71 6,851.35
(+12.50%) 51042996041 582.390 12-Jun-2026 106.1981
ICICI Prudential India Opportunities Fund Growth 52,500.00 58,012.38 5,512.38
(+10.50%) 29407409 1,638.305 12-Jun-2026 35.41
NIPPON INDIA MULTI CAP FUND - GROWTH PLAN
GROWTH OPTION
22,498.92 23,482.67 983.75
(+4.40%) 477375298187 80.001 12-Jun-2026 293.5297
Motilal Oswal Midcap Fund - Regular Plan Growth 22,500.00 20,605.77 (1,894.23)
(-8.40%) 91087688916 227.357 12-Jun-2026 90.6318
Total 2,37,697.37
"""


def _mock_pages(_content: bytes, _password: str | None) -> list[str]:
    return [_SAMPLE_TEXT]


# pdfplumber's structured `extract_tables()` output for the same PDF would
# look like this (the way our parser actually consumes it now). We hand-craft
# it instead of relying on the brittle text-reflow heuristic.
_SAMPLE_TABLE = [
    [
        "Folio No.",
        "Scheme Details",
        "Invested Value\n(INR)",
        "Balance\nUnits",
        "NAV Date",
        "NAV",
        "Market Value\n(INR)",
        "Gain/Loss\n(Absolute)",
    ],
    [
        "29407409",
        "ICICI Prudential Business Cycle Fund Growth",
        "50,000.00",
        "3,044.915",
        "12-Jun-2026",
        "24.22",
        "73,747.84",
        "23,747.84\n(+47.50%)",
    ],
    [
        "51042996041",
        "quant Flexi Cap Fund - Regular Plan - Growth",
        "54,997.36",
        "582.390",
        "12-Jun-2026",
        "106.1981",
        "61,848.71",
        "6,851.35\n(+12.50%)",
    ],
    [
        "29407409",
        "ICICI Prudential India Opportunities Fund Growth",
        "52,500.00",
        "1,638.305",
        "12-Jun-2026",
        "35.41",
        "58,012.38",
        "5,512.38\n(+10.50%)",
    ],
    [
        "477375298187",
        "NIPPON INDIA MULTI CAP FUND - GROWTH PLAN\nGROWTH OPTION",
        "22,498.92",
        "80.001",
        "12-Jun-2026",
        "293.5297",
        "23,482.67",
        "983.75\n(+4.40%)",
    ],
    [
        "91087688916",
        "Motilal Oswal Midcap Fund - Regular Plan Growth",
        "22,500.00",
        "227.357",
        "12-Jun-2026",
        "90.6318",
        "20,605.77",
        "(1,894.23)\n(-8.40%)",
    ],
    ["", "", "", "", "", "", "Total", "2,37,697.37"],
]


def _patch_extraction(
    *,
    tables: list[list[list[str]]] | None = None,
    text: str | list[str] | None = None,
):
    """Patch BOTH extract_tables and extract_text_pages for a unit test.

    Default: real-PDF-shaped tables + the sample text. Pass ``tables=[]`` to
    force the text-fallback path; pass ``text=[]`` to force a no-text scenario.
    """
    from contextlib import ExitStack

    if tables is None:
        tables = [_SAMPLE_TABLE]
    if text is None:
        text = [_SAMPLE_TEXT]
    elif isinstance(text, str):
        text = [text]

    stack = ExitStack()

    class _Ctx:
        def __enter__(self):
            stack.enter_context(
                patch(
                    "app.services.importers.mfcentral._extract_tables",
                    return_value=tables,
                )
            )
            stack.enter_context(
                patch(
                    "app.services.importers.mfcentral._extract_text_pages",
                    return_value=text,
                )
            )
            return self

        def __exit__(self, *args):
            stack.close()

    return _Ctx()


def test_parse_mfcentral_extracts_all_soa_rows() -> None:
    with _patch_extraction():
        stmt = parse_mfcentral_pdf(b"fake-pdf-bytes")

    assert stmt.source == SOURCE
    assert len(stmt.transactions) == 5
    # 4 distinct folios (29407409 appears twice).
    assert len(stmt.accounts) == 4
    # 5 distinct schemes.
    assert len(stmt.assets) == 5

    by_scheme = {t.asset_key: t for t in stmt.transactions}
    # Basic shape on a clean positive row.
    icici_bc = by_scheme["mfcentral:scheme:icici prudential business cycle fund growth"]
    assert icici_bc.type == TransactionType.BUY
    assert icici_bc.qty == Decimal("3044.915")
    assert icici_bc.amount_native == Decimal("50000.00")
    assert icici_bc.price_native == (Decimal("50000.00") / Decimal("3044.915")).quantize(
        Decimal("0.0001")
    )
    # Trade date should be the snapshot "As on Date", not the per-row NAV date.
    assert icici_bc.trade_date.isoformat() == "2026-06-15"
    # external_ref is stable across re-imports.
    assert icici_bc.external_ref == (
        "mfcentral:29407409:icici prudential business cycle fund growth"
    )

    # Two schemes under the same folio share the account.
    assert (
        by_scheme["mfcentral:scheme:icici prudential india opportunities fund growth"].account_key
        == icici_bc.account_key
        == "mfcentral:folio:29407409"
    )


def test_parse_mfcentral_handles_wrapped_scheme_name() -> None:
    with _patch_extraction():
        stmt = parse_mfcentral_pdf(b"x")

    nippon_key = next(k for k in stmt.assets if "nippon" in k)
    asset = stmt.assets[nippon_key]
    # The continuation line ("GROWTH OPTION") must be glued back onto the name.
    assert "GROWTH PLAN" in asset.name
    assert "GROWTH OPTION" in asset.name


def test_parse_mfcentral_classifies_assets_as_mf() -> None:
    with _patch_extraction():
        stmt = parse_mfcentral_pdf(b"x")
    assert all(a.asset_class == AssetClass.MF_EQUITY for a in stmt.assets.values())


def test_parse_mfcentral_falls_back_to_text_when_no_tables() -> None:
    """If extract_tables() returns nothing (e.g. malformed PDF rendering),
    the text-based heuristic should still produce rows."""
    with _patch_extraction(tables=[]):
        stmt = parse_mfcentral_pdf(b"x")
    assert len(stmt.transactions) == 5


def test_parse_mfcentral_skips_demat_table() -> None:
    """A second table whose header has an ISIN column (Demat Holdings) is
    silently skipped \u2014 we only ingest the SoA table."""
    demat_table = [
        ["ISIN", "Folio No.", "Scheme Details", "Units"],
        ["INF179K01YV8", "1234567890", "HDFC Top 100", "100"],
    ]
    with _patch_extraction(tables=[_SAMPLE_TABLE, demat_table]):
        stmt = parse_mfcentral_pdf(b"x")
    assert len(stmt.transactions) == 5  # Demat row is ignored


def test_parse_mfcentral_empty_pdf_raises() -> None:
    with pytest.raises(ParseError, match="Empty file"):
        parse_mfcentral_pdf(b"")


def test_parse_mfcentral_no_rows_raises() -> None:
    with _patch_extraction(tables=[], text=["Just a cover page with no rows"]):
        with pytest.raises(ParseError, match="No SoA Holdings rows"):
            parse_mfcentral_pdf(b"x")


@pytest.fixture
def auth_client(user) -> tuple[TestClient, str]:
    from app.core.security import create_access_token

    token = create_access_token(subject=str(user.id))
    client = TestClient(app)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client, token


def test_mfcentral_endpoint_creates_accounts_and_transactions(
    session, user, auth_client
) -> None:
    client, _ = auth_client
    with _patch_extraction():
        resp = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("statement.pdf", b"first-snapshot", "application/pdf")},
            data={"password": ""},
        )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source"] == SOURCE
    assert body["duplicate"] is False
    assert body["summary"]["transactions_created"] == 5
    assert body["summary"]["accounts_created"] == 4
    assert body["summary"]["assets_created"] == 5

    session.expire_all()
    accs = session.exec(
        select(Account).where(
            Account.user_id == user.id,
            Account.broker_type == BrokerType.MUTUAL_FUND,
        )
    ).all()
    assert len(accs) == 4
    assert all(a.name.startswith("MF Central - ") for a in accs)

    txs = session.exec(select(Transaction)).all()
    assert len(txs) == 5
    assert all(t.type == TransactionType.BUY for t in txs)


def test_mfcentral_endpoint_idempotent_on_same_pdf(session, user, auth_client) -> None:
    client, _ = auth_client
    with _patch_extraction():
        first = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s.pdf", b"same-bytes", "application/pdf")},
        )
        second = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s.pdf", b"same-bytes", "application/pdf")},
        )
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["duplicate"] is True
    assert second.json()["id"] == first.json()["id"]
    # No extra transactions on the duplicate upload.
    assert len(session.exec(select(Transaction)).all()) == 5


def test_mfcentral_new_snapshot_replaces_prior(session, user, auth_client) -> None:
    """A second upload with different bytes (i.e. fresh snapshot) replaces
    the first: prior import is reverted, new transactions are inserted."""
    client, _ = auth_client
    with _patch_extraction():
        first = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s1.pdf", b"snap-june", "application/pdf")},
        )
        second = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s2.pdf", b"snap-july", "application/pdf")},
        )
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["duplicate"] is False

    session.expire_all()
    imports = session.exec(
        select(Import).where(Import.user_id == user.id, Import.source == SOURCE)
    ).all()
    assert len(imports) == 2
    # The first import is now marked reverted; the second is active.
    by_hash = {i.file_hash: i for i in imports}
    first_hash = first.json()["file_hash"]
    second_hash = second.json()["file_hash"]
    assert by_hash[first_hash].reverted_at is not None
    assert by_hash[second_hash].reverted_at is None

    # Still 5 transactions total (snapshot replaced, not stacked).
    txs = session.exec(select(Transaction)).all()
    assert len(txs) == 5
    assert all(t.import_id == by_hash[second_hash].id for t in txs)
    # Warning surfaced to user.
    assert any(
        "Replaced 1 prior MF Central snapshot" in w
        for w in second.json()["summary"]["warnings"]
    )


def test_mfcentral_re_upload_after_revert_reimports(session, user, auth_client) -> None:
    """After the user reverts an import, re-uploading the same PDF must
    actually re-import \u2014 not short-circuit as a duplicate. Regression for
    the "File already imported \u2026 No changes" UX bug.
    """
    client, _ = auth_client
    with _patch_extraction():
        first = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s.pdf", b"same-bytes", "application/pdf")},
        )
    assert first.status_code == 201
    import_id = first.json()["id"]
    assert len(session.exec(select(Transaction)).all()) == 5

    # Revert: clears transactions, marks Import.reverted_at.
    rev = client.post(f"/api/v1/imports/{import_id}/revert")
    assert rev.status_code == 200, rev.text
    session.expire_all()
    assert session.exec(select(Transaction)).all() == []

    # Re-upload the SAME bytes \u2014 must succeed with a fresh import row.
    with _patch_extraction():
        again = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s.pdf", b"same-bytes", "application/pdf")},
        )
    assert again.status_code == 201, again.text
    body = again.json()
    assert body["duplicate"] is False
    assert body["summary"]["transactions_created"] == 5
    # Old reverted Import row was deleted; only one active row remains.
    # (We don't assert the id changed — SQLite may reuse autoincrement ids.)
    session.expire_all()
    assert len(session.exec(select(Transaction)).all()) == 5
    imports = session.exec(select(Import)).all()
    assert len(imports) == 1
    assert imports[0].reverted_at is None


def test_mfcentral_endpoint_rejects_unparsable_pdf(session, user, auth_client) -> None:
    client, _ = auth_client
    with _patch_extraction(tables=[], text=["random cover page text"]):
        resp = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("bad.pdf", b"x", "application/pdf")},
        )
    assert resp.status_code == 422
    assert "No SoA Holdings rows" in resp.text


def test_mfcentral_endpoint_wrong_password(session, user, auth_client) -> None:
    """Both extract paths must surface password errors as 422 (not 500)."""
    client, _ = auth_client
    err = ParseError("PDF is password-protected or the supplied password is wrong")
    with patch(
        "app.services.importers.mfcentral._extract_tables",
        side_effect=err,
    ):
        resp = client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("enc.pdf", b"y", "application/pdf")},
            data={"password": "wrong"},
        )
    assert resp.status_code == 422
    assert "password" in resp.text.lower()


# ---------- Manual entry endpoint ----------


def test_mfcentral_manual_entry_creates_holdings(session, user, auth_client) -> None:
    client, _ = auth_client
    payload = {
        "as_of": "2026-06-15",
        "entries": [
            {
                "folio": "29407409",
                "scheme": "ICICI Prudential Business Cycle Fund Growth",
                "invested": "50000.00",
                "units": "3044.915",
                "nav": "24.22",
                "nav_date": "2026-06-12",
            },
            {
                "folio": "29407409",
                "scheme": "ICICI Prudential India Opportunities Fund Growth",
                "invested": "52500.00",
                "units": "1638.305",
                "nav": "35.41",
                "nav_date": "2026-06-12",
            },
        ],
    }
    resp = client.post("/api/v1/imports/mfcentral/manual", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source"] == SOURCE
    assert body["summary"]["transactions_created"] == 2
    assert body["summary"]["accounts_created"] == 1  # shared folio
    assert body["summary"]["assets_created"] == 2

    session.expire_all()
    txs = session.exec(select(Transaction)).all()
    assert len(txs) == 2
    assert all(t.type == TransactionType.BUY for t in txs)


def test_mfcentral_manual_entry_idempotent(session, user, auth_client) -> None:
    client, _ = auth_client
    payload = {
        "as_of": "2026-06-15",
        "entries": [
            {
                "folio": "29407409",
                "scheme": "ICICI Prudential Business Cycle Fund Growth",
                "invested": "50000.00",
                "units": "3044.915",
                "nav": "24.22",
                "nav_date": "2026-06-12",
            }
        ],
    }
    a = client.post("/api/v1/imports/mfcentral/manual", json=payload)
    b = client.post("/api/v1/imports/mfcentral/manual", json=payload)
    assert a.status_code == 201
    assert b.status_code == 201
    assert b.json()["duplicate"] is True
    assert b.json()["id"] == a.json()["id"]
    assert len(session.exec(select(Transaction)).all()) == 1


def test_mfcentral_manual_entry_replaces_prior_pdf_import(
    session, user, auth_client
) -> None:
    """Manual entry uses the same snapshot-replace mechanism as the PDF
    importer, so a manual entry following a PDF reverts the PDF rows."""
    client, _ = auth_client
    with _patch_extraction():
        client.post(
            "/api/v1/imports/mfcentral",
            files={"file": ("s.pdf", b"pdf-bytes", "application/pdf")},
        )
    resp = client.post(
        "/api/v1/imports/mfcentral/manual",
        json={
            "as_of": "2026-06-15",
            "entries": [
                {
                    "folio": "99999999",
                    "scheme": "Manual Test Fund Direct Growth",
                    "invested": "10000.00",
                    "units": "100.0",
                    "nav": "100.0",
                    "nav_date": "2026-06-12",
                }
            ],
        },
    )
    assert resp.status_code == 201
    assert any(
        "Replaced 1 prior MF Central" in w
        for w in resp.json()["summary"]["warnings"]
    )
    session.expire_all()
    txs = session.exec(select(Transaction)).all()
    # Only the 1 manual transaction remains; the 5 PDF ones are deleted.
    assert len(txs) == 1


def test_mfcentral_manual_entry_validates_payload(session, user, auth_client) -> None:
    client, _ = auth_client
    # zero units \u2192 422
    resp = client.post(
        "/api/v1/imports/mfcentral/manual",
        json={
            "entries": [
                {
                    "folio": "29407409",
                    "scheme": "Foo",
                    "invested": "100",
                    "units": "0",
                    "nav": "10",
                    "nav_date": "2026-06-12",
                }
            ]
        },
    )
    assert resp.status_code == 422
    # empty entries \u2192 422
    resp = client.post(
        "/api/v1/imports/mfcentral/manual", json={"entries": []}
    )
    assert resp.status_code == 422

# ---------- AMFI auto-link ----------


def test_manual_entry_links_assets_to_amfi_via_name_match(
    session, user, auth_client, monkeypatch
) -> None:
    """When AMFI's NAVAll has a unique name match, the resulting Asset gets
    its ISIN + scheme code populated so the AMFI price provider can refresh
    its NAV. Without this link the holding would forever show "—" current
    price.
    """
    from app.services.importers import amfi_lookup
    from app.services.importers.amfi_lookup import AmfiScheme, _tokenise

    monkeypatch.setattr(
        amfi_lookup,
        "_load_amfi_index",
        lambda *a, **kw: [
            AmfiScheme(
                code="125354",
                isin="INF247L01023",
                name="Motilal Oswal Midcap Fund - Regular Plan - Growth",
                tokens=_tokenise(
                    "Motilal Oswal Midcap Fund - Regular Plan - Growth"
                ),
            ),
        ],
    )
    amfi_lookup.reset_cache()

    client, _ = auth_client
    resp = client.post(
        "/api/v1/imports/mfcentral/manual",
        json={
            "as_of": "2026-06-15",
            "entries": [
                {
                    "folio": "29407409",
                    "scheme": "Motilal Oswal Midcap Fund - Regular Plan Growth",
                    "invested": "10000",
                    "units": "100",
                    "nav": "100",
                    "nav_date": "2026-06-12",
                }
            ],
        },
    )
    assert resp.status_code == 201, resp.text

    session.expire_all()
    asset = session.exec(
        select(Asset).where(Asset.name.like("Motilal%"))  # type: ignore[attr-defined]
    ).first()
    assert asset is not None
    assert asset.isin == "INF247L01023"
    assert asset.ticker == "125354"


def test_manual_entry_warns_when_amfi_match_ambiguous(auth_client, monkeypatch) -> None:
    from app.services.importers import amfi_lookup
    from app.services.importers.amfi_lookup import AmfiScheme, _tokenise

    monkeypatch.setattr(
        amfi_lookup,
        "_load_amfi_index",
        lambda *a, **kw: [
            AmfiScheme(
                code="120586",
                isin="INF109K01YS5",
                name="ICICI Prudential Business Cycle Fund - Direct Plan - Growth",
                tokens=_tokenise(
                    "ICICI Prudential Business Cycle Fund - Direct Plan - Growth"
                ),
            ),
            AmfiScheme(
                code="120587",
                isin="INF109K01YT3",
                name="ICICI Prudential Business Cycle Fund - Regular Plan - Growth",
                tokens=_tokenise(
                    "ICICI Prudential Business Cycle Fund - Regular Plan - Growth"
                ),
            ),
        ],
    )
    amfi_lookup.reset_cache()

    client, _ = auth_client
    resp = client.post(
        "/api/v1/imports/mfcentral/manual",
        json={
            "as_of": "2026-06-15",
            "entries": [
                {
                    "folio": "29407409",
                    "scheme": "ICICI Prudential Business Cycle Fund Growth",
                    "invested": "10000",
                    "units": "100",
                    "nav": "100",
                    "nav_date": "2026-06-12",
                }
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    warnings = resp.json()["summary"]["warnings"]
    assert any("Ambiguous AMFI match" in w for w in warnings)


def test_manual_entry_explicit_isin_overrides_lookup(
    session, user, auth_client
) -> None:
    """User-provided ISIN/code take precedence over the fuzzy matcher and
    are honoured even when AMFI is unreachable (autouse fixture stubs to
    empty index)."""
    client, _ = auth_client
    resp = client.post(
        "/api/v1/imports/mfcentral/manual",
        json={
            "as_of": "2026-06-15",
            "entries": [
                {
                    "folio": "29407409",
                    "scheme": "Some Random Fund Growth",
                    "invested": "10000",
                    "units": "100",
                    "nav": "100",
                    "nav_date": "2026-06-12",
                    "isin": "INF999X99X99",
                    "scheme_code": "999999",
                }
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    session.expire_all()
    asset = session.exec(
        select(Asset).where(Asset.name == "Some Random Fund Growth")
    ).first()
    assert asset is not None
    assert asset.isin == "INF999X99X99"
    assert asset.ticker == "999999"
