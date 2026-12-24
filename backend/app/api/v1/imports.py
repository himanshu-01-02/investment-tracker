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
    MfcentralManualRequest,
    OverdueAccount,
    RemindersResponse,
)
from app.services.importers import ImportSummary, ParseError
from app.services.importers.cas import parse_cas_pdf
from app.services.importers.commit import commit_statement
from app.services.importers.mfcentral import SOURCE as MFCENTRAL_SOURCE
from app.services.importers.mfcentral import build_manual_statement, parse_mfcentral_pdf
from app.services.importers.vested import parse_vested_trades
from app.services.importers.zerodha import parse_zerodha_tradebook
from app.services.importers.zerodha_dividends import parse_zerodha_dividends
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
    "/zerodha/dividends",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_zerodha_dividends(
    session: SessionDep,
    user: CurrentUser,
    account_id: int = Query(..., description="Target Zerodha account"),
    file: UploadFile = File(
        ..., description="Zerodha Console Tax P&L (XLSX) or dividend report (CSV)"
    ),
) -> ImportResultRead:
    ensure_owned_account(session, user.id, account_id)
    data = await _read_upload(file)
    try:
        stmt = parse_zerodha_dividends(data)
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


def _revert_prior_mfcentral_imports(session, user_id: int) -> int:
    """Mark every active MF Central snapshot import as reverted and delete its
    transactions. Returns the number of imports reverted.

    MF Central Summary uploads are *snapshots*: each new upload represents
    the user's current holdings as of that date, so old synthetic BUYs would
    otherwise stack and corrupt cost basis. We replace rather than append.
    """
    prior = session.exec(
        select(Import).where(
            Import.user_id == user_id,
            Import.source == MFCENTRAL_SOURCE,
            Import.reverted_at.is_(None),  # type: ignore[union-attr]
        )
    ).all()
    if not prior:
        return 0
    prior_ids = [p.id for p in prior]
    txs = session.exec(
        select(Transaction).where(Transaction.import_id.in_(prior_ids))  # type: ignore[attr-defined]
    ).all()
    for tx in txs:
        session.delete(tx)
    now = datetime.now(timezone.utc)
    for p in prior:
        p.reverted_at = now
        session.add(p)
    session.flush()
    return len(prior)


