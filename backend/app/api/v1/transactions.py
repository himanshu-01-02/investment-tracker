from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep, ensure_owned_account
from app.models.account import Account
from app.models.asset import Asset
from app.models.base import utcnow
from app.models.transaction import Transaction
from app.schemas.transaction import (
    TransactionCreate,
    TransactionRead,
    TransactionUpdate,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _ensure_refs(session, user_id: int, account_id: int, asset_id: int) -> None:
    ensure_owned_account(session, user_id, account_id)
    if session.get(Asset, asset_id) is None:
        raise HTTPException(status_code=404, detail=f"Asset {asset_id} not found")


def _owned_tx(session, user_id: int, tx_id: int) -> Transaction:
    obj = session.get(Transaction, tx_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    acc = session.get(Account, obj.account_id)
    if acc is None or acc.user_id != user_id:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return obj


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    session: SessionDep,
    user: CurrentUser,
) -> Transaction:
    _ensure_refs(session, user.id, payload.account_id, payload.asset_id)
    obj = Transaction(**payload.model_dump())
    session.add(obj)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Duplicate transaction (same external_ref under this account)",
        ) from exc
    session.refresh(obj)
    return obj


@router.get("", response_model=list[TransactionRead])
def list_transactions(
    session: SessionDep,
    user: CurrentUser,
    account_id: int | None = None,
    asset_id: int | None = None,
    limit: int = 500,
    offset: int = 0,
) -> list[Transaction]:
    stmt = (
        select(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .where(Account.user_id == user.id)
        .order_by(
            Transaction.trade_date.desc(),  # type: ignore[union-attr]
            Transaction.id.desc(),  # type: ignore[union-attr]
        )
    )
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    if asset_id is not None:
        stmt = stmt.where(Transaction.asset_id == asset_id)
    stmt = stmt.limit(min(limit, 2000)).offset(offset)
    return list(session.exec(stmt).all())


@router.get("/{tx_id}", response_model=TransactionRead)
def get_transaction(tx_id: int, session: SessionDep, user: CurrentUser) -> Transaction:
    return _owned_tx(session, user.id, tx_id)


@router.patch("/{tx_id}", response_model=TransactionRead)
def update_transaction(
    tx_id: int,
    payload: TransactionUpdate,
    session: SessionDep,
    user: CurrentUser,
) -> Transaction:
    obj = _owned_tx(session, user.id, tx_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, session: SessionDep, user: CurrentUser) -> None:
    obj = _owned_tx(session, user.id, tx_id)
    session.delete(obj)
    session.commit()
