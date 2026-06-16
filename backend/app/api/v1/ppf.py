from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep, ensure_owned_account
from app.models.account import Account
from app.models.base import utcnow
from app.models.enums import BrokerType
from app.models.ppf import PpfEntry
from app.schemas.ppf import PpfEntryCreate, PpfEntryRead, PpfEntryUpdate

router = APIRouter(prefix="/ppf", tags=["ppf"])


def _ensure_ppf_account(session, user_id: int, account_id: int) -> Account:
    acc = ensure_owned_account(session, user_id, account_id)
    if acc.broker_type != BrokerType.PPF:
        raise HTTPException(
            status_code=400,
            detail=f"Account {account_id} is not a PPF account",
        )
    return acc


def _owned_entry(session, user_id: int, entry_id: int) -> PpfEntry:
    obj = session.get(PpfEntry, entry_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="PPF entry not found")
    acc = session.get(Account, obj.account_id)
    if acc is None or acc.user_id != user_id:
        raise HTTPException(status_code=404, detail="PPF entry not found")
    return obj


@router.post("/entries", response_model=PpfEntryRead, status_code=status.HTTP_201_CREATED)
def create_ppf_entry(
    payload: PpfEntryCreate,
    session: SessionDep,
    user: CurrentUser,
) -> PpfEntry:
    _ensure_ppf_account(session, user.id, payload.account_id)
    data = payload.model_dump()
    data["fy"] = payload.resolved_fy()
    obj = PpfEntry(**data)
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.get("/entries", response_model=list[PpfEntryRead])
def list_ppf_entries(
    session: SessionDep,
    user: CurrentUser,
    account_id: int | None = None,
    fy: str | None = None,
) -> list[PpfEntry]:
    stmt = (
        select(PpfEntry)
        .join(Account, Account.id == PpfEntry.account_id)
        .where(Account.user_id == user.id)
        .order_by(
            PpfEntry.entry_date.desc(),  # type: ignore[union-attr]
            PpfEntry.id.desc(),  # type: ignore[union-attr]
        )
    )
    if account_id is not None:
        stmt = stmt.where(PpfEntry.account_id == account_id)
    if fy is not None:
        stmt = stmt.where(PpfEntry.fy == fy)
    return list(session.exec(stmt).all())


@router.patch("/entries/{entry_id}", response_model=PpfEntryRead)
def update_ppf_entry(
    entry_id: int,
    payload: PpfEntryUpdate,
    session: SessionDep,
    user: CurrentUser,
) -> PpfEntry:
    obj = _owned_entry(session, user.id, entry_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ppf_entry(entry_id: int, session: SessionDep, user: CurrentUser) -> None:
    obj = _owned_entry(session, user.id, entry_id)
    session.delete(obj)
    session.commit()
