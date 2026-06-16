"""Price/NAV/FX provider framework + scheduled refresh.

Each provider returns ``ProviderResult`` containing rows ready to upsert into
``prices`` or ``fx_rates``. Providers are intentionally pure (no DB writes) so
they're trivial to unit-test with mocked HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class PriceRow:
    """One ``prices`` row keyed by (isin OR ticker, currency)."""

    as_of: date
    close_native: Decimal
    isin: str | None = None
    ticker: str | None = None


@dataclass
class FxRow:
    as_of: date
    pair: str  # e.g. "USDINR"
    rate: Decimal


@dataclass
class ProviderResult:
    source: str
    prices: list[PriceRow] = field(default_factory=list)
    fx: list[FxRow] = field(default_factory=list)
    notes: str | None = None


class ProviderError(RuntimeError):
    """Raised when a provider can't fetch or parse data."""
