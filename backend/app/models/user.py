from datetime import datetime

from sqlmodel import Field

from app.models.base import TimestampedBase


class User(TimestampedBase, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True, max_length=255)
    # Null for accounts created purely via an OAuth provider (e.g. Google).
    hashed_password: str | None = Field(default=None, max_length=255)
    is_active: bool = Field(default=True)
    is_admin: bool = Field(default=False)

    # ----- Authentication provider linkage -----
    # "password" for email/password accounts, "google" for Google SSO.
    auth_provider: str = Field(default="password", max_length=32)
    # Google's stable subject id (the "sub" claim); unique when present.
    google_sub: str | None = Field(default=None, max_length=255, index=True, unique=True)
    email_verified: bool = Field(default=False)

    # ----- Brute-force protection -----
    failed_login_count: int = Field(default=0)
    locked_until: datetime | None = Field(default=None)
