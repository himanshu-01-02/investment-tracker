"""Analytics: market value, allocation, XIRR, summary.

All functions are pure (take a session, do read-only queries, return data).
INR conversion is applied at the boundary using the latest available USDINR
``fx_rates`` row; if no FX row exists yet, USD assets are reported in USD only
and excluded from INR totals (with a warning flag).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Iterable

from sqlmodel import Session, select

try:
    from pyxirr import xirr as _pyxirr
except Exception:  # pragma: no cover  -- pyxirr is optional at import time
    _pyxirr = None

from app.models.account import Account
from app.models.asset import Asset
from app.models.enums import Currency, PpfEntryKind, TransactionType
from app.models.gold import GoldHolding
from app.models.market import FxRate, Price
from app.models.ppf import PpfEntry
from app.models.system_setting import SystemSetting
from app.models.transaction import Transaction
from app.models.user_asset_exclusion import UserAssetExclusion
from app.models.user_settings import UserSettings
from app.services.holdings import HoldingResult, compute_holdings

ZERO = Decimal(0)


# -------- helpers --------

def excluded_asset_ids(session: Session, user_id: int) -> set[int]:
    """Asset ids this user has excluded from portfolio aggregates."""
    return set(
        session.exec(
            select(UserAssetExclusion.asset_id).where(UserAssetExclusion.user_id == user_id)
        ).all()
    )


def _user_tx_stmt(user_id: int):
    """Base SELECT for transactions belonging to the given user (via Account.user_id)."""
    return (
        select(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .where(Account.user_id == user_id)
    )


def latest_fx_inr(session: Session) -> Decimal | None:
    row = session.exec(
        select(FxRate).where(FxRate.pair == "USDINR").order_by(FxRate.as_of.desc())  # type: ignore[union-attr]
    ).first()
    return row.rate if row else None


def latest_prices_by_asset(session: Session) -> dict[int, Price]:
    """Latest price row per asset_id."""
    rows = session.exec(
        select(Price).order_by(Price.asset_id, Price.as_of.desc())  # type: ignore[union-attr]
    ).all()
    out: dict[int, Price] = {}
    for r in rows:
        if r.asset_id not in out:
            out[r.asset_id] = r
    return out


def _to_inr(amount: Decimal, currency: Currency, fx_inr: Decimal | None) -> Decimal | None:
    if currency == Currency.INR:
        return amount
    if fx_inr is None:
        return None
    return amount * fx_inr


# -------- enriched holding view --------

@dataclass
class EnrichedHolding:
    asset: Asset
    h: HoldingResult
    last_price_native: Decimal | None
    market_value_native: Decimal | None
    market_value_inr: Decimal | None
    unrealized_pnl_native: Decimal | None
    invested_native: Decimal


def enrich_holdings(
    session: Session,
    *,
    user_id: int,
    account_id: int | None = None,
) -> tuple[list[EnrichedHolding], Decimal | None]:
    """Compute holdings and stitch on latest prices + FX. Returns (list, fx_inr).

    Assets the user has excluded from the portfolio are filtered out entirely so
    they do not pollute portfolio aggregates (summary, allocation, XIRR).
    The Holdings page calls ``compute_holdings`` directly and is not affected.
    """
    stmt = _user_tx_stmt(user_id)
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    txs = list(session.exec(stmt).all())
    holdings = compute_holdings(txs, strict=False)
    if not holdings:
        return [], latest_fx_inr(session)

    asset_ids = list(holdings.keys())
    assets = {
        a.id: a
        for a in session.exec(select(Asset).where(Asset.id.in_(asset_ids))).all()  # type: ignore[union-attr]
    }
    prices = latest_prices_by_asset(session)
    fx_inr = latest_fx_inr(session)
    excluded_ids = excluded_asset_ids(session, user_id)

    out: list[EnrichedHolding] = []
    for asset_id, h in holdings.items():
        a = assets.get(asset_id)
        if a is None or asset_id in excluded_ids:
            continue
        price_row = prices.get(asset_id)
        last_price = price_row.close_native if price_row else None
        mv_native = h.qty * last_price if last_price is not None else None
        mv_inr = _to_inr(mv_native, h.currency, fx_inr) if mv_native is not None else None
        unreal = mv_native - h.total_cost_native if mv_native is not None else None
        out.append(
            EnrichedHolding(
                asset=a,
                h=h,
                last_price_native=last_price,
                market_value_native=mv_native,
                market_value_inr=mv_inr,
                unrealized_pnl_native=unreal,
                invested_native=h.total_cost_native,
            )
        )
    return out, fx_inr


# -------- portfolio summary --------

@dataclass
class PortfolioSummary:
    total_invested_inr: Decimal
    total_value_inr: Decimal
    unrealized_pnl_inr: Decimal
    realized_pnl_inr: Decimal
    dividends_inr: Decimal
    fx_inr_used: Decimal | None
    missing_prices: int  # count of holdings with no current price
    xirr: Decimal | None
    # Breakdown across non-tradable asset classes so the UI can show how each
    # bucket contributes to the totals above.
    tradable_value_inr: Decimal = ZERO
    ppf_balance_inr: Decimal = ZERO
    gold_value_inr: Decimal = ZERO
    gold_grams: Decimal = ZERO
    gold_spot_per_gram_inr: Decimal | None = None
    gold_uses_cost_basis: bool = False  # True when no manual spot price set
    gold_spot_source: str | None = None  # "manual" | "auto" | None
    gold_spot_updated_at: datetime | None = None


def _xirr_safe(cashflows: list[tuple[date, Decimal]]) -> Decimal | None:
    if _pyxirr is None or len(cashflows) < 2:
        return None
    # Need at least one negative and one positive cashflow.
    has_neg = any(amt < 0 for _, amt in cashflows)
    has_pos = any(amt > 0 for _, amt in cashflows)
    if not (has_neg and has_pos):
        return None
    try:
        result = _pyxirr([d for d, _ in cashflows], [float(amt) for _, amt in cashflows])
    except Exception:  # noqa: BLE001 -- pyxirr raises plain Exception subtypes
        return None
    if result is None:
        return None
    return Decimal(str(result))


def _txn_cashflows_inr(
    txs: Iterable[Transaction],
    *,
    asset_currency: dict[int, Currency],
    fx_inr: Decimal | None,
) -> list[tuple[date, Decimal]]:
    """Convert transactions into signed INR cashflows for XIRR.
    BUY/SIP = outflow; SELL = inflow; DIVIDEND/INTEREST = inflow; BONUS/SPLIT = 0."""
    out: list[tuple[date, Decimal]] = []
    for t in txs:
        ccy = asset_currency.get(t.asset_id, t.native_currency)
        if t.type in (TransactionType.BUY, TransactionType.SIP):
            amt_native = -(t.qty * t.price_native + t.fees_native)
        elif t.type == TransactionType.SELL:
            amt_native = t.qty * t.price_native - t.fees_native
        elif t.type in (TransactionType.DIVIDEND, TransactionType.INTEREST):
            amt_native = t.amount_native
        else:
            continue
        if ccy == Currency.INR:
            amt_inr = amt_native
        elif fx_inr is not None:
            amt_inr = amt_native * fx_inr
        else:
            continue  # cannot include without FX
        out.append((t.trade_date, amt_inr))
    return out


# -------- PPF + physical gold --------

@dataclass
class PpfSummary:
    balance_inr: Decimal  # current corpus = sum of deposits + accrued interest
    deposits_inr: Decimal  # cost basis = sum of user-recorded DEPOSIT entries
    deposit_cashflows: list[tuple[date, Decimal]]  # negative amounts for XIRR


@dataclass
class GoldSummary:
    grams: Decimal
    cost_basis_inr: Decimal  # purchase + making + GST
    value_inr: Decimal  # grams * spot price (falls back to cost basis if no spot)
    spot_per_gram_inr: Decimal | None  # None when neither manual nor auto is set
    purchase_cashflows: list[tuple[date, Decimal]]  # negative amounts for XIRR
    spot_source: str | None = None  # "manual" | "auto" | None
    spot_updated_at: datetime | None = None


def compute_ppf_summary(session: Session, *, user_id: int) -> PpfSummary:
    """Aggregate every PpfEntry on this user's PPF-broker accounts."""
    rows = list(
        session.exec(
            select(PpfEntry, Account)
            .join(Account, Account.id == PpfEntry.account_id)
            .where(Account.user_id == user_id)
        ).all()
    )
    balance = ZERO
    deposits = ZERO
    cashflows: list[tuple[date, Decimal]] = []
    for entry, _acc in rows:
        balance += entry.amount
        if entry.kind == PpfEntryKind.DEPOSIT:
            deposits += entry.amount
            cashflows.append((entry.entry_date, -entry.amount))
    return PpfSummary(
        balance_inr=balance,
        deposits_inr=deposits,
        deposit_cashflows=cashflows,
    )


