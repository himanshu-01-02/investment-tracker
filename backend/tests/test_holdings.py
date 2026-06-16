"""Hand-calculated tests for the FIFO holdings engine.

Each scenario uses round numbers and a comment showing the expected math so a
reader can follow without firing up Excel.
"""

from datetime import date
from decimal import Decimal

import pytest

from app.models.enums import Currency, TransactionType
from app.models.transaction import Transaction
from app.services.holdings import (
    InsufficientHoldingsError,
    compute_holdings,
)


def make_tx(
    *,
    asset_id: int,
    type_: TransactionType,
    trade_date: date,
    qty: str = "0",
    price: str = "0",
    amount: str = "0",
    fees: str = "0",
    currency: Currency = Currency.INR,
    tx_id: int | None = None,
) -> Transaction:
    return Transaction(
        id=tx_id,
        account_id=1,
        asset_id=asset_id,
        type=type_,
        trade_date=trade_date,
        qty=Decimal(qty),
        price_native=Decimal(price),
        amount_native=Decimal(amount),
        fees_native=Decimal(fees),
        native_currency=currency,
    )


# ---------- 1. simple BUY ----------

def test_single_buy() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50", fees="10"),
    ]
    r = compute_holdings(txs)[1]
    assert r.qty == Decimal("100")
    # cost = 100 * 50 + 10 = 5010
    assert r.total_cost_native == Decimal("5010")
    assert r.avg_cost_native == Decimal("50.1")
    assert r.realized_pnl_native == Decimal("0")
    assert len(r.open_lots) == 1


# ---------- 2. multiple BUYs averaged correctly ----------

def test_multiple_buys_weighted_avg() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50"),
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 2, 1), qty="50", price="60"),
    ]
    r = compute_holdings(txs)[1]
    # total cost = 5000 + 3000 = 8000; qty = 150; avg = 53.3333...
    assert r.qty == Decimal("150")
    assert r.total_cost_native == Decimal("8000")
    assert r.avg_cost_native == Decimal("8000") / Decimal("150")
    assert len(r.open_lots) == 2


# ---------- 3. FIFO partial sell ----------

def test_fifo_partial_sell() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50"),
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 2, 1), qty="100", price="80"),
        make_tx(asset_id=1, type_=TransactionType.SELL,
                trade_date=date(2024, 3, 1), qty="120", price="100"),
    ]
    r = compute_holdings(txs)[1]
    # Sold 120 @ 100 = 12000 proceeds.
    # FIFO consumes lot1 (100 @ 50 = cost 5000) fully, then 20/100 of lot2
    # (cost 80*20 = 1600).
    # Consumed cost = 5000 + 1600 = 6600.
    # Realized = 12000 - 6600 = 5400.
    # Remaining: 80 units of lot2, cost = 8000 - 1600 = 6400.
    assert r.qty == Decimal("80")
    assert r.total_cost_native == Decimal("6400")
    assert r.realized_pnl_native == Decimal("5400")
    assert len(r.open_lots) == 1
    assert r.open_lots[0].qty == Decimal("80")
    assert r.open_lots[0].cost == Decimal("6400")


# ---------- 4. SELL with fees reduces realized ----------

def test_sell_fees_reduce_realized() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="10", price="100", fees="5"),
        make_tx(asset_id=1, type_=TransactionType.SELL,
                trade_date=date(2024, 6, 1), qty="10", price="150", fees="7"),
    ]
    r = compute_holdings(txs)[1]
    # Cost = 10*100 + 5 = 1005. Proceeds = 10*150 - 7 = 1493.
    # Realized = 1493 - 1005 = 488. qty = 0.
    assert r.qty == Decimal("0")
    assert r.realized_pnl_native == Decimal("488")
    assert r.total_cost_native == Decimal("0")
    assert r.open_lots == []


# ---------- 5. oversell raises ----------

def test_oversell_raises() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="10", price="100"),
        make_tx(asset_id=1, type_=TransactionType.SELL,
                trade_date=date(2024, 6, 1), qty="20", price="150"),
    ]
    with pytest.raises(InsufficientHoldingsError):
        compute_holdings(txs)


# ---------- 6. forward split scales lots ----------

def test_forward_split() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="50", price="200"),
        make_tx(asset_id=1, type_=TransactionType.SPLIT,
                trade_date=date(2024, 6, 1), qty="2"),  # 1:2 forward split
    ]
    r = compute_holdings(txs)[1]
    # 50 units become 100; cost preserved at 10000; per-unit cost halves to 100.
    assert r.qty == Decimal("100")
    assert r.total_cost_native == Decimal("10000")
    assert r.avg_cost_native == Decimal("100")
    assert r.open_lots[0].qty == Decimal("100")
    assert r.open_lots[0].cost == Decimal("10000")


# ---------- 7. bonus shares = zero cost basis ----------

def test_bonus_shares_zero_cost() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="100"),
        make_tx(asset_id=1, type_=TransactionType.BONUS,
                trade_date=date(2024, 6, 1), qty="100"),  # 1:1 bonus
    ]
    r = compute_holdings(txs)[1]
    # qty = 200; total cost stays 10000; avg drops to 50.
    assert r.qty == Decimal("200")
    assert r.total_cost_native == Decimal("10000")
    assert r.avg_cost_native == Decimal("50")
    assert len(r.open_lots) == 2
    assert r.open_lots[1].cost == Decimal("0")


# ---------- 8. dividends + interest accumulate ----------

def test_cash_inflows_accumulate() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50"),
        make_tx(asset_id=1, type_=TransactionType.DIVIDEND,
                trade_date=date(2024, 3, 1), amount="500"),
        make_tx(asset_id=1, type_=TransactionType.INTEREST,
                trade_date=date(2024, 6, 1), amount="120"),
    ]
    r = compute_holdings(txs)[1]
    assert r.dividends_received_native == Decimal("620")
    assert r.qty == Decimal("100")  # unchanged


# ---------- 9. multi-asset isolation ----------

def test_multi_asset_isolation() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="10", price="100"),
        make_tx(asset_id=2, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="20", price="50",
                currency=Currency.USD),
    ]
    out = compute_holdings(txs)
    assert out[1].qty == Decimal("10")
    assert out[1].currency == Currency.INR
    assert out[2].qty == Decimal("20")
    assert out[2].currency == Currency.USD


# ---------- 10. unsorted input is sorted by trade_date ----------

def test_unsorted_input_is_sorted() -> None:
    # SELL listed first; engine should reorder.
    txs = [
        make_tx(asset_id=1, type_=TransactionType.SELL,
                trade_date=date(2024, 6, 1), qty="50", price="100"),
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50"),
    ]
    r = compute_holdings(txs)[1]
    assert r.qty == Decimal("50")
    # Realized = 50*100 - 50*50 = 2500.
    assert r.realized_pnl_native == Decimal("2500")


# ---------- 11. sell-everything zeroes the holding ----------

def test_full_sell_zeroes_holding() -> None:
    txs = [
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 1, 1), qty="100", price="50"),
        make_tx(asset_id=1, type_=TransactionType.BUY,
                trade_date=date(2024, 2, 1), qty="100", price="80"),
        make_tx(asset_id=1, type_=TransactionType.SELL,
                trade_date=date(2024, 3, 1), qty="200", price="100"),
    ]
    r = compute_holdings(txs)[1]
    assert r.qty == Decimal("0")
    assert r.total_cost_native == Decimal("0")
    assert r.open_lots == []
    # Realized = 200*100 - (5000 + 8000) = 20000 - 13000 = 7000.
    assert r.realized_pnl_native == Decimal("7000")
