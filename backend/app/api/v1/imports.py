"""Statement-import endpoints + 15-day reminder."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep, ensure_owned_account
from app.models.account import Account
from app.models.snapshot import Import
from app.models.transaction import Transaction
from app.schemas.imports import (
    ImportListItem,
    ImportResultRead,
    OverdueAccount,
    RemindersResponse,
)
from app.services.importers import ImportSummary, ParseError
from app.services.importers.cas import parse_cas_pdf
from app.services.importers.commit import commit_statement
from app.services.importers.vested import parse_vested_trades
from app.services.importers.zerodha import parse_zerodha_tradebook
from app.services.importers import sha256_hex

router = APIRouter(prefix="/imports", tags=["imports"])

REMINDER_DAYS_DEFAULT = 15
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB; tradebooks/CAS rarely exceed a few MB


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large")
    return data


def _owned_import(session, user_id: int, import_id: int) -> Import:
    imp = session.get(Import, import_id)
    if imp is None or imp.user_id != user_id:
        raise HTTPException(status_code=404, detail="Import not found")
    return imp


@router.post(
    "/zerodha",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_zerodha(
    session: SessionDep,
    user: CurrentUser,
    account_id: int = Query(..., description="Target Zerodha account"),
    file: UploadFile = File(..., description="Zerodha Console tradebook CSV"),
) -> ImportResultRead:
    ensure_owned_account(session, user.id, account_id)
    data = await _read_upload(file)
    try:
        stmt = parse_zerodha_tradebook(data)
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return commit_statement(
        session,
        account_id=account_id,
        user_id=user.id,
        file_hash=sha256_hex(data),
        raw_path=None,
        statement=stmt,
    )


@router.post(
    "/vested",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_vested(
    session: SessionDep,
    user: CurrentUser,
    account_id: int = Query(..., description="Target Vested account"),
    file: UploadFile = File(..., description="Vested trades CSV"),
) -> ImportResultRead:
    ensure_owned_account(session, user.id, account_id)
    data = await _read_upload(file)
    try:
        stmt = parse_vested_trades(data)
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return commit_statement(
        session,
        account_id=account_id,
        user_id=user.id,
        file_hash=sha256_hex(data),
        raw_path=None,
        statement=stmt,
    )


@router.post(
    "/cas",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_cas(
    session: SessionDep,
    user: CurrentUser,
    password: str | None = Form(None, description="PDF password (PAN for most CAS files)"),
    file: UploadFile = File(..., description="CAMS / KFintech Detailed CAS PDF"),
) -> ImportResultRead:
    """Import a CAMS or KFintech mutual-fund Detailed CAS PDF.

    The file covers every AMC/folio held against your PAN. The importer
    auto-creates one ``mutual_fund`` Account per (AMC, folio) and ingests every
    purchase/SIP/redemption/dividend as a transaction. Re-uploading the same
    PDF is a no-op (idempotent on file hash); re-uploading an overlapping
    period dedupes per-row on the stable ``cas:<folio>:<isin>:<date>:...`` ref.
    """
    data = await _read_upload(file)
    try:
        stmt = parse_cas_pdf(data, password=password)
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return commit_statement(
        session,
        account_id=None,
        user_id=user.id,
        file_hash=sha256_hex(data),
        raw_path=None,
        statement=stmt,
    )


@router.get("", response_model=list[ImportListItem])
def list_imports(session: SessionDep, user: CurrentUser) -> list[ImportListItem]:
    rows = session.exec(
        select(Import).where(Import.user_id == user.id).order_by(Import.created_at.desc())  # type: ignore[union-attr]
    ).all()
    out: list[ImportListItem] = []
    for r in rows:
        summary: ImportSummary | None = None
        if isinstance(r.parsed_result, dict):
            try:
                summary = ImportSummary.model_validate(r.parsed_result)
            except Exception:
                summary = None
        out.append(
            ImportListItem(
                id=r.id,  # type: ignore[arg-type]
                source=r.source,
                file_hash=r.file_hash,
                created_at=r.created_at,
                reverted_at=r.reverted_at,
                summary=summary,
            )
        )
    return out


@router.post("/{import_id}/revert", response_model=ImportListItem)
def revert_import(
    import_id: int, session: SessionDep, user: CurrentUser
) -> ImportListItem:
    imp = _owned_import(session, user.id, import_id)
    if imp.reverted_at is not None:
        raise HTTPException(status_code=409, detail="Import already reverted")

    txs = session.exec(
        select(Transaction).where(Transaction.import_id == import_id)
    ).all()
    for tx in txs:
        session.delete(tx)
    imp.reverted_at = datetime.now(timezone.utc)
    session.add(imp)
    session.commit()
    session.refresh(imp)

    summary = (
        ImportSummary.model_validate(imp.parsed_result)
        if isinstance(imp.parsed_result, dict)
        else None
    )
    return ImportListItem(
        id=imp.id,  # type: ignore[arg-type]
        source=imp.source,
        file_hash=imp.file_hash,
        created_at=imp.created_at,
        reverted_at=imp.reverted_at,
        summary=summary,
    )


@router.get("/reminders", response_model=RemindersResponse)
def import_reminders(
    session: SessionDep,
    user: CurrentUser,
    days: int = Query(REMINDER_DAYS_DEFAULT, ge=1, le=365),
) -> RemindersResponse:
    """Accounts that need a fresh import (last_imported_at older than `days`)."""
    threshold = datetime.now(timezone.utc) - timedelta(days=days)
    accounts = session.exec(
        select(Account).where(Account.user_id == user.id).order_by(Account.name)
    ).all()
    overdue: list[OverdueAccount] = []
    now = datetime.now(timezone.utc)
    # PPF and physical-gold accounts use manual entry — exclude from reminders.
    SKIP_TYPES = {"ppf", "physical_gold", "other"}
    for a in accounts:
        if a.broker_type in SKIP_TYPES:
            continue
        last = a.last_imported_at
        if last is None:
            overdue.append(
                OverdueAccount(
                    account_id=a.id,  # type: ignore[arg-type]
                    name=a.name,
                    broker_type=a.broker_type,
                    last_imported_at=None,
                    days_since=None,
                )
            )
            continue
        last_aware = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
        if last_aware < threshold:
            overdue.append(
                OverdueAccount(
                    account_id=a.id,  # type: ignore[arg-type]
                    name=a.name,
                    broker_type=a.broker_type,
                    last_imported_at=last_aware,
                    days_since=(now - last_aware).days,
                )
            )
    return RemindersResponse(threshold_days=days, overdue=overdue)
