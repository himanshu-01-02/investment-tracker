"""CAMS / KFintech mutual-fund CAS PDF importer.

A CAS (Consolidated Account Statement) is a single password-protected PDF
the investor downloads (free) from camsonline.com or kfintech.com. The
*Detailed* variant lists every transaction across every AMC/folio for a
chosen period — a complete drop-in replacement for logging into each AMC.

Scope of this importer:

* CAMS / KFintech **Detailed** mutual-fund CAS  →  full transaction history.
* CAMS / KFintech **Summary** CAS               →  rejected with 422 (no txns).
* NSDL / CDSL demat CAS                         →  rejected with 422 (holdings
  only, no cost basis); use the Zerodha CSV importer for stocks/ETFs.

We delegate decryption + table parsing to the maintained ``casparser`` library
and only normalise its typed model into our generic :class:`ParsedStatement`
shape.
"""

from __future__ import annotations

import io
import re
from datetime import date as _date
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

import casparser
from casparser.enums import FileType
from casparser.exceptions import CASParseError, IncorrectPasswordError
from casparser.parsers import detect
from casparser.parsers.detect import _read_text_sample

from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
from app.services.importers import (
    ParseError,
    ParsedAccount,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
)

if TYPE_CHECKING:  # pragma: no cover
    from casparser.types import CASData  # noqa: F401


# casparser TransactionType.value → our TransactionType (or None to skip).
# The casparser values are lowercase strings of the auto() name.
_TYPE_MAP: dict[str, TransactionType | None] = {
    "purchase": TransactionType.BUY,
    "purchase_sip": TransactionType.SIP,
    "redemption": TransactionType.SELL,
    "switch_in": TransactionType.BUY,
    "switch_in_merger": TransactionType.BUY,
    "switch_out": TransactionType.SELL,
    "switch_out_merger": TransactionType.SELL,
    "dividend_payout": TransactionType.DIVIDEND,
    "dividend_reinvest": TransactionType.BUY,  # treated as BUY at given NAV
    # Tax adjustments — they reduce net unit balance in the statement but
    # casparser's reconciliation already accounts for them. We skip rather
    # than mis-model them as cost-basis events (they would corrupt FIFO).
    "stt_tax": None,
    "stamp_duty_tax": None,
    "tds_tax": None,
    "segregation": None,  # rare; corporate action on stressed paper
    "misc": None,
    "unknown": None,
    "reversal": None,  # casparser already neutralises a reversed PURCHASE/REDEMPTION
}


def _classify_scheme(scheme_type: str | None, scheme_name: str) -> AssetClass:
    """Map casparser's coarse scheme type to our AssetClass."""
    t = (scheme_type or "").upper()
    if "EQUITY" in t:
        return AssetClass.MF_EQUITY
    if "DEBT" in t or "LIQUID" in t:
        return AssetClass.MF_DEBT
    if "HYBRID" in t or "BALANCED" in t:
        return AssetClass.MF_HYBRID
    # Fall back to a name-based guess so the user gets a sensible default.
    name = scheme_name.upper()
    if any(k in name for k in ("LIQUID", "DEBT", "BOND", "INCOME", "GILT", "OVERNIGHT")):
        return AssetClass.MF_DEBT
    if any(k in name for k in ("HYBRID", "BALANCED", "MULTI ASSET", "ASSET ALLOC")):
        return AssetClass.MF_HYBRID
    return AssetClass.MF_EQUITY


def _to_date(d: _date | str) -> _date:
    if isinstance(d, _date):
        return d
    s = d.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d-%b-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"Unrecognised date in CAS: {s!r}")


def _to_decimal(v: Decimal | float | int | None) -> Decimal:
    if v is None:
        return Decimal(0)
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))


def _short_amc(amc: str) -> str:
    """Trim the verbose AMC name CAMS prints (e.g. 'HDFC ASSET MANAGEMENT
    COMPANY LIMITED' → 'HDFC') for cleaner Account display names."""
    cleaned = amc.upper()
    for tail in (
        " ASSET MANAGEMENT COMPANY LIMITED",
        " ASSET MANAGEMENT LIMITED",
        " ASSET MANAGEMENT CO LTD",
        " MUTUAL FUND",
        " AMC LIMITED",
        " AMC LTD",
        " LIMITED",
        " LTD",
    ):
        if cleaned.endswith(tail):
            cleaned = cleaned[: -len(tail)]
    return cleaned.strip().title()


def _looks_like_mf_central(text: str) -> bool:
    return bool(re.search(r"\bMF\s*Central\b|\bMutual Fund Central\b", text, re.I))


def _parse_mf_central_pdf(content: bytes, password: str | None = None):
    original_detect = detect.detect_file_type
    try:
        for file_type in (FileType.CAMS, FileType.KFINTECH):
            detect.detect_file_type = lambda _pdf_path, _password, *, _doc=None, _file_type=file_type: _file_type
            try:
                return casparser.read_cas_pdf(io.BytesIO(content), password if password else None)
            except CASParseError:
                continue
        raise CASParseError("Could not parse MF Central PDF as CAMS or KFintech.")
    finally:
        detect.detect_file_type = original_detect


