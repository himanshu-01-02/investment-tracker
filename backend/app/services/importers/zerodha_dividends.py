"""Zerodha Console dividend report parser (XLSX or CSV).

Zerodha does not put dividends in the tradebook. They appear in Console under
Reports → Tax P&L (XLSX, "Equity Dividends" sheet) with columns roughly like:
    Symbol, ISIN, Ex-Date, Quantity, Dividend Per Share, Net Dividend Amount

The workbook has title / summary rows above the table, so we scan each sheet
for the first row that looks like a header (symbol + date + an amount or
qty × per-share pair). Sheets whose name mentions "dividend" are tried first.
A plain CSV with the same columns is accepted too.

Each row becomes a DIVIDEND transaction (qty=0, amount_native=cash received).
The amount is taken as reported — Zerodha's figure is before TDS.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.models.enums import Currency, TransactionType
from app.services.importers import (
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
    ParseError,
)
from app.services.importers.zerodha import _classify, _decimal, _norm, _parse_date

SOURCE = "zerodha_dividends"
ZERO = Decimal(0)

_SYMBOL_KEYS = ("symbol", "scrip", "scrip_name", "stock", "instrument", "tradingsymbol")
_ISIN_KEYS = ("isin",)
_DATE_KEYS = (
    "ex-date",
    "ex_date",
    "exdate",
    "ex-dividend_date",
    "record_date",
    "payment_date",
    "date",
)
_QTY_KEYS = ("quantity", "qty", "shares")
_DPS_KEYS = ("dividend_per_share", "dps", "rate_per_share")
_AMOUNT_KEYS = (
    "net_dividend_amount",
    "dividend_amount",
    "net_amount",
    "total_dividend",
    "amount",
)


def _pick(cols: dict[str, int], keys: tuple[str, ...]) -> int | None:
    for k in keys:
        if k in cols:
            return cols[k]
    return None


def _cell_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        # Excel stores numbers as floats; repr keeps them exact enough for money.
        return repr(v)
    return str(v).strip()


def _cell_date(v: Any) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return _parse_date(_cell_str(v))


def _rows_from_xlsx(content: bytes) -> list[list[list[Any]]]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (zipfile.BadZipFile, OSError, KeyError, ValueError) as exc:
        raise ParseError(f"Could not read Excel file: {exc}") from exc
    sheets = sorted(wb.worksheets, key=lambda ws: "dividend" not in ws.title.lower())
    return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in sheets]


def _rows_from_csv(content: bytes) -> list[list[list[Any]]]:
    text = content.decode("utf-8-sig", errors="replace")
    return [list(csv.reader(io.StringIO(text)))]


def _find_table(rows: list[list[Any]]) -> tuple[int, dict[str, int]] | None:
    """Return (header_row_index, normalised_name -> column_index) or None."""
    for idx, row in enumerate(rows):
        cols = {_norm(_cell_str(c)): i for i, c in enumerate(row) if _cell_str(c)}
        if _pick(cols, _SYMBOL_KEYS) is None or _pick(cols, _DATE_KEYS) is None:
            continue
        has_amount = _pick(cols, _AMOUNT_KEYS) is not None
        has_qty_dps = _pick(cols, _QTY_KEYS) is not None and _pick(cols, _DPS_KEYS) is not None
        if has_amount or has_qty_dps:
            return idx, cols
    return None


def parse_zerodha_dividends(content: bytes) -> ParsedStatement:
    is_xlsx = content[:2] == b"PK"  # XLSX is a zip archive
    sheets = _rows_from_xlsx(content) if is_xlsx else _rows_from_csv(content)

    found = None
    for rows in sheets:
        table = _find_table(rows)
        if table is not None:
            found = (rows, *table)
            break
    if found is None:
        raise ParseError(
            "No dividend table found. Expected columns like Symbol, ISIN, Ex-Date, "
            "Quantity, Dividend Per Share, Net Dividend Amount."
        )
    rows, header_idx, cols = found

    sym_i = _pick(cols, _SYMBOL_KEYS)
    date_i = _pick(cols, _DATE_KEYS)
    isin_i = _pick(cols, _ISIN_KEYS)
    qty_i = _pick(cols, _QTY_KEYS)
    dps_i = _pick(cols, _DPS_KEYS)
    amount_i = _pick(cols, _AMOUNT_KEYS)
    assert sym_i is not None and date_i is not None

    def cell(row: list[Any], i: int | None) -> Any:
        return row[i] if i is not None and i < len(row) else None

    stmt = ParsedStatement(source=SOURCE)
    for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        symbol = _cell_str(cell(row, sym_i))
        if not symbol or symbol.lower().startswith("total"):
            continue  # blank spacer or summary row
        raw_date = cell(row, date_i)
        if raw_date is None or _cell_str(raw_date) == "":
            continue
        try:
            ex_date = _cell_date(raw_date)
        except ParseError as exc:
            raise ParseError(f"Row {offset}: {exc}") from exc

        qty = _decimal(_cell_str(cell(row, qty_i)))
        dps = _decimal(_cell_str(cell(row, dps_i)))
        amount = _decimal(_cell_str(cell(row, amount_i))) if amount_i is not None else ZERO
        if amount == 0 and qty > 0 and dps > 0:
            amount = qty * dps
        if amount <= 0:
            stmt.warnings.append(f"Row {offset}: skipped {symbol} with no dividend amount.")
            continue

        isin = _cell_str(cell(row, isin_i)) or None
        asset_key = isin or f"sym:{symbol}"
        if asset_key not in stmt.assets:
            stmt.assets[asset_key] = ParsedAsset(
                name=symbol[:200],
                ticker=symbol[:32],
                isin=isin,
                asset_class=_classify(symbol),
                currency=Currency.INR,
            )

        notes = f"{qty.normalize()} × ₹{dps.normalize()} per share" if qty and dps else None
        stmt.transactions.append(
            ParsedTransaction(
                asset_key=asset_key,
                type=TransactionType.DIVIDEND,
                trade_date=ex_date,
                amount_native=amount,
                native_currency=Currency.INR,
                external_ref=f"zerodha:div:{isin or symbol}:{ex_date}:{amount.normalize()}",
                notes=notes,
            )
        )

    if not stmt.transactions:
        raise ParseError("Dividend table found but it has no dividend rows.")
    return stmt