@router.post(
    "/mfcentral",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_mfcentral(
    session: SessionDep,
    user: CurrentUser,
    password: str | None = Form(
        None, description="PDF password if the MF Central export is encrypted"
    ),
    file: UploadFile = File(
        ..., description="MF Central Consolidated Account Summary PDF (SoA Holdings)"
    ),
) -> ImportResultRead:
    """Import an MF Central CAS Summary PDF (SoA Holdings only).

    Each (folio, scheme) row in the SoA section becomes one synthetic ``BUY``
    at the row's average cost, creating one ``mutual_fund`` Account per folio.
    Demat Holdings are intentionally skipped — those should flow in via the
    depository CAS or broker tradebook importer instead.

    This is a *snapshot* importer: each upload **replaces** prior MF Central
    snapshot imports for this user (their transactions are deleted and the
    older imports are marked reverted). Re-uploading the exact same PDF is
    still a no-op via the file-hash idempotency check.
    """
    data = await _read_upload(file)
    file_hash = sha256_hex(data)
    # Idempotency short-circuit: same PDF bytes \u2192 reuse the prior import row
    # untouched (do NOT revert prior snapshots in this case). A *reverted*
    # prior row is treated as absent so the user can re-upload after a
    # revert; we delete the tombstone first to free the unique file_hash.
    existing = session.exec(
        select(Import).where(Import.user_id == user.id, Import.file_hash == file_hash)
    ).first()
    if existing is not None and existing.reverted_at is None:
        summary = (
            ImportSummary.model_validate(existing.parsed_result)
            if isinstance(existing.parsed_result, dict)
            else ImportSummary(
                rows_processed=0,
                assets_created=0,
                transactions_created=0,
                transactions_skipped=0,
            )
        )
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
    try:
        stmt = parse_mfcentral_pdf(data, password=password)
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    reverted = _revert_prior_mfcentral_imports(session, user.id)
    if reverted:
        stmt.warnings.append(
            f"Replaced {reverted} prior MF Central snapshot import(s)."
        )
    return commit_statement(
        session,
        account_id=None,
        user_id=user.id,
        file_hash=file_hash,
        raw_path=None,
        statement=stmt,
    )


@router.post(
    "/mfcentral/manual",
    response_model=ImportResultRead,
    status_code=status.HTTP_201_CREATED,
)
def import_mfcentral_manual(
    payload: MfcentralManualRequest,
    session: SessionDep,
    user: CurrentUser,
) -> ImportResultRead:
    """Manually add MF Central holdings when the PDF parser fails.

    Identical downstream semantics to the PDF importer (same source tag,
    same snapshot-replace behaviour, same external_ref scheme), so a
    successful PDF import later will cleanly replace these manual rows.

    The ``file_hash`` is a deterministic SHA-256 of the request payload so
    re-submitting the exact same set of rows is idempotent.
    """
    rows = [
        {
            "folio": e.folio.strip(),
            "scheme": e.scheme.strip(),
            "invested": str(e.invested),
            "units": str(e.units),
            "nav": str(e.nav),
            "navdate": e.nav_date.strftime("%d-%b-%Y"),
            # Optional manual overrides; empty string means "let the AMFI
            # name-matcher decide" (handled inside the importer).
            "isin": (e.isin or "").strip(),
            "scheme_code": (e.scheme_code or "").strip(),
        }
        for e in payload.entries
    ]
    canonical = "|".join(
        f"{r['folio']}:{r['scheme'].lower()}:{r['invested']}:{r['units']}:{r['navdate']}"
        for r in rows
    )
    as_of_str = payload.as_of.isoformat() if payload.as_of else ""
    file_hash = sha256_hex(f"mfcentral-manual:{as_of_str}:{canonical}".encode())

    existing = session.exec(
        select(Import).where(Import.user_id == user.id, Import.file_hash == file_hash)
    ).first()
    if existing is not None and existing.reverted_at is None:
        summary = (
            ImportSummary.model_validate(existing.parsed_result)
            if isinstance(existing.parsed_result, dict)
            else ImportSummary(
                rows_processed=0,
                assets_created=0,
                transactions_created=0,
                transactions_skipped=0,
            )
        )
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
        # Reverted tombstone — drop it so the new import can reuse the hash.
        session.delete(existing)
        session.flush()

    try:
        stmt = build_manual_statement(rows, payload.as_of)
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    reverted = _revert_prior_mfcentral_imports(session, user.id)
    if reverted:
        stmt.warnings.append(
            f"Replaced {reverted} prior MF Central snapshot import(s)."
        )
    return commit_statement(
        session,
        account_id=None,
        user_id=user.id,
        file_hash=file_hash,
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
    """Accounts that need a fresh import (last_imported_at older than `days`).

    Empty accounts (no transactions ever recorded) are excluded \u2014 they're
    typically placeholders the user created but never used; flagging them
    as "never imported" forever is just noise. Once a transaction lands the
    account becomes eligible for the staleness check again.
    """
    threshold = datetime.now(timezone.utc) - timedelta(days=days)
    accounts = session.exec(
        select(Account).where(Account.user_id == user.id).order_by(Account.name)
    ).all()
    overdue: list[OverdueAccount] = []
    now = datetime.now(timezone.utc)
    # PPF and physical-gold accounts use manual entry \u2014 exclude from reminders.
    SKIP_TYPES = {"ppf", "physical_gold", "other"}
    # Pre-compute which accounts have any transaction at all so we don't
    # spam reminders for empty placeholders.
    user_account_ids = [a.id for a in accounts if a.id is not None]
    accounts_with_tx: set[int] = set()
    if user_account_ids:
        rows = session.exec(
            select(Transaction.account_id)
            .where(Transaction.account_id.in_(user_account_ids))  # type: ignore[attr-defined]
            .distinct()
        ).all()
        accounts_with_tx = {r for r in rows if r is not None}
    for a in accounts:
        if a.broker_type in SKIP_TYPES:
            continue
        last = a.last_imported_at
        if last is None:
            if a.id not in accounts_with_tx:
                # Empty placeholder \u2014 don't pester the user.
                continue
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