def _resolve_gold_spot(
    session: Session, user_id: int
) -> tuple[Decimal | None, str | None, datetime | None]:
    """Return (₹/g, source, updated_at). Source: "manual" | "auto" | None."""
    settings = session.get(UserSettings, user_id)
    if settings and settings.gold_price_per_gram_inr is not None:
        return settings.gold_price_per_gram_inr, "manual", settings.updated_at
    row = session.get(SystemSetting, "gold_spot_inr_per_gram")
    if row is None:
        return None, None, None
    try:
        return Decimal(row.value), "auto", row.updated_at
    except (ValueError, ArithmeticError):
        return None, None, None


def compute_gold_summary(session: Session, *, user_id: int) -> GoldSummary:
    """Aggregate physical gold holdings; value at user-set spot or cost basis."""
    rows = list(
        session.exec(
            select(GoldHolding, Account)
            .join(Account, Account.id == GoldHolding.account_id)
            .where(Account.user_id == user_id)
        ).all()
    )
    spot, source, updated_at = _resolve_gold_spot(session, user_id)

    total_grams = ZERO
    cost_basis = ZERO
    cashflows: list[tuple[date, Decimal]] = []
    for h, _acc in rows:
        lot_cost = h.purchase_price_inr + h.making_charges_inr + h.gst_inr
        cost_basis += lot_cost
        total_grams += h.grams
        cashflows.append((h.purchase_date, -lot_cost))
    value = (total_grams * spot) if spot is not None else cost_basis
    return GoldSummary(
        grams=total_grams,
        cost_basis_inr=cost_basis,
        value_inr=value,
        spot_per_gram_inr=spot,
        purchase_cashflows=cashflows,
        spot_source=source,
        spot_updated_at=updated_at,
    )


