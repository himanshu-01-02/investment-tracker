from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlmodel import Session, select

from app.api.deps import CurrentUser, SessionDep
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_token_expiry,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import (
    GoogleLoginRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from app.services.google_oauth import GoogleAuthError, verify_google_id_token

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=raw_token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        domain=settings.auth_cookie_domain or None,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.auth_cookie_name,
        domain=settings.auth_cookie_domain or None,
        path="/api/v1/auth",
    )


def _issue_tokens(session: Session, user: User, response: Response) -> TokenResponse:
    """Mint an access token and a fresh rotating refresh token for ``user``."""
    settings = get_settings()
    raw_refresh = generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,  # type: ignore[arg-type]
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=refresh_token_expiry(),
        )
    )
    session.commit()

    _set_refresh_cookie(response, raw_refresh)
    access = create_access_token(subject=str(user.id))
    return TokenResponse(
        access_token=access,
        expires_in=settings.jwt_access_token_expire_minutes * 60,
    )


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().auth_rate_limit)
def register(request: Request, payload: RegisterRequest, session: SessionDep) -> User:
    """Register a new user.

    - The first user ever to register becomes the admin (bootstrap).
    - Subsequent registrations are allowed only when ``ALLOW_REGISTRATION=true``
      (the default). New (non-first) users are not admins.
    """
    settings = get_settings()
    any_user = session.exec(select(User)).first()
    is_first = any_user is None

    if not is_first and not settings.allow_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration is disabled on this instance.",
        )

    if session.exec(select(User).where(User.email == payload.email)).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        auth_provider="password",
        is_admin=is_first,
        is_active=True,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
@limiter.limit(get_settings().auth_rate_limit)
def login(
    request: Request,
    payload: LoginRequest,
    session: SessionDep,
    response: Response,
) -> TokenResponse:
    settings = get_settings()
    user = session.exec(select(User).where(User.email == payload.email)).first()

    # Uniform error for unknown user vs bad password (no account enumeration).
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password",
    )
    if user is None:
        raise invalid

    now = datetime.now(UTC)
    if user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to failed logins. Try again later.",
            )

    if user.hashed_password is None or not verify_password(payload.password, user.hashed_password):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.login_max_failed_attempts:
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            user.failed_login_count = 0
        session.add(user)
        session.commit()
        raise invalid

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")

    user.failed_login_count = 0
    user.locked_until = None
    session.add(user)
    session.commit()

    return _issue_tokens(session, user, response)


@router.post("/google", response_model=TokenResponse)
@limiter.limit(get_settings().auth_rate_limit)
def google_login(
    request: Request,
    payload: GoogleLoginRequest,
    session: SessionDep,
    response: Response,
) -> TokenResponse:
    """Sign in (or sign up) with a Google ID token from Google Identity Services."""
    try:
        claims = verify_google_id_token(payload.id_token)
    except GoogleAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    google_sub = str(claims["sub"])
    email = str(claims["email"]).lower()
    email_verified = bool(claims.get("email_verified", False))

    user = session.exec(select(User).where(User.google_sub == google_sub)).first()
    if user is None:
        # Link to an existing account with the same email, else create one.
        # Linking is only safe when Google has verified the address; otherwise
        # anyone could claim an existing account by its email.
        user = session.exec(select(User).where(User.email == email)).first()
        if user is not None:
            if not email_verified:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email exists. Sign in with your password.",
                )
            user.google_sub = google_sub
        else:
            settings = get_settings()
            any_user = session.exec(select(User)).first()
            is_first = any_user is None
            if not is_first and not settings.allow_registration:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Registration is disabled on this instance.",
                )
            user = User(
                email=email,
                hashed_password=None,
                auth_provider="google",
                google_sub=google_sub,
                is_admin=is_first,
                is_active=True,
            )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")

    user.email_verified = user.email_verified or email_verified
    session.add(user)
    session.commit()
    session.refresh(user)

    return _issue_tokens(session, user, response)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(get_settings().auth_rate_limit)
def refresh(request: Request, session: SessionDep, response: Response) -> TokenResponse:
    settings = get_settings()
    raw = request.cookies.get(settings.auth_cookie_name)
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session"
    )
    if not raw:
        raise unauthorized

    token_hash = hash_refresh_token(raw)
    record = session.exec(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).first()
    if record is None:
        raise unauthorized

    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)

    if record.revoked or expires_at <= datetime.now(UTC):
        # Reuse of a revoked token is a theft signal: revoke the whole chain.
        if record.revoked:
            for row in session.exec(
                select(RefreshToken).where(RefreshToken.user_id == record.user_id)
            ):
                row.revoked = True
                session.add(row)
            session.commit()
        raise unauthorized

    user = session.get(User, record.user_id)
    if user is None or not user.is_active:
        raise unauthorized

    # Rotate: revoke the presented token, then issue a new pair.
    record.revoked = True
    session.add(record)
    session.commit()

    return _issue_tokens(session, user, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, session: SessionDep, response: Response) -> Response:
    settings = get_settings()
    raw = request.cookies.get(settings.auth_cookie_name)
    if raw:
        record = session.exec(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw))
        ).first()
        if record is not None and not record.revoked:
            record.revoked = True
            session.add(record)
            session.commit()
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserPublic)
def me(current_user: CurrentUser) -> User:
    return current_user
