"""Vested trades CSV parser.

The Vested web app exports a trades CSV with columns roughly like:
    Date, Symbol, Side, Quantity, Price, Total, Commission, Trade ID

We accept any reasonable variant via case/space-insensitive column lookup.
USD only (Vested is a US-stocks broker for Indian investors).
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.models.enums import AssetClass, Currency, TransactionType
from app.services.importers import (
    ParseError,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
)


def _norm(s: str) -> str:
    return s.strip().lower().replace(" ", "_").replace("(usd)", "").strip("_")


def _parse_date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"Unrecognised date format: {s!r}")


def _decimal(s: str) -> Decimal:
    s = (s or "").strip().replace(",", "").replace("$", "")
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except InvalidOperation as exc:
        raise ParseError(f"Invalid number: {s!r}") from exc


def _pick(cols: dict[str, str], *keys: str) -> str | None:
    for k in keys:
        if k in cols:
            return cols[k]
    return None


def parse_vested_trades(content: bytes) -> ParsedStatement:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ParseError("Empty CSV (no header row)")

    cols_map = {_norm(c): c for c in reader.fieldnames}
    sym_col = _pick(cols_map, "symbol", "ticker")
    side_col = _pick(cols_map, "side", "trade_type", "type", "buy/sell")
    qty_col = _pick(cols_map, "quantity", "qty", "shares")
    price_col = _pick(cols_map, "price", "price_per_share")
    date_col = _pick(cols_map, "date", "trade_date", "execution_date")
    if not all([sym_col, side_col, qty_col, price_col, date_col]):
        raise ParseError(
            f"CSV missing required columns. Got headers: {list(reader.fieldnames)}"
        )
    fees_col = _pick(cols_map, "commission", "fees", "fee", "brokerage")
    trade_id_col = _pick(cols_map, "trade_id", "id", "transaction_id")

    stmt = ParsedStatement(source="vested_csv")
    for i, row in enumerate(reader, start=2):
        assert sym_col is not None
        symbol = (row.get(sym_col) or "").strip().upper()
        if not symbol:
            continue
        assert side_col is not None and qty_col is not None
        assert price_col is not None and date_col is not None
        side = (row.get(side_col) or "").strip().lower()
        if side in {"buy", "b", "bought"}:
            tx_type = TransactionType.BUY
        elif side in {"sell", "s", "sold"}:
            tx_type = TransactionType.SELL
        else:
            raise ParseError(f"Row {i}: unknown side {side!r}")
        qty = _decimal(row.get(qty_col, ""))
        price = _decimal(row.get(price_col, ""))
        if qty <= 0 or price < 0:
            raise ParseError(f"Row {i}: qty must be > 0, price >= 0")
        trade_date = _parse_date(row.get(date_col, ""))
        fees = _decimal(row.get(fees_col, "")) if fees_col else Decimal(0)
        trade_id = (row.get(trade_id_col, "") or "").strip() if trade_id_col else None
        external_ref = (
            f"vested:trade:{trade_id}"
            if trade_id
            else f"vested:row:{symbol}:{trade_date}:{side}:{qty}:{price}:{i}"
        )

        asset_key = f"sym:{symbol}"
        if asset_key not in stmt.assets:
            stmt.assets[asset_key] = ParsedAsset(
                name=symbol,
                ticker=symbol,
                asset_class=AssetClass.EQUITY_US,
                currency=Currency.USD,
                exchange="NASDAQ",
            )

        stmt.transactions.append(
            ParsedTransaction(
                asset_key=asset_key,
                type=tx_type,
                trade_date=trade_date,
                qty=qty,
                price_native=price,
                fees_native=fees,
                native_currency=Currency.USD,
                external_ref=external_ref,
            )
        )
    return stmt
