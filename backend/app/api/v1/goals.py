"""Goals CRUD + progress endpoint."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.base import utcnow
from app.models.goal_alert import Goal
from app.schemas.analytics import GoalCreate, GoalProgressRead, GoalRead, GoalUpdate
from app.services.analytics import enrich_holdings

router = APIRouter(prefix="/goals", tags=["goals"])


def _owned_goal(session, user_id: int, goal_id: int) -> Goal:
    obj = session.get(Goal, goal_id)
    if obj is None or obj.user_id != user_id:
        raise HTTPException(status_code=404, detail="Goal not found")
    return obj


@router.post("", response_model=GoalRead, status_code=status.HTTP_201_CREATED)
def create_goal(payload: GoalCreate, session: SessionDep, user: CurrentUser) -> Goal:
    obj = Goal(**payload.model_dump(), user_id=user.id)
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.get("", response_model=list[GoalRead])
def list_goals(session: SessionDep, user: CurrentUser) -> list[Goal]:
    return list(
        session.exec(
            select(Goal).where(Goal.user_id == user.id).order_by(Goal.target_date)
        ).all()
    )


@router.get("/{goal_id}", response_model=GoalRead)
def get_goal(goal_id: int, session: SessionDep, user: CurrentUser) -> Goal:
    return _owned_goal(session, user.id, goal_id)


@router.patch("/{goal_id}", response_model=GoalRead)
def update_goal(
    goal_id: int, payload: GoalUpdate, session: SessionDep, user: CurrentUser
) -> Goal:
    obj = _owned_goal(session, user.id, goal_id)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: int, session: SessionDep, user: CurrentUser) -> None:
    obj = _owned_goal(session, user.id, goal_id)
    session.delete(obj)
    session.commit()


@router.get("/{goal_id}/progress", response_model=GoalProgressRead)
def goal_progress(
    goal_id: int, session: SessionDep, user: CurrentUser
) -> GoalProgressRead:
    goal = _owned_goal(session, user.id, goal_id)

    enriched, _ = enrich_holdings(session, user_id=user.id)
    filt = set(goal.asset_class_filter or [])
    current = Decimal(0)
    for e in enriched:
        if filt and e.asset.asset_class not in filt:
            continue
        if e.market_value_inr is not None:
            current += e.market_value_inr

    target = goal.target_amount_inr
    pct = (current / target * Decimal(100)) if target > 0 else Decimal(0)
    if pct > Decimal(100):
        pct = Decimal(100)
    remaining = target - current
    if remaining < 0:
        remaining = Decimal(0)
    days_remaining = (goal.target_date - date.today()).days
    return GoalProgressRead(
        goal=GoalRead.model_validate(goal),
        current_value_inr=current,
        progress_pct=pct,
        remaining_inr=remaining,
        days_remaining=days_remaining,
    )
