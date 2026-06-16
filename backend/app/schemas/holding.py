"""Read-only schemas for the holdings derivation endpoint."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import AssetClass, Currency


class HoldingRead(BaseModel):
    asset_id: int
    asset_name: str
    ticker: str | None
    isin: str | None
    asset_class: AssetClass
    currency: Currency
    qty: Decimal
    avg_cost_native: Decimal
    total_cost_native: Decimal
    realized_pnl_native: Decimal
    dividends_received_native: Decimal
    latest_price_native: Decimal | None = None
    latest_price_as_of: date | None = None
    manual_price: bool = False
    excluded_from_portfolio: bool = False


class HoldingsResponse(BaseModel):
    items: list[HoldingRead]
