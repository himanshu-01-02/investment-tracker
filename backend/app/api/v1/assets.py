from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.asset import Asset
from app.models.base import utcnow
from app.schemas.asset import AssetCreate, AssetRead, AssetUpdate

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
def create_asset(
    payload: AssetCreate,
    session: SessionDep,
    _user: CurrentUser,
) -> Asset:
    obj = Asset(**payload.model_dump())
    session.add(obj)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="ISIN already exists") from exc
    session.refresh(obj)
    return obj


@router.get("", response_model=list[AssetRead])
def list_assets(
    session: SessionDep,
    _user: CurrentUser,
    q: str | None = None,
) -> list[Asset]:
    stmt = select(Asset).order_by(Asset.name)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            (Asset.name.ilike(like)) | (Asset.ticker.ilike(like)) | (Asset.isin.ilike(like))
        )
    return list(session.exec(stmt).all())


@router.get("/{asset_id}", response_model=AssetRead)
def get_asset(asset_id: int, session: SessionDep, _user: CurrentUser) -> Asset:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return obj


@router.patch("/{asset_id}", response_model=AssetRead)
def update_asset(
    asset_id: int,
    payload: AssetUpdate,
    session: SessionDep,
    _user: CurrentUser,
) -> Asset:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    obj.updated_at = utcnow()
    session.add(obj)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="ISIN already exists") from exc
    session.refresh(obj)
    return obj


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(asset_id: int, session: SessionDep, _user: CurrentUser) -> None:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    session.delete(obj)
    session.commit()
