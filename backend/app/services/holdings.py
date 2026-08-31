"""Pure FIFO holdings engine.

Given a list of ``Transaction`` rows, compute the current open lots, weighted
average cost, realized P&L, and accumulated dividends/interest per asset.

This module is the math keystone for Phases 5 (returns/XIRR) and 6 (tax
STCG/LTCG). It does NOT touch the database — pass it transactions and it
returns plain dataclasses. That makes it deterministic and trivially testable.

Conventions
-----------
* All Decimal. Never float. Quantization happens only at the boundary (API).
* BUY / SIP: open a new lot with ``cost = qty * price + fees``.
* BONUS: open a new lot with cost = 0 (bonus shares have zero cost basis).
* SPLIT: the transaction's ``qty`` field carries the split ratio
  (e.g. ``Decimal("2")`` for a 1:2 forward split, ``Decimal("0.2")`` for a 5:1
  reverse split). All open lots are scaled: ``new_qty = old_qty * ratio``;
  cost is preserved (per-unit cost adjusts inversely).
* SELL: consume lots FIFO. Net proceeds for the SELL tx are
  ``qty * price - fees``; realized P&L = net proceeds - sum(consumed_lot_cost).
  Selling more than held raises ``InsufficientHoldingsError``.
* DIVIDEND / INTEREST: cash inflow only — adds to ``dividends_received`` and
  does not alter qty or cost basis.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable

from app.models.enums import Currency, TransactionType
from app.models.transaction import Transaction

logger = logging.getLogger(__name__)

ZERO = Decimal(0)


class HoldingsError(ValueError):
    """Base class for engine errors."""


class InsufficientHoldingsError(HoldingsError):
    """Raised when a SELL would consume more units than are currently held."""


@dataclass
class Lot:
    """An open (un-consumed) lot. ``cost`` is the *remaining* total cost basis
    for the *remaining* ``qty`` (both shrink proportionally on partial sells)."""

    qty: Decimal
    cost: Decimal
    purchase_date: date


@dataclass
class RealizedFill:
    """One sale fill: which purchase lot was matched and at what cost/proceeds.
    Used by the tax service to bucket gains by holding period (STCG vs LTCG)."""

    sale_date: date
    purchase_date: date
    qty: Decimal
    cost_basis: Decimal
    proceeds: Decimal

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost_basis


@dataclass
class HoldingResult:
    asset_id: int
    currency: Currency
    qty: Decimal = ZERO
    total_cost_native: Decimal = ZERO
    realized_pnl_native: Decimal = ZERO
    dividends_received_native: Decimal = ZERO
    open_lots: list[Lot] = field(default_factory=list)
    realized_fills: list[RealizedFill] = field(default_factory=list)

    @property
    def avg_cost_native(self) -> Decimal:
        return (self.total_cost_native / self.qty) if self.qty > 0 else ZERO


# -------- engine --------

def _apply_buy(state: HoldingResult, tx: Transaction) -> None:
    cost = tx.qty * tx.price_native + tx.fees_native
    state.open_lots.append(Lot(qty=tx.qty, cost=cost, purchase_date=tx.trade_date))
    state.total_cost_native += cost
    state.qty += tx.qty


def _apply_bonus(state: HoldingResult, tx: Transaction) -> None:
    # Bonus shares: no cost basis; fees (rare) inflate basis on existing pool.
    state.open_lots.append(Lot(qty=tx.qty, cost=tx.fees_native, purchase_date=tx.trade_date))
    state.total_cost_native += tx.fees_native
    state.qty += tx.qty


def _apply_split(state: HoldingResult, tx: Transaction) -> None:
    ratio = tx.qty
    if ratio <= 0:
        raise HoldingsError(f"SPLIT ratio must be > 0, got {ratio}")
    for lot in state.open_lots:
        lot.qty *= ratio
        # cost is preserved; per-unit cost adjusts inversely automatically.
    state.qty *= ratio


def _apply_sell(state: HoldingResult, tx: Transaction) -> None:
    if tx.qty > state.qty:
        raise InsufficientHoldingsError(
            f"SELL of {tx.qty} units exceeds holding {state.qty} for asset {tx.asset_id}",
        )

    proceeds_net = tx.qty * tx.price_native - tx.fees_native
    sale_qty = tx.qty
    remaining = tx.qty
    consumed_cost = ZERO

    while remaining > 0:
        lot = state.open_lots[0]
        if lot.qty <= remaining:
            # Fully consume this lot.
            fill_qty = lot.qty
            fill_cost = lot.cost
            consumed_cost += fill_cost
            remaining -= lot.qty
            state.realized_fills.append(
                RealizedFill(
                    sale_date=tx.trade_date,
                    purchase_date=lot.purchase_date,
                    qty=fill_qty,
                    cost_basis=fill_cost,
                    proceeds=proceeds_net * (fill_qty / sale_qty),
                )
            )
            state.open_lots.pop(0)
        else:
            # Partial consume: scale lot proportionally.
            portion = remaining / lot.qty
            consumed = lot.cost * portion
            fill_qty = remaining
            consumed_cost += consumed
            state.realized_fills.append(
                RealizedFill(
                    sale_date=tx.trade_date,
                    purchase_date=lot.purchase_date,
                    qty=fill_qty,
                    cost_basis=consumed,
                    proceeds=proceeds_net * (fill_qty / sale_qty),
                )
            )
            lot.cost -= consumed
            lot.qty -= remaining
            remaining = ZERO

    state.qty -= tx.qty
    state.total_cost_native -= consumed_cost
    state.realized_pnl_native += proceeds_net - consumed_cost


def _apply_cash_inflow(state: HoldingResult, tx: Transaction) -> None:
    state.dividends_received_native += tx.amount_native


_HANDLERS = {
    TransactionType.BUY: _apply_buy,
    TransactionType.SIP: _apply_buy,  # SIP is a BUY for accounting purposes
    TransactionType.BONUS: _apply_bonus,
    TransactionType.SPLIT: _apply_split,
    TransactionType.SELL: _apply_sell,
    TransactionType.DIVIDEND: _apply_cash_inflow,
    TransactionType.INTEREST: _apply_cash_inflow,
}


def compute_holdings(
    transactions: Iterable[Transaction], *, strict: bool = True
) -> dict[int, HoldingResult]:
    """Group by asset_id, walk chronologically, return per-asset result dict.

    With ``strict=True`` (default), a malformed asset history (e.g. SELL
    exceeding holdings) raises ``HoldingsError``. Tax and audit code rely on
    this.

    With ``strict=False``, problem assets are skipped (logged at WARNING) so a
    single bad asset cannot poison aggregate read-only views (summary,
    allocation, XIRR, holdings list). This is what you typically want for
    dashboard endpoints when a partial CAS import leaves orphan SELLs.
    """
    by_asset: dict[int, list[Transaction]] = defaultdict(list)
    for tx in transactions:
        by_asset[tx.asset_id].append(tx)

    out: dict[int, HoldingResult] = {}
    for asset_id, txs in by_asset.items():
        # Stable order: trade_date ascending, then by id (NULL ids sort last).
        txs.sort(key=lambda t: (t.trade_date, t.id if t.id is not None else 1 << 31))
        state = HoldingResult(asset_id=asset_id, currency=txs[0].native_currency)
        try:
            for tx in txs:
                handler = _HANDLERS.get(tx.type)
                if handler is None:
                    raise HoldingsError(f"Unsupported transaction type {tx.type!r}")
                handler(state, tx)
        except HoldingsError as exc:
            if strict:
                raise
            logger.warning(
                "Skipping asset %s in non-strict compute_holdings: %s",
                asset_id,
                exc,
            )
            continue
        out[asset_id] = state

    return out


__all__ = [
    "HoldingResult",
    "HoldingsError",
    "InsufficientHoldingsError",
    "Lot",
    "RealizedFill",
    "compute_holdings",
]
