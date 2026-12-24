"""MF Central detailed CAS report (Excel) importer.

MF Central → Reports → Consolidated Account Statement → *Detailed* → Excel
gives ``cas_detailed_report_<date>.xlsx`` covering every fund on the PAN
(CAMS + KFintech, including funds bought through Zerodha Coin) with two sheets:

* **Portfolio Details** — one row per scheme::

      Scheme Name | AMC Name | Category | Folio No. | Invested Value |
      Current Value | Returns | Units

* **Transaction Details** — full history::

      Scheme Name | Transaction Description | Date | NAV | Units | Amount

Both sheets have a few title rows (name, PAN, period) above the table, so the
header row is located by its column names. Values are stored as text.

The report has no ISINs, so each scheme is matched to AMFI by name (see
:mod:`amfi_lookup`), using the portfolio's current value ÷ units as a NAV
hint when AMFI's name alone is ambiguous. All rows go into the single
"Mutual Funds" account; the folio number is kept in the transaction notes.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.models.enums import AssetClass, Currency, TransactionType
from app.services.importers import (
    MF_ACCOUNT_KEY,
    ParseError,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
    mutual_funds_account,
)

SOURCE = "mfcentral_xlsx"
ZERO = Decimal(0)

# Checked in order against the lower-cased description; first hit wins.
# None = not a holding change (taxes are already netted into Amount).
_DESCRIPTION_RULES: tuple[tuple[tuple[str, ...], TransactionType | None], ...] = (
    (("stamp duty", "stt", "tds", "tax deducted"), None),
    (
        ("redemption", "redeem", "switch out", "switch-out", "switchout", "sell"),
        TransactionType.SELL,
    ),
    (("reinvest",), TransactionType.BUY),  # IDCW / dividend reinvestment buys units
    (("dividend", "idcw"), TransactionType.DIVIDEND),
    (("sip", "systematic", "sys."), TransactionType.SIP),
    (("purchase", "switch in", "switch-in", "switchin", "nfo", "investment"), TransactionType.BUY),
)


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").strip().lower()).strip("_")


def _text(v: Any) -> str:
    return " ".join(str(v).split()) if v is not None else ""


def _number(v: Any) -> Decimal:
    s = _text(v).replace(",", "")
    if not s or s == "-":
        return ZERO
    negative = s.startswith("(") and s.endswith(")")
    try:
        value = Decimal(s.strip("()"))
    except InvalidOperation as exc:
        raise ParseError(f"Invalid number: {s!r}") from exc
    return -value if negative else value


def _date(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = _text(v)
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"Unrecognised date: {s!r}")


def _classify(description: str, units: Decimal) -> TransactionType | None:
    d = description.lower()
    for keywords, tx_type in _DESCRIPTION_RULES:
        if any(k in d for k in keywords):
            return tx_type
    if units < 0:
        return TransactionType.SELL
    raise LookupError(description)


def _asset_class(category: str, scheme: str) -> AssetClass:
    text = f"{category} {scheme}".upper()
    if any(k in text for k in ("LIQUID", "DEBT", "BOND", "INCOME", "GILT", "OVERNIGHT")):
        return AssetClass.MF_DEBT
    if any(k in text for k in ("HYBRID", "BALANCED", "MULTI ASSET", "ASSET ALLOC")):
        return AssetClass.MF_HYBRID
    return AssetClass.MF_EQUITY


def _table(rows: list[list[Any]], required: set[str]) -> tuple[dict[str, int], list[list[Any]]]:
    """Find the header row containing ``required`` columns; return (cols, body)."""
    for i, row in enumerate(rows):
        cols = {_norm(c): j for j, c in enumerate(row) if _text(c)}
        if required <= cols.keys():
            return cols, [r for r in rows[i + 1 :] if any(_text(c) for c in r)]
    raise ParseError(f"Could not find a table with columns {sorted(required)}")


def _sheet(wb: Any, *names: str) -> list[list[Any]] | None:
    for ws in wb.worksheets:
        if _norm(ws.title) in names:
            return [list(r) for r in ws.iter_rows(values_only=True)]
    return None


def parse_mfcentral_xlsx(content: bytes) -> ParsedStatement:
    # Lazy imports: openpyxl is only needed here, and tests patch find_scheme.
    from openpyxl import load_workbook

    from app.services.importers.amfi_lookup import find_scheme

    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (zipfile.BadZipFile, OSError, KeyError, ValueError) as exc:
        raise ParseError(
            "Not an Excel file. Upload the MF Central detailed CAS report (.xlsx)."
        ) from exc

    tx_rows = _sheet(wb, "transaction_details", "transactions")
    if tx_rows is None:
        raise ParseError(
            "No 'Transaction Details' sheet. Download the *Detailed* CAS report "
            "from MF Central as Excel."
        )
    tcols, tbody = _table(tx_rows, {"scheme_name", "transaction_description", "date", "units"})

    # Portfolio sheet is optional but gives folio / category / NAV hint.
    portfolio: dict[str, dict[str, Any]] = {}
    pf_rows = _sheet(wb, "portfolio_details", "portfolio")
    if pf_rows is not None:
        pcols, pbody = _table(pf_rows, {"scheme_name"})
        for r in pbody:
            name = _text(r[pcols["scheme_name"]])
            if not name:
                continue
            entry: dict[str, Any] = {}
            for key in ("folio_no", "category", "amc_name"):
                if key in pcols:
                    entry[key] = _text(r[pcols[key]])
            if "units" in pcols and "current_value" in pcols:
                units, value = _number(r[pcols["units"]]), _number(r[pcols["current_value"]])
                entry["nav_hint"] = (value / units) if units > 0 and value > 0 else None
            portfolio[name.lower()] = entry

    stmt = ParsedStatement(source=SOURCE)
    stmt.accounts[MF_ACCOUNT_KEY] = mutual_funds_account()
    unknown: set[str] = set()

    for r in tbody:
        scheme = _text(r[tcols["scheme_name"]])
        description = _text(r[tcols["transaction_description"]])
        units = _number(r[tcols["units"]])
        amount = _number(r[tcols["amount"]]) if "amount" in tcols else ZERO
        nav = _number(r[tcols["nav"]]) if "nav" in tcols else ZERO
        if not scheme or (units == 0 and amount == 0):
            continue  # admin rows: address / nominee / mandate / SIP registration
        try:
            tx_type = _classify(description, units)
        except LookupError:
            unknown.add(re.sub(r"\d", "#", description))
            continue
        if tx_type is None:
            continue
        if tx_type != TransactionType.DIVIDEND and units == 0:
            continue
        if units < 0 and tx_type in (TransactionType.BUY, TransactionType.SIP):
            # "Purchase Reversal" / rejected SIP: units go back out.
            tx_type = TransactionType.SELL
        trade_date = _date(r[tcols["date"]])

        info = portfolio.get(scheme.lower(), {})
        asset_key = f"scheme:{scheme.lower()}"
        if asset_key not in stmt.assets:
            match = find_scheme(scheme, nav_hint=info.get("nav_hint"))
            if match.scheme is None:
                hint = (
                    "; ".join(f"{c.name} (ISIN {c.isin or '?'})" for c in match.candidates[:3])
                    if match.candidates
                    else "no AMFI scheme with this name"
                )
                stmt.warnings.append(
                    f"Could not identify '{scheme}' on AMFI ({hint}). Its NAV won't "
                    "auto-refresh and duplicates against other statements can't be "
                    "checked; set the ISIN on the asset to fix."
                )
            stmt.assets[asset_key] = ParsedAsset(
                name=scheme[:200],
                asset_class=_asset_class(info.get("category", ""), scheme),
                currency=Currency.INR,
                isin=match.scheme.isin if match.scheme else None,
                ticker=match.scheme.code if match.scheme else None,
            )

        qty = abs(units)
        price = nav if nav > 0 else ((abs(amount) / qty) if qty else ZERO)
        folio = info.get("folio_no")
        stmt.transactions.append(
            ParsedTransaction(
                asset_key=asset_key,
                account_key=MF_ACCOUNT_KEY,
                type=tx_type,
                trade_date=trade_date,
                qty=ZERO if tx_type == TransactionType.DIVIDEND else qty,
                price_native=ZERO if tx_type == TransactionType.DIVIDEND else price,
                amount_native=abs(amount),
                native_currency=Currency.INR,
                # Keyed on ISIN when known so a fund rename between two
                # reports doesn't re-import the old rows.
                external_ref=(
                    f"mfcentral:{stmt.assets[asset_key].isin or asset_key}:"
                    f"{trade_date}:{tx_type.value}:{qty}:{abs(amount)}"
                ),
                notes=f"Folio {folio}" if folio else None,
            )
        )

    if unknown:
        stmt.warnings.append(
            f"Skipped rows with unrecognised descriptions: {', '.join(sorted(unknown))}"
        )
    if not stmt.transactions:
        raise ParseError("The report has no purchase / redemption / dividend rows.")
    return stmt
