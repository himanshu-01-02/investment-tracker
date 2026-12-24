"""Shared types and helpers for statement importers."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import AssetClass, BrokerType, Currency, TransactionType


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class ParsedAsset:
    """Asset descriptor extracted from a statement; resolved against `assets` table on commit."""

    name: str
    asset_class: AssetClass
    currency: Currency
    ticker: str | None = None
    isin: str | None = None
    exchange: str | None = None


@dataclass
class ParsedAccount:
    """Account descriptor for multi-account statements (e.g. CAS PDFs covering
    many folios). Resolution: match an existing user-owned Account by name +
    broker_type; if none, create one. Set ``external_ref`` to a stable folio /
    DP-ID so re-imports always map to the same account."""

    name: str
    broker_type: BrokerType
    currency: Currency = Currency.INR
    external_ref: str | None = None  # folio number or DP/BO id, stable across statements
    notes: str | None = None


# Every mutual-fund transaction, whatever the statement (MF Central Excel,
# CAS PDF, Coin tradebook), lands in one per-user "Mutual Funds" account so
# cross-statement duplicates are easy to spot and holdings aren't split.
MF_ACCOUNT_KEY = "mutual_funds"


def mutual_funds_account() -> ParsedAccount:
    return ParsedAccount(
        name="Mutual Funds",
        broker_type=BrokerType.MUTUAL_FUND,
        currency=Currency.INR,
        external_ref=MF_ACCOUNT_KEY,
        notes="All mutual funds, from every imported statement",
    )


@dataclass
class ParsedTransaction:
    """Row-level transaction extracted from a statement."""

    asset_key: str  # stable key used to dedupe ParsedAsset entries within one parse
    type: TransactionType
    trade_date: date
    qty: Decimal = Decimal(0)
    price_native: Decimal = Decimal(0)
    amount_native: Decimal = Decimal(0)
    fees_native: Decimal = Decimal(0)
    native_currency: Currency = Currency.INR
    external_ref: str | None = None
    notes: str | None = None
    # Multi-account statements set this; single-account importers leave it None
    # (the route's account_id arg is used instead).
    account_key: str | None = None


@dataclass
class ParsedStatement:
    source: str
    assets: dict[str, ParsedAsset] = field(default_factory=dict)
    transactions: list[ParsedTransaction] = field(default_factory=list)
    # Populated only by multi-account importers (CAS). Empty for CSV importers
    # that already have a target account_id from the route.
    accounts: dict[str, ParsedAccount] = field(default_factory=dict)
    # Free-form parser warnings (e.g. casparser reconciliation mismatches,
    # skipped tax rows). Surfaced in the import response so the user knows.
    warnings: list[str] = field(default_factory=list)


class ImportSummary(BaseModel):
    rows_processed: int
    assets_created: int
    transactions_created: int
    transactions_skipped: int  # already existed (idempotent re-import)
    accounts_created: int = 0
    accounts_matched: int = 0
    warnings: list[str] = []


class ParseError(ValueError):
    """Raised when a statement file is malformed or unrecognised."""
