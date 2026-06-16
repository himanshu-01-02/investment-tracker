from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.account import Account
from app.models.base import utcnow
from app.schemas.account import AccountCreate, AccountRead, AccountUpdate

router = APIRouter(prefix="/accounts", tags=["accounts"])


def _get_owned(session: SessionDep, user_id: int, account_id: int) -> Account:
    obj = session.get(Account, account_id)
    if obj is None or obj.user_id != user_id:
        raise HTTPException(status_code=404, detail="Account not found")
    return obj


@router.post("", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    session: SessionDep,
    user: CurrentUser,
) -> Account:
    obj = Account(**payload.model_dump(), user_id=user.id)
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.get("", response_model=list[AccountRead])
def list_accounts(session: SessionDep, user: CurrentUser) -> list[Account]:
    return list(
        session.exec(
            select(Account).where(Account.user_id == user.id).order_by(Account.name)
        ).all()
    )


@router.get("/{account_id}", response_model=AccountRead)
def get_account(account_id: int, session: SessionDep, user: CurrentUser) -> Account:
    return _get_owned(session, user.id, account_id)


@router.patch("/{account_id}", response_model=AccountRead)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    session: SessionDep,
    user: CurrentUser,
) -> Account:
    obj = _get_owned(session, user.id, account_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, session: SessionDep, user: CurrentUser) -> None:
    obj = _get_owned(session, user.id, account_id)
    session.delete(obj)
    session.commit()
