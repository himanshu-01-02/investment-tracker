"""phase 2: accounts, assets, transactions, prices, fx, ppf, gold, snapshots, imports, goals, alerts

Revision ID: 0002_phase2
Revises: 0001_initial
Create Date: 2026-05-27 00:00:00.000000

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = "0002_phase2"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---------- accounts ----------
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("broker_type", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("last_imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_accounts_name", "accounts", ["name"])
    op.create_index("ix_accounts_broker_type", "accounts", ["broker_type"])

    # ---------- assets ----------
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("isin", sa.String(length=20), nullable=True),
        sa.Column("ticker", sa.String(length=32), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("asset_class", sa.String(length=32), nullable=False),
        sa.Column("exchange", sa.String(length=16), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assets_isin", "assets", ["isin"], unique=True)
    op.create_index("ix_assets_ticker", "assets", ["ticker"])
    op.create_index("ix_assets_asset_class", "assets", ["asset_class"])

    # ---------- imports (must come before transactions which FKs to it) ----------
    op.create_table(
        "imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("file_hash", sa.String(length=128), nullable=False),
        sa.Column("raw_path", sa.String(length=500), nullable=True),
        sa.Column("parsed_result", sa.JSON(), nullable=True),
        sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_imports_source", "imports", ["source"])
    op.create_index("ix_imports_file_hash", "imports", ["file_hash"], unique=True)

    # ---------- transactions ----------
    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("qty", sa.Numeric(22, 8), nullable=False, server_default=sa.text("0")),
        sa.Column("price_native", sa.Numeric(20, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("amount_native", sa.Numeric(20, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("fees_native", sa.Numeric(20, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("native_currency", sa.String(length=8), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("external_ref", sa.String(length=128), nullable=True),
        sa.Column("import_id", sa.Integer(), sa.ForeignKey("imports.id"), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "external_ref", name="uq_tx_account_external_ref"),
    )
    op.create_index("ix_transactions_account_id", "transactions", ["account_id"])
    op.create_index("ix_transactions_asset_id", "transactions", ["asset_id"])
    op.create_index("ix_transactions_type", "transactions", ["type"])
    op.create_index("ix_transactions_trade_date", "transactions", ["trade_date"])
    op.create_index("ix_transactions_external_ref", "transactions", ["external_ref"])
    op.create_index("ix_transactions_import_id", "transactions", ["import_id"])

    # ---------- prices ----------
    op.create_table(
        "prices",
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("close_native", sa.Numeric(20, 4), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("asset_id", "as_of", name="pk_prices"),
    )

    # ---------- fx_rates ----------
    op.create_table(
        "fx_rates",
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("pair", sa.String(length=8), nullable=False),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("as_of", "pair", name="pk_fx_rates"),
    )

    # ---------- ppf_entries ----------
    op.create_table(
        "ppf_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(20, 4), nullable=False),
        sa.Column("fy", sa.String(length=8), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ppf_entries_account_id", "ppf_entries", ["account_id"])
    op.create_index("ix_ppf_entries_entry_date", "ppf_entries", ["entry_date"])
    op.create_index("ix_ppf_entries_fy", "ppf_entries", ["fy"])

    # ---------- gold_holdings ----------
    op.create_table(
        "gold_holdings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("form", sa.String(length=16), nullable=False),
        sa.Column("grams", sa.Numeric(12, 4), nullable=False),
        sa.Column("purity", sa.Numeric(5, 4), nullable=False, server_default=sa.text("0.9999")),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("purchase_price_inr", sa.Numeric(20, 4), nullable=False),
        sa.Column("making_charges_inr", sa.Numeric(20, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("gst_inr", sa.Numeric(20, 4), nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_gold_holdings_account_id", "gold_holdings", ["account_id"])

    # ---------- holdings_snapshot ----------
    op.create_table(
        "holdings_snapshot",
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("qty", sa.Numeric(22, 8), nullable=False),
        sa.Column("avg_cost_native", sa.Numeric(20, 4), nullable=False),
        sa.Column("market_value_inr", sa.Numeric(20, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("as_of", "account_id", "asset_id", name="pk_holdings_snapshot"),
    )

    # ---------- goals ----------
    op.create_table(
        "goals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("target_amount_inr", sa.Numeric(20, 4), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("asset_class_filter", sa.JSON(), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # ---------- alerts ----------
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False, server_default=sa.text("'telegram'")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alerts_type", "alerts", ["type"])


def downgrade() -> None:
    op.drop_index("ix_alerts_type", table_name="alerts")
    op.drop_table("alerts")
    op.drop_table("goals")
    op.drop_table("holdings_snapshot")
    op.drop_index("ix_gold_holdings_account_id", table_name="gold_holdings")
    op.drop_table("gold_holdings")
    op.drop_index("ix_ppf_entries_fy", table_name="ppf_entries")
    op.drop_index("ix_ppf_entries_entry_date", table_name="ppf_entries")
    op.drop_index("ix_ppf_entries_account_id", table_name="ppf_entries")
    op.drop_table("ppf_entries")
    op.drop_table("fx_rates")
    op.drop_table("prices")
    op.drop_index("ix_transactions_import_id", table_name="transactions")
    op.drop_index("ix_transactions_external_ref", table_name="transactions")
    op.drop_index("ix_transactions_trade_date", table_name="transactions")
    op.drop_index("ix_transactions_type", table_name="transactions")
    op.drop_index("ix_transactions_asset_id", table_name="transactions")
    op.drop_index("ix_transactions_account_id", table_name="transactions")
    op.drop_table("transactions")
    op.drop_index("ix_imports_file_hash", table_name="imports")
    op.drop_index("ix_imports_source", table_name="imports")
    op.drop_table("imports")
    op.drop_index("ix_assets_asset_class", table_name="assets")
    op.drop_index("ix_assets_ticker", table_name="assets")
    op.drop_index("ix_assets_isin", table_name="assets")
    op.drop_table("assets")
    op.drop_index("ix_accounts_broker_type", table_name="accounts")
    op.drop_index("ix_accounts_name", table_name="accounts")
    op.drop_table("accounts")
