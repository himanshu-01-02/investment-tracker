"""Zerodha Console tradebook CSV parser.

Tradebook export from Kite Console (Reports → Tradebook → CSV) has columns
roughly like:
    symbol, isin, trade_date, exchange, segment, series, trade_type,
    auction, quantity, price, trade_id, order_id, order_execution_time

We are tolerant of column casing / extra columns; required columns are
detected by header keyword.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.models.enums import AssetClass, Currency, TransactionType
from app.services.importers import (
    MF_ACCOUNT_KEY,
    ParseError,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
    mutual_funds_account,
)

REQUIRED_COLS = {"symbol", "trade_date", "trade_type", "quantity", "price"}
_MF_CLASSES = {AssetClass.MF_EQUITY, AssetClass.MF_DEBT, AssetClass.MF_HYBRID}


def _norm(s: str) -> str:
    return s.strip().lower().replace(" ", "_")


def _parse_date(s: str) -> date:
    s = s.strip()
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%d-%b-%Y",  # Console reports: 15-Jan-2024
        "%d %b %Y",
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"Unrecognised date format: {s!r}")


def _decimal(s: str) -> Decimal:
    s = (s or "").strip().replace(",", "")
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except InvalidOperation as exc:
        raise ParseError(f"Invalid number: {s!r}") from exc


def _classify(symbol: str, segment: str | None = None) -> AssetClass:
    seg = (segment or "").strip().upper()
    if seg == "MF":
        # Zerodha tradebooks don't tell us equity vs debt vs hybrid — pick the
        # most common bucket and let the user reclassify per-asset later.
        return AssetClass.MF_EQUITY
    sym = symbol.upper()
    if sym.endswith("BEES") or "ETF" in sym or sym in {"GOLDBEES", "LIQUIDBEES", "JUNIORBEES"}:
        return AssetClass.GOLD_ETF if "GOLD" in sym else AssetClass.ETF_IN
    return AssetClass.EQUITY_IN


def parse_zerodha_tradebook(content: bytes) -> ParsedStatement:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ParseError("Empty CSV (no header row)")

    cols = {_norm(c): c for c in reader.fieldnames}
    missing = REQUIRED_COLS - cols.keys()
    if missing:
        raise ParseError(f"Missing required columns: {sorted(missing)}")

    stmt = ParsedStatement(source="zerodha_csv")
    for i, row in enumerate(reader, start=2):  # start=2 to match spreadsheet line numbers
        symbol = (row.get(cols["symbol"]) or "").strip()
        if not symbol:
            continue
        isin = (row.get(cols.get("isin", ""), "") or "").strip() or None
        exchange = (row.get(cols.get("exchange", ""), "") or "").strip() or None
        segment = (row.get(cols.get("segment", ""), "") or "").strip() or None
        trade_type = (row.get(cols["trade_type"]) or "").strip().lower()
        if trade_type not in {"buy", "sell"}:
            raise ParseError(f"Row {i}: unknown trade_type {trade_type!r}")
        tx_type = TransactionType.BUY if trade_type == "buy" else TransactionType.SELL

        qty = _decimal(row.get(cols["quantity"], ""))
        price = _decimal(row.get(cols["price"], ""))
        if qty <= 0 or price < 0:
            raise ParseError(f"Row {i}: qty must be > 0, price >= 0")
        trade_date = _parse_date(row.get(cols["trade_date"], ""))

        # trade_id is unique per execution → use as idempotency key.
        trade_id = (row.get(cols.get("trade_id", ""), "") or "").strip() or None
        order_id = (row.get(cols.get("order_id", ""), "") or "").strip() or None
        external_ref = (
            f"zerodha:trade:{trade_id}"
            if trade_id
            else f"zerodha:row:{symbol}:{trade_date}:{trade_type}:{qty}:{price}:{order_id or i}"
        )

        asset_key = isin or f"sym:{symbol}"
        if asset_key not in stmt.assets:
            asset_class = _classify(symbol, segment)
            # MF "symbols" in Zerodha tradebooks are full fund names that overflow
            # the 32-char ticker column. Keep them as the asset's name and leave
            # ticker empty (the ISIN is the canonical identifier for MFs anyway).
            is_mf = asset_class in {
                AssetClass.MF_EQUITY,
                AssetClass.MF_DEBT,
                AssetClass.MF_HYBRID,
            }
            ticker_val: str | None
            if is_mf:
                ticker_val = None
            else:
                ticker_val = symbol[:32] if symbol else None
            stmt.assets[asset_key] = ParsedAsset(
                name=symbol[:200],
                ticker=ticker_val,
                isin=isin,
                exchange=exchange,
                asset_class=asset_class,
                currency=Currency.INR,
            )

        # Coin MF rows go to the shared "Mutual Funds" account (where the
        # MF Central / CAS imports put the same funds); stocks stay in the
        # account the user picked.
        account_key = None
        if stmt.assets[asset_key].asset_class in _MF_CLASSES:
            account_key = MF_ACCOUNT_KEY
            stmt.accounts.setdefault(MF_ACCOUNT_KEY, mutual_funds_account())

        stmt.transactions.append(
            ParsedTransaction(
                asset_key=asset_key,
                type=tx_type,
                trade_date=trade_date,
                qty=qty,
                price_native=price,
                native_currency=Currency.INR,
                external_ref=external_ref,
                account_key=account_key,
            )
        )

    return stmt
