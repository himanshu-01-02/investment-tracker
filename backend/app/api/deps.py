from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlmodel import Session, select

from app.core.db import get_session
from app.core.security import decode_access_token
from app.models.account import Account
from app.models.user import User

# tokenUrl is informational here; we expose JSON-based /auth/login.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(
    session: SessionDep,
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
        user_id_raw = payload.get("sub")
        if user_id_raw is None:
            raise JWTError("missing sub claim")
        user_id = int(user_id_raw)
    except (JWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = session.exec(select(User).where(User.id == user_id)).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def ensure_owned_account(session: Session, user_id: int, account_id: int) -> Account:
    """Fetch ``account_id`` and assert it belongs to ``user_id``.

    Returns the Account on success. Raises 404 in all other cases (including
    when the account exists but is owned by someone else — we don't disclose
    its existence to a non-owner).
    """
    acc = session.get(Account, account_id)
    if acc is None or acc.user_id != user_id:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
    return acc


def require_admin(user: CurrentUser) -> User:
    """Allow only admins. Used for routes that change data shared by every user
    (the asset catalog, stored prices, provider refreshes)."""
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
