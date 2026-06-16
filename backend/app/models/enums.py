"""String enums shared across models. Stored as VARCHAR (not native Postgres
enum) to keep migrations simple and additions cheap."""

from enum import StrEnum


class BrokerType(StrEnum):
    ZERODHA_DEMAT = "zerodha_demat"
    ZERODHA_COIN = "zerodha_coin"
    EXTERNAL_MF = "external_mf"
    MUTUAL_FUND = "mutual_fund"  # generic MF folio created by CAS importer
    PPF = "ppf"
    PHYSICAL_GOLD = "physical_gold"
    VESTED = "vested"
    OTHER = "other"


class AssetClass(StrEnum):
    EQUITY_IN = "equity_in"
    EQUITY_US = "equity_us"
    ETF_IN = "etf_in"
    ETF_US = "etf_us"
    MF_EQUITY = "mf_equity"
    MF_DEBT = "mf_debt"
    MF_HYBRID = "mf_hybrid"
    GOLD_ETF = "gold_etf"
    REIT = "reit"


class Currency(StrEnum):
    INR = "INR"
    USD = "USD"


class TransactionType(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    SIP = "SIP"  # treated identically to BUY for holdings; flag for analytics
    DIVIDEND = "DIVIDEND"  # cash inflow, no qty change
    INTEREST = "INTEREST"  # cash inflow (e.g., bond coupon)
    BONUS = "BONUS"  # qty increase, zero cost
    SPLIT = "SPLIT"  # qty multiplier; price scales inversely


class PpfEntryKind(StrEnum):
    DEPOSIT = "DEPOSIT"
    INTEREST = "INTEREST"


class GoldForm(StrEnum):
    COIN = "coin"
    BAR = "bar"
    JEWELLERY = "jewellery"
    BISCUIT = "biscuit"