def compute_summary(session: Session, *, user_id: int) -> PortfolioSummary:
    enriched, fx_inr = enrich_holdings(session, user_id=user_id)

    invested_inr = ZERO
    value_inr = ZERO
    realized_inr = ZERO
    dividends_inr = ZERO
    missing = 0

    for e in enriched:
        ccy = e.asset.currency
        inv = _to_inr(e.h.total_cost_native, ccy, fx_inr)
        if inv is not None:
            invested_inr += inv
        if e.market_value_inr is not None:
            value_inr += e.market_value_inr
        else:
            missing += 1
        rp = _to_inr(e.h.realized_pnl_native, ccy, fx_inr)
        if rp is not None:
            realized_inr += rp
        dv = _to_inr(e.h.dividends_received_native, ccy, fx_inr)
        if dv is not None:
            dividends_inr += dv

    # XIRR: combine all transactions as cashflows + final value as terminal inflow today.
    # Exclude transactions on assets the user has marked excluded_from_portfolio.
    excluded_ids = excluded_asset_ids(session, user_id)
    txs = [
        t for t in session.exec(_user_tx_stmt(user_id)).all()
        if t.asset_id not in excluded_ids
    ]
    asset_currency = {a.id: a.currency for a in session.exec(select(Asset)).all() if a.id}
    cfs = _txn_cashflows_inr(txs, asset_currency=asset_currency, fx_inr=fx_inr)

    # Fold PPF + physical gold into the portfolio-wide totals so the dashboard
    # reflects true net worth (not just the tradable / Transaction-backed slice).
    ppf = compute_ppf_summary(session, user_id=user_id)
    gold = compute_gold_summary(session, user_id=user_id)
    tradable_value = value_inr
    invested_inr += ppf.deposits_inr + gold.cost_basis_inr
    value_inr += ppf.balance_inr + gold.value_inr
    cfs.extend(ppf.deposit_cashflows)
    cfs.extend(gold.purchase_cashflows)

    if value_inr > 0:
        cfs.append((date.today(), value_inr))
    xirr = _xirr_safe(cfs)

    return PortfolioSummary(
        total_invested_inr=invested_inr,
        total_value_inr=value_inr,
        unrealized_pnl_inr=value_inr - invested_inr,
        realized_pnl_inr=realized_inr,
        dividends_inr=dividends_inr,
        fx_inr_used=fx_inr,
        missing_prices=missing,
        xirr=xirr,
        tradable_value_inr=tradable_value,
        ppf_balance_inr=ppf.balance_inr,
        gold_value_inr=gold.value_inr,
        gold_grams=gold.grams,
        gold_spot_per_gram_inr=gold.spot_per_gram_inr,
        gold_uses_cost_basis=(gold.spot_per_gram_inr is None and gold.grams > 0),
        gold_spot_source=gold.spot_source,
        gold_spot_updated_at=gold.spot_updated_at,
    )


