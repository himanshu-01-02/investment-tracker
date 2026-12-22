from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.api.deps import AdminUser, CurrentUser, SessionDep
from app.models.asset import Asset
from app.models.base import utcnow
from app.models.user_asset_exclusion import UserAssetExclusion
from app.schemas.asset import AssetCreate, AssetRead, AssetUpdate
from app.services.analytics import excluded_asset_ids

router = APIRouter(prefix="/assets", tags=["assets"])

# Assets are a catalog shared by every user. Anyone may add an asset (imports
# do this too), but changing or deleting one affects all users, so that needs
# an admin. ``excluded_from_portfolio`` is the exception: it is stored per user.


def _read(asset: Asset, excluded: set[int]) -> AssetRead:
    out = AssetRead.model_validate(asset)
    out.excluded_from_portfolio = asset.id in excluded
    return out


def _set_excluded(session: Session, user_id: int, asset_id: int, excluded: bool) -> None:
    row = session.get(UserAssetExclusion, (user_id, asset_id))
    if excluded and row is None:
        session.add(UserAssetExclusion(user_id=user_id, asset_id=asset_id))
    elif not excluded and row is not None:
        session.delete(row)


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
def create_asset(
    payload: AssetCreate,
    session: SessionDep,
    user: CurrentUser,
) -> AssetRead:
    data = payload.model_dump()
    excluded = data.pop("excluded_from_portfolio", False)
    obj = Asset(**data)
    session.add(obj)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="ISIN already exists") from exc
    if excluded:
        _set_excluded(session, user.id, obj.id, True)  # type: ignore[arg-type]
    session.commit()
    session.refresh(obj)
    return _read(obj, excluded_asset_ids(session, user.id))  # type: ignore[arg-type]


@router.get("", response_model=list[AssetRead])
def list_assets(
    session: SessionDep,
    user: CurrentUser,
    q: str | None = None,
) -> list[AssetRead]:
    stmt = select(Asset).order_by(Asset.name)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            (Asset.name.ilike(like)) | (Asset.ticker.ilike(like)) | (Asset.isin.ilike(like))
        )
    excluded = excluded_asset_ids(session, user.id)  # type: ignore[arg-type]
    return [_read(a, excluded) for a in session.exec(stmt).all()]


@router.get("/{asset_id}", response_model=AssetRead)
def get_asset(asset_id: int, session: SessionDep, user: CurrentUser) -> AssetRead:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return _read(obj, excluded_asset_ids(session, user.id))  # type: ignore[arg-type]


@router.patch("/{asset_id}", response_model=AssetRead)
def update_asset(
    asset_id: int,
    payload: AssetUpdate,
    session: SessionDep,
    user: CurrentUser,
) -> AssetRead:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    changes = payload.model_dump(exclude_unset=True)
    excluded = changes.pop("excluded_from_portfolio", None)
    if changes and not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can edit shared asset details",
        )
    if excluded is not None:
        _set_excluded(session, user.id, asset_id, excluded)  # type: ignore[arg-type]
    if changes:
        for k, v in changes.items():
            setattr(obj, k, v)
        obj.updated_at = utcnow()
        session.add(obj)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="ISIN already exists") from exc
    session.refresh(obj)
    return _read(obj, excluded_asset_ids(session, user.id))  # type: ignore[arg-type]


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(asset_id: int, session: SessionDep, _admin: AdminUser) -> None:
    obj = session.get(Asset, asset_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    session.delete(obj)
    session.commit()