def parse_cas_pdf(content: bytes, password: str | None = None) -> ParsedStatement:
    """Parse a CAMS / KFintech Detailed mutual-fund CAS PDF into a
    ParsedStatement that ``commit_statement`` can ingest.

    Raises :class:`ParseError` for:

    * wrong password
    * NSDL/CDSL demat CAS (no transaction history)
    * Summary (non-Detailed) CAMS/KFin CAS
    * any pdf/parse failure surfaced by casparser
    """
    # Import here so the module's top-level import doesn't pull in pypdfium2
    # at app start (saves ~5 MB of RSS for the API process).
    import casparser
    from casparser.types import CASData, NSDLCASData

    try:
        data = casparser.read_cas_pdf(io.BytesIO(content), password if password else None)
    except IncorrectPasswordError as exc:
        raise ParseError("Incorrect PDF password") from exc
    except CASParseError as exc:
        if "Could not identify the CAS issuer" in str(exc):
            try:
                text = _read_text_sample(io.BytesIO(content), password if password else None)
                if _looks_like_mf_central(text):
                    data = _parse_mf_central_pdf(content, password)
                else:
                    raise
            except CASParseError as inner:
                raise ParseError(
                    "Could not parse CAS PDF: unsupported MF Central or non-CAMS/KFin PDF. "
                    "Please upload a CAMS/KFin Detailed CAS PDF or provide a sample for support."
                ) from inner
        else:
            raise ParseError(f"Could not parse CAS PDF: {exc}") from exc
    except Exception as exc:  # casparser raises various subclasses; uniform 422
        raise ParseError(f"Could not parse CAS PDF: {exc}") from exc

    if isinstance(data, NSDLCASData):
        raise ParseError(
            "NSDL/CDSL demat CAS detected. This release imports only CAMS/KFintech "
            "mutual-fund CAS (request a 'Detailed' CAS from camsonline.com or "
            "kfintech.com). For demat (stocks/ETFs), use the Zerodha CSV importer."
        )

    assert isinstance(data, CASData)
    if str(data.cas_type).lower() != "detailed":
        raise ParseError(
            "Summary CAS detected — it has balances but no transactions. "
            "Please request a 'Detailed' CAS instead."
        )

    file_type = str(data.file_type).lower()  # 'cams' or 'kfintech'
    source = f"{file_type}_cas_pdf"
    stmt = ParsedStatement(source=source)
    stmt.warnings.extend(data.parse_warnings or [])

    skipped_tax_rows = 0

    for folio in data.folios:
        amc_short = _short_amc(folio.amc)
        # One Account per (AMC, folio). external_ref is the folio number so
        # re-imports of overlapping CAS periods reuse the same account.
        account_key = f"{amc_short}|{folio.folio}"
        stmt.accounts[account_key] = ParsedAccount(
            name=f"{amc_short} - {folio.folio}",
            broker_type=BrokerType.MUTUAL_FUND,
            currency=Currency.INR,
            external_ref=f"cas:folio:{folio.folio}",
        )

        for scheme in folio.schemes:
            isin = scheme.isin or None
            asset_key = isin or f"scheme:{folio.amc}:{scheme.scheme}"
            if asset_key not in stmt.assets:
                stmt.assets[asset_key] = ParsedAsset(
                    name=scheme.scheme,
                    isin=isin,
                    ticker=scheme.amfi or None,
                    asset_class=_classify_scheme(scheme.type, scheme.scheme),
                    currency=Currency.INR,
                )

            for tx in scheme.transactions:
                t_str = str(tx.type).lower()
                # Some casparser versions return 'TransactionType.PURCHASE' from
                # str() — normalise either form.
                if "." in t_str:
                    t_str = t_str.rsplit(".", 1)[-1]

                mapped = _TYPE_MAP.get(t_str)
                if mapped is None:
                    skipped_tax_rows += 1
                    continue

                tx_date = _to_date(tx.date)
                units = _to_decimal(tx.units)
                nav = _to_decimal(tx.nav)
                amount = _to_decimal(tx.amount)

                # Casparser reports redemption units as negative; normalise
                # to positive qty (TransactionType=SELL conveys direction).
                qty = abs(units)

                # DIVIDEND rows have units=0; preserve cash amount.
                if mapped == TransactionType.DIVIDEND:
                    qty = Decimal(0)

                # Stable per-row idempotency key — survives re-imports of the
                # same CAS period.
                external_ref = (
                    f"cas:{folio.folio}:{isin or scheme.scheme}:"
                    f"{tx_date.isoformat()}:{t_str}:{units}"
                )

                stmt.transactions.append(
                    ParsedTransaction(
                        asset_key=asset_key,
                        account_key=account_key,
                        type=mapped,
                        trade_date=tx_date,
                        qty=qty,
                        price_native=nav,
                        amount_native=amount,
                        native_currency=Currency.INR,
                        external_ref=external_ref,
                        notes=tx.description.strip() or None,
                    )
                )

    if skipped_tax_rows:
        stmt.warnings.append(
            f"Skipped {skipped_tax_rows} STT/stamp-duty/TDS rows (already "
            "reconciled into unit balances by the statement)."
        )

    if not stmt.transactions:
        raise ParseError(
            "CAS parsed successfully but contains no eligible transactions. "
            "Did you upload a Summary CAS by mistake?"
        )

    return stmt