# -------- allocation --------

@dataclass
class AllocationBucket:
    key: str
    label: str
    value_inr: Decimal


# Group fine-grained asset classes into broader buckets for allocation display.
# Indian and US equity/ETF stay separate; gold ETFs roll into the Indian ETF
# bucket; all mutual fund variants collapse into a single "Mutual fund" bucket.
_ASSET_CLASS_GROUPS: dict[str, tuple[str, str]] = {
    "equity_in": ("equity_in", "Equity (IN)"),
    "equity_us": ("equity_us", "Equity (US)"),
    "etf_in": ("etf_in", "ETF (IN)"),
    "etf_us": ("etf_us", "ETF (US)"),
    "gold_etf": ("etf_in", "ETF (IN)"),
    "mf_equity": ("mutual_fund", "Mutual fund"),
    "mf_debt": ("mutual_fund", "Mutual fund"),
    "mf_hybrid": ("mutual_fund", "Mutual fund"),
    "reit": ("reit", "REIT"),
}


def _asset_class_group(asset_class: str) -> tuple[str, str]:
    return _ASSET_CLASS_GROUPS.get(
        asset_class, (asset_class, asset_class.replace("_", " ").title())
    )


def compute_allocation(
    session: Session, *, user_id: int, dimension: str = "asset_class"
) -> list[AllocationBucket]:
    if dimension not in {"asset_class", "account"}:
        raise ValueError(f"Unsupported dimension: {dimension}")
    enriched, _ = enrich_holdings(session, user_id=user_id)

    if dimension == "asset_class":
        buckets: dict[str, Decimal] = defaultdict(Decimal)
        labels: dict[str, str] = {"ppf": "PPF", "physical_gold": "Physical gold"}
        for e in enriched:
            if e.market_value_inr is None:
                continue
            key, label = _asset_class_group(e.asset.asset_class)
            buckets[key] += e.market_value_inr
            labels.setdefault(key, label)
        # Tack on PPF and physical gold so allocation reflects full net worth.
        ppf = compute_ppf_summary(session, user_id=user_id)
        gold = compute_gold_summary(session, user_id=user_id)
        if ppf.balance_inr > 0:
            buckets["ppf"] += ppf.balance_inr
        if gold.value_inr > 0:
            buckets["physical_gold"] += gold.value_inr
        return [
            AllocationBucket(key=k, label=labels.get(k, k), value_inr=v)
            for k, v in buckets.items()
        ]

    # by account: requires per-account holdings
    accounts = {
        a.id: a
        for a in session.exec(select(Account).where(Account.user_id == user_id)).all()
        if a.id
    }
    excluded_ids = excluded_asset_ids(session, user_id)
    by_account: dict[int, Decimal] = defaultdict(Decimal)
    txs = list(session.exec(_user_tx_stmt(user_id)).all())
    by_acc_txs: dict[int, list[Transaction]] = defaultdict(list)
    for t in txs:
        by_acc_txs[t.account_id].append(t)

    fx_inr = latest_fx_inr(session)
    prices = latest_prices_by_asset(session)
    for acc_id, acc_txs in by_acc_txs.items():
        for asset_id, h in compute_holdings(acc_txs, strict=False).items():
            if asset_id in excluded_ids:
                continue
            price = prices.get(asset_id)
            if price is None:
                continue
            mv_native = h.qty * price.close_native
            mv_inr = _to_inr(mv_native, h.currency, fx_inr)
            if mv_inr is not None:
                by_account[acc_id] += mv_inr

    # PPF balance contributes to its source account; physical gold likewise.
    for entry, acc in session.exec(
        select(PpfEntry, Account)
        .join(Account, Account.id == PpfEntry.account_id)
        .where(Account.user_id == user_id)
    ).all():
        if acc.id is not None:
            by_account[acc.id] += entry.amount
            accounts.setdefault(acc.id, acc)
    spot, _src, _upd = _resolve_gold_spot(session, user_id)
    for h, acc in session.exec(
        select(GoldHolding, Account)
        .join(Account, Account.id == GoldHolding.account_id)
        .where(Account.user_id == user_id)
    ).all():
        if acc.id is None:
            continue
        lot_cost = h.purchase_price_inr + h.making_charges_inr + h.gst_inr
        lot_value = (h.grams * spot) if spot is not None else lot_cost
        by_account[acc.id] += lot_value
        accounts.setdefault(acc.id, acc)

    return [
        AllocationBucket(
            key=str(acc_id),
            label=accounts[acc_id].name if acc_id in accounts else f"#{acc_id}",
            value_inr=v,
        )
        for acc_id, v in by_account.items()
    ]


# -------- per-asset XIRR --------

def compute_per_asset_xirr(session: Session, *, user_id: int) -> dict[int, Decimal | None]:
    fx_inr = latest_fx_inr(session)
    prices = latest_prices_by_asset(session)
    excluded_ids = excluded_asset_ids(session, user_id)
    asset_currency = {a.id: a.currency for a in session.exec(select(Asset)).all() if a.id}
    by_asset: dict[int, list[Transaction]] = defaultdict(list)
    for t in session.exec(_user_tx_stmt(user_id)).all():
        if t.asset_id in excluded_ids:
            continue
        by_asset[t.asset_id].append(t)
    out: dict[int, Decimal | None] = {}
    for asset_id, txs in by_asset.items():
        cfs = _txn_cashflows_inr(txs, asset_currency=asset_currency, fx_inr=fx_inr)
        # Add terminal value if still holding.
        h = compute_holdings(txs, strict=False).get(asset_id)
        if h and h.qty > 0 and asset_id in prices:
            mv_native = h.qty * prices[asset_id].close_native
            mv_inr = _to_inr(mv_native, h.currency, fx_inr)
            if mv_inr is not None:
                cfs.append((date.today(), mv_inr))
        out[asset_id] = _xirr_safe(cfs)
    return out
