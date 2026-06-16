from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep, ensure_owned_account
from app.models.account import Account
from app.models.base import utcnow
from app.models.enums import BrokerType
from app.models.gold import GoldHolding
from app.schemas.gold import GoldHoldingCreate, GoldHoldingRead, GoldHoldingUpdate

router = APIRouter(prefix="/gold", tags=["gold"])


def _ensure_gold_account(session, user_id: int, account_id: int) -> None:
    acc = ensure_owned_account(session, user_id, account_id)
    if acc.broker_type != BrokerType.PHYSICAL_GOLD:
        raise HTTPException(
            status_code=400,
            detail=f"Account {account_id} is not a physical-gold account",
        )


def _owned_holding(session, user_id: int, holding_id: int) -> GoldHolding:
    obj = session.get(GoldHolding, holding_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Gold holding not found")
    acc = session.get(Account, obj.account_id)
    if acc is None or acc.user_id != user_id:
        raise HTTPException(status_code=404, detail="Gold holding not found")
    return obj


@router.post("/holdings", response_model=GoldHoldingRead, status_code=status.HTTP_201_CREATED)
def create_gold_holding(
    payload: GoldHoldingCreate,
    session: SessionDep,
    user: CurrentUser,
) -> GoldHolding:
    _ensure_gold_account(session, user.id, payload.account_id)
    obj = GoldHolding(**payload.model_dump())
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.get("/holdings", response_model=list[GoldHoldingRead])
def list_gold_holdings(
    session: SessionDep,
    user: CurrentUser,
    account_id: int | None = None,
) -> list[GoldHolding]:
    stmt = (
        select(GoldHolding)
        .join(Account, Account.id == GoldHolding.account_id)
        .where(Account.user_id == user.id)
        .order_by(
            GoldHolding.purchase_date.desc(),  # type: ignore[union-attr]
            GoldHolding.id.desc(),  # type: ignore[union-attr]
        )
    )
    if account_id is not None:
        stmt = stmt.where(GoldHolding.account_id == account_id)
    return list(session.exec(stmt).all())


@router.patch("/holdings/{holding_id}", response_model=GoldHoldingRead)
def update_gold_holding(
    holding_id: int,
    payload: GoldHoldingUpdate,
    session: SessionDep,
    user: CurrentUser,
) -> GoldHolding:
    obj = _owned_holding(session, user.id, holding_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gold_holding(
    holding_id: int, session: SessionDep, user: CurrentUser
) -> None:
    obj = _owned_holding(session, user.id, holding_id)
    session.delete(obj)
    session.commit()
