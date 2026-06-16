"""Idempotent first-run bootstrap: ensures an admin user exists."""

import logging

from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.db import engine
from app.core.security import hash_password
from app.models.user import User

logger = logging.getLogger(__name__)


def ensure_first_admin() -> None:
    """Create an admin user from FIRST_ADMIN_EMAIL / FIRST_ADMIN_PASSWORD.

    No-op if either env var is missing (in that case, register the admin via
    the ``/auth/register`` UI on first run). Idempotent: skips if any admin
    already exists.
    """
    settings = get_settings()
    if not settings.first_admin_email or not settings.first_admin_password:
        logger.info(
            "Bootstrap: FIRST_ADMIN_EMAIL/PASSWORD not set — skipping. "
            "Use /auth/register to create the admin account."
        )
        return

    with Session(engine) as session:
        existing = session.exec(select(User).where(User.is_admin == True)).first()  # noqa: E712
        if existing is not None:
            return
        admin = User(
            email=settings.first_admin_email,
            hashed_password=hash_password(settings.first_admin_password),
            is_admin=True,
            is_active=True,
        )
        session.add(admin)
        session.commit()
        logger.warning(
            "Bootstrap: created first admin user '%s'. CHANGE THE PASSWORD AT FIRST LOGIN.",
            settings.first_admin_email,
        )
