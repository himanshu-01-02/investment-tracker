"""Shared test fixtures.

Required env vars are set at module load time (before any ``app.*`` import) so
the strict Pydantic settings don't reject test runs. We then replace the global
Postgres engine with an in-memory SQLite engine so the suite runs without Docker.
"""

import os

# Must come before any `app.*` import — Pydantic Settings reads env at class init.
os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_DB", "test")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-prod-but-long-enough-32+")
os.environ.setdefault("SCHEDULER_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlmodel import Session, SQLModel, create_engine  # noqa: E402

import app.core.bootstrap as bootstrap_module  # noqa: E402
import app.core.db as db_module  # noqa: E402
import app.main as main_module  # noqa: E402
import app.models  # noqa: E402, F401  -- registers all tables on SQLModel.metadata


@pytest.fixture(autouse=True)
def test_engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    monkeypatch.setattr(db_module, "engine", engine)
    monkeypatch.setattr(bootstrap_module, "engine", engine)
    # Skip first-run admin bootstrap in tests so each test fully controls user state.
    monkeypatch.setattr(main_module, "ensure_first_admin", lambda: None)
    SQLModel.metadata.create_all(engine)
    yield engine


@pytest.fixture(autouse=True)
def _no_amfi_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent the MF Central importer from hitting amfiindia.com during tests.

    The importer calls :func:`amfi_lookup.find_scheme` for every parsed row;
    by default this would trigger a NAVAll.txt download. Tests that need the
    matcher to actually succeed should override this fixture (or directly
    patch ``_load_amfi_index``) with a curated scheme list.
    """
    from app.services.importers import amfi_lookup

    amfi_lookup.reset_cache()
    monkeypatch.setattr(amfi_lookup, "_load_amfi_index", lambda *a, **kw: [])


@pytest.fixture
def session(test_engine: object) -> Iterator[Session]:
    with Session(test_engine) as s:  # type: ignore[arg-type]
        yield s


@pytest.fixture
def user(session: Session):
    """Create a test user. Owned-resource fixtures should reference user.id."""
    from app.core.security import hash_password
    from app.models.user import User

    u = User(
        email="tester@example.com",
        hashed_password=hash_password("not-actually-used-in-service-tests"),
        is_admin=True,
        is_active=True,
    )
    session.add(u)
    session.commit()
    session.refresh(u)
    return u


@pytest.fixture
def other_user(session: Session):
    """A second user for isolation tests."""
    from app.core.security import hash_password
    from app.models.user import User

    u = User(
        email="other@example.com",
        hashed_password=hash_password("not-actually-used-in-service-tests"),
        is_admin=False,
        is_active=True,
    )
    session.add(u)
    session.commit()
    session.refresh(u)
    return u
