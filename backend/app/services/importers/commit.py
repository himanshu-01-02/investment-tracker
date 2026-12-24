"""Materialise a ParsedStatement into DB rows.

Idempotency strategy:
- A SHA-256 of the raw file content is unique on `imports.file_hash` — so the
  same file uploaded twice yields a 409 at the route layer.
- Each transaction has a stable `external_ref` keyed on broker trade-id (or a
  composite fallback). A row whose ref already exists in *any* of the user's
  accounts is skipped, so overlapping exports and the same file imported into
  two accounts never double count.
- Cross-statement duplicates: the same purchase often appears in two
  statements with different refs (a Coin SIP is in both the Coin tradebook and
  the MF Central CAS). A row is skipped when a transaction from a *different*
  source (ref prefix, or a manual entry) already exists for the same asset and
  direction, with the same units — or amount, for dividends — within
  ``DUPLICATE_WINDOW_DAYS``. Same-source rows are never fuzzy-matched: two
  identical same-day orders on one broker are both real.

Ingest modes:
- Single-account (CSV importers): caller passes ``account_id`` and
  ``statement.accounts`` is empty.
- Multi-account (CAS / MF Central): caller passes ``account_id=None`` and
  ``statement.accounts`` is populated. Each ParsedAccount is matched against
  an existing user-owned Account or created.
- Mixed (Zerodha tradebook with MF rows): both are given; transactions with
  an ``account_key`` go to that parsed account, the rest to ``account_id``.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.account import Account
from app.models.asset import Asset
from app.models.base import utcnow
from app.models.enums import TransactionType
from app.models.snapshot import Import
from app.models.transaction import Transaction
from app.schemas.imports import ImportResultRead
from app.services.importers import (
    ImportSummary,
    ParsedAccount,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
)

DUPLICATE_WINDOW_DAYS = 3  # allotment / NAV date can trail the order date
_UNIT_TOLERANCE = Decimal("0.001")  # statements print MF units to 3 decimals
_AMOUNT_TOLERANCE = Decimal("0.01")
# Transaction types that describe the same real-world event.
_DIRECTION = {
    TransactionType.BUY: "in",
    TransactionType.SIP: "in",
    TransactionType.SELL: "out",
    TransactionType.DIVIDEND: "cash",
    TransactionType.INTEREST: "cash",
    TransactionType.BONUS: "bonus",
    TransactionType.SPLIT: "split",
}


def _source(external_ref: str | None) -> str | None:
    """"zerodha:trade:123" -> "zerodha"; manual entries have no ref."""
    return external_ref.split(":", 1)[0] if external_ref else None


def _same_event(existing: Transaction, new: ParsedTransaction) -> bool:
    if _DIRECTION.get(existing.type) != _DIRECTION.get(new.type):
        return False
    if abs((existing.trade_date - new.trade_date).days) > DUPLICATE_WINDOW_DAYS:
        return False
    if _DIRECTION.get(new.type) == "cash":
        return abs(existing.amount_native - new.amount_native) <= _AMOUNT_TOLERANCE
    return abs(existing.qty - new.qty) <= _UNIT_TOLERANCE


def _resolve_or_create_asset(session: Session, p: ParsedAsset) -> tuple[Asset, bool]:
    """Returns (asset, created)."""
    asset: Asset | None = None
    if p.isin:
        asset = session.exec(select(Asset).where(Asset.isin == p.isin)).first()
    if asset is None and p.ticker:
        asset = session.exec(
            select(Asset).where(Asset.ticker == p.ticker, Asset.currency == p.currency)
        ).first()
    if asset is not None:
        return asset, False
    asset = Asset(
        isin=p.isin,
        ticker=p.ticker,
        name=p.name,
        asset_class=p.asset_class,
        exchange=p.exchange,
        currency=p.currency,
    )
    session.add(asset)
    session.flush()  # populate asset.id without committing the outer tx
    return asset, True


def _resolve_or_create_account(
    session: Session, user_id: int, p: ParsedAccount
) -> tuple[Account, bool]:
    """Match by (user, name, broker_type) — sufficient because the CAS importer
    encodes the folio/DP id into the name. Creates a new Account if none found.
    """
    existing = session.exec(
        select(Account).where(
            Account.user_id == user_id,
            Account.name == p.name,
            Account.broker_type == p.broker_type,
        )
    ).first()
    if existing is not None:
        return existing, False
    acc = Account(
        user_id=user_id,
        name=p.name,
        broker_type=p.broker_type,
        currency=p.currency,
        notes=p.notes,
    )
    session.add(acc)
    session.flush()
    return acc, True


def commit_statement(
    session: Session,
    *,
    account_id: int | None,
    user_id: int,
    file_hash: str,
    raw_path: str | None,
    statement: ParsedStatement,
) -> ImportResultRead:
    multi_account = bool(statement.accounts)
    if not multi_account and account_id is None:
        raise ValueError("Single-account statement: account_id is required")

    # Validate the default account up front so unowned/missing accounts
    # still produce a clean error before we create the Import row.
    target: Account | None = None
    if account_id is not None:
        target = session.get(Account, account_id)
        if target is None:
            raise ValueError(f"Account {account_id} not found")

    # Idempotency: same file → reuse existing row, return its summary.
    # A *reverted* prior row is treated as absent (the user explicitly
    # cleared its transactions, so a re-upload should re-import). We delete
    # the tombstone so the per-user unique file_hash is free for a fresh row.
    existing = session.exec(
        select(Import).where(Import.user_id == user_id, Import.file_hash == file_hash)
    ).first()
    if existing is not None and existing.reverted_at is None:
        summary = ImportSummary.model_validate(existing.parsed_result or {
            "rows_processed": 0,
            "assets_created": 0,
            "transactions_created": 0,
            "transactions_skipped": 0,
        })
        return ImportResultRead(
            id=existing.id,  # type: ignore[arg-type]
            source=existing.source,
            file_hash=existing.file_hash,
            created_at=existing.created_at,
            reverted_at=existing.reverted_at,
            summary=summary,
            duplicate=True,
        )
    if existing is not None and existing.reverted_at is not None:
        session.delete(existing)
        session.flush()

    imp = Import(
        user_id=user_id,
        source=statement.source,
        file_hash=file_hash,
        raw_path=raw_path,
        parsed_result=None,
    )
    session.add(imp)
    session.flush()

    # ---- accounts (multi-account mode only) ----
    account_id_by_key: dict[str, int] = {}
    accounts_created = 0
    accounts_matched = 0
    if multi_account:
        for key, p in statement.accounts.items():
            acc, created = _resolve_or_create_account(session, user_id, p)
            account_id_by_key[key] = acc.id  # type: ignore[assignment]
            if created:
                accounts_created += 1
            else:
                accounts_matched += 1

    # ---- assets ----
    asset_id_by_key: dict[str, int] = {}
    assets_created = 0
    for key, p in statement.assets.items():
        asset, created = _resolve_or_create_asset(session, p)
        asset_id_by_key[key] = asset.id  # type: ignore[assignment]
        assets_created += int(created)

    # ---- existing transactions, for duplicate checks ----
    # Everything the user already holds in the assets this statement touches,
    # across all of their accounts (one query instead of one per row).
    user_account_ids = session.exec(select(Account.id).where(Account.user_id == user_id)).all()
    known_refs: set[str] = set()
    existing_by_asset: dict[int, list[Transaction]] = defaultdict(list)
    if user_account_ids and asset_id_by_key:
        for t in session.exec(
            select(Transaction).where(
                Transaction.account_id.in_(user_account_ids),  # type: ignore[attr-defined]
                Transaction.asset_id.in_(set(asset_id_by_key.values())),  # type: ignore[attr-defined]
            )
        ).all():
            if t.external_ref:
                known_refs.add(t.external_ref)
            existing_by_asset[t.asset_id].append(t)
    matched_ids: set[int] = set()  # each existing row can absorb one duplicate

    # ---- transactions ----
    tx_created = 0
    tx_skipped = 0
    cross_source_dupes = 0
    touched_account_ids: set[int] = set()
    for ptx in statement.transactions:
        asset_id = asset_id_by_key[ptx.asset_key]
        if ptx.account_key is not None:
            if ptx.account_key not in account_id_by_key:
                # Parser bug: the txn points at an account it didn't declare.
                tx_skipped += 1
                continue
            tx_account_id = account_id_by_key[ptx.account_key]
        elif account_id is not None:
            tx_account_id = account_id
        else:
            # Parser bug: multi-account txn without an account_key.
            tx_skipped += 1
            continue

        # Same ref anywhere in the user's accounts → already imported.
        if ptx.external_ref and ptx.external_ref in known_refs:
            tx_skipped += 1
            continue
        # Same event already recorded from another statement / by hand.
        new_source = _source(ptx.external_ref)
        twin = next(
            (
                t
                for t in existing_by_asset[asset_id]
                if t.id not in matched_ids
                and _source(t.external_ref) != new_source
                and _same_event(t, ptx)
            ),
            None,
        )
        if twin is not None:
            matched_ids.add(twin.id)  # type: ignore[arg-type]
            tx_skipped += 1
            cross_source_dupes += 1
            continue
        tx = Transaction(
            account_id=tx_account_id,
            asset_id=asset_id,
            type=ptx.type,
            trade_date=ptx.trade_date,
            qty=ptx.qty,
            price_native=ptx.price_native,
            amount_native=ptx.amount_native,
            fees_native=ptx.fees_native,
            native_currency=ptx.native_currency,
            external_ref=ptx.external_ref,
            import_id=imp.id,
            notes=ptx.notes,
        )
        session.add(tx)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            # Re-attach the import row after rollback and continue.
            session.add(imp)
            session.flush()
            tx_skipped += 1
            continue
        tx_created += 1
        touched_account_ids.add(tx_account_id)
        if ptx.external_ref:
            known_refs.add(ptx.external_ref)

    warnings = list(statement.warnings)
    if cross_source_dupes:
        warnings.append(
            f"Skipped {cross_source_dupes} row(s) already recorded from another statement "
            f"or by hand (same holding, units/amount, and date within "
            f"{DUPLICATE_WINDOW_DAYS} days)."
        )
    summary = ImportSummary(
        rows_processed=len(statement.transactions),
        assets_created=assets_created,
        transactions_created=tx_created,
        transactions_skipped=tx_skipped,
        accounts_created=accounts_created,
        accounts_matched=accounts_matched,
        warnings=warnings,
    )
    imp.parsed_result = summary.model_dump()

    # Update last_imported_at on every account that received a transaction,
    # plus the explicitly chosen account (an import with nothing new still
    # counts as "up to date" for the reminder banner).
    if target is not None and target.id is not None:
        touched_account_ids.add(target.id)
    for aid in touched_account_ids:
        acc = session.get(Account, aid)
        if acc is not None:
            acc.last_imported_at = utcnow()
            session.add(acc)

    session.add(imp)
    session.commit()
    session.refresh(imp)
    return ImportResultRead(
        id=imp.id,  # type: ignore[arg-type]
        source=imp.source,
        file_hash=imp.file_hash,
        created_at=imp.created_at,
        reverted_at=imp.reverted_at,
        summary=summary,
        duplicate=False,
    )
