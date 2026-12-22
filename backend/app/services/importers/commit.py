"""Materialise a ParsedStatement into DB rows.

Idempotency strategy:
- A SHA-256 of the raw file content is unique on `imports.file_hash` — so the
  same file uploaded twice yields a 409 at the route layer.
- Each transaction has a stable `external_ref` keyed on broker trade-id (or a
  composite fallback). If a duplicate slips past the file-level check we let
  the unique constraint `(account_id, external_ref)` raise IntegrityError per
  row and just count it as "skipped".

Two ingest modes:
- Single-account (CSV importers): caller passes ``account_id`` and
  ``statement.accounts`` is empty.
- Multi-account (CAS importer): caller passes ``account_id=None`` and
  ``statement.accounts`` is populated. Each ParsedAccount is matched against
  an existing user-owned Account or created.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.account import Account
from app.models.asset import Asset
from app.models.base import utcnow
from app.models.snapshot import Import
from app.models.transaction import Transaction
from app.schemas.imports import ImportResultRead
from app.services.importers import (
    ImportSummary,
    ParsedAccount,
    ParsedAsset,
    ParsedStatement,
)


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
    if multi_account and account_id is not None:
        raise ValueError("Multi-account statement: do not pass account_id")
    if not multi_account and account_id is None:
        raise ValueError("Single-account statement: account_id is required")

    # In single-account mode validate up front so unowned/missing accounts
    # still produce a clean error before we create the Import row.
    if not multi_account:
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

    # ---- transactions ----
    tx_created = 0
    tx_skipped = 0
    touched_account_ids: set[int] = set()
    for ptx in statement.transactions:
        asset_id = asset_id_by_key[ptx.asset_key]
        if multi_account:
            if ptx.account_key is None or ptx.account_key not in account_id_by_key:
                # Parser bug: every txn must point at a parsed account.
                tx_skipped += 1
                continue
            tx_account_id = account_id_by_key[ptx.account_key]
        else:
            tx_account_id = account_id  # type: ignore[assignment]

        # Detect existing row by (account_id, external_ref) to skip — this is
        # cheaper than letting the DB raise + rolling back per row.
        if ptx.external_ref:
            existing_tx = session.exec(
                select(Transaction).where(
                    Transaction.account_id == tx_account_id,
                    Transaction.external_ref == ptx.external_ref,
                )
            ).first()
            if existing_tx is not None:
                tx_skipped += 1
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

    summary = ImportSummary(
        rows_processed=len(statement.transactions),
        assets_created=assets_created,
        transactions_created=tx_created,
        transactions_skipped=tx_skipped,
        accounts_created=accounts_created,
        accounts_matched=accounts_matched,
        warnings=list(statement.warnings),
    )
    imp.parsed_result = summary.model_dump()

    # Update last_imported_at on every account that received a transaction.
    if multi_account:
        for aid in touched_account_ids:
            acc = session.get(Account, aid)
            if acc is not None:
                acc.last_imported_at = utcnow()
                session.add(acc)
    else:
        target.last_imported_at = utcnow()
        session.add(target)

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
