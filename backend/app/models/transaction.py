from datetime import date
from decimal import Decimal

from sqlalchemy import Numeric, UniqueConstraint
from sqlmodel import Field

from app.models.base import TimestampedBase
from app.models.enums import Currency, TransactionType

# Numeric column tuned for both INR + USD: 22 total digits, 8 fractional —
# easily covers fractional MF units (4 decimals) and tiny crypto-style precision.
QTY = Numeric(22, 8)
MONEY = Numeric(20, 4)


class Transaction(TimestampedBase, table=True):
    __tablename__ = "transactions"
    __table_args__ = (
        # Idempotent re-imports: same external_ref under same account is unique.
        UniqueConstraint("account_id", "external_ref", name="uq_tx_account_external_ref"),
    )

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounts.id", index=True)
    asset_id: int = Field(foreign_key="assets.id", index=True)
    type: TransactionType = Field(max_length=16, index=True)
    trade_date: date = Field(index=True)

    # Quantitative fields. All are Decimal; keep them required to prevent NULL math.
    # For DIVIDEND/INTEREST: qty=0, price_native=0, amount_native=cash inflow.
    # For SPLIT: qty=ratio (e.g., 2 for 1:2 split), price_native=0, amount_native=0.
    qty: Decimal = Field(default=Decimal(0), sa_type=QTY)
    price_native: Decimal = Field(default=Decimal(0), sa_type=MONEY)
    amount_native: Decimal = Field(default=Decimal(0), sa_type=MONEY)
    fees_native: Decimal = Field(default=Decimal(0), sa_type=MONEY)
    native_currency: Currency = Field(default=Currency.INR, max_length=8)

    external_ref: str | None = Field(default=None, max_length=128, index=True)
    import_id: int | None = Field(default=None, foreign_key="imports.id", index=True)
    notes: str | None = Field(default=None, max_length=500)
