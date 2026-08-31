from datetime import datetime

from sqlmodel import Field

from app.models.base import TimestampedBase


class RefreshToken(TimestampedBase, table=True):
    """Server-side record of an issued refresh token.

    Only the SHA-256 hash of the token is stored; the raw value lives solely in
    the client's httpOnly cookie. Rotation revokes the old row and inserts a new
    one, so a stolen-and-replayed token can be detected and the chain revoked.
    """

    __tablename__ = "refresh_tokens"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime = Field(nullable=False)
    revoked: bool = Field(default=False)
