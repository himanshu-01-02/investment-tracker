from datetime import datetime, timezone

from fastapi import APIRouter, Query
from sqlmodel import Session

from app.core import db as db_module
from app.core.config import get_settings
from app.services.prices.scheduler import PROVIDERS, read_last_ok

router = APIRouter(tags=["health"])


def _threshold_seconds(name: str) -> int:
    s = get_settings()
    if name == "fx":
        return s.stale_fx_minutes * 60
    if name == "equity":
        return s.stale_equity_minutes * 60
    if name == "gold":
        return s.stale_gold_minutes * 60
    if name == "amfi":
        return s.stale_amfi_hours * 3600
    return 24 * 3600


@router.get("/health")
def health(include: list[str] = Query(default_factory=list)) -> dict[str, object]:
    """Liveness probe.

    Pass ``?include=prices`` to also return per-provider freshness metadata
    (timestamps + staleness only — no auth required, no values exposed).
    """
    body: dict[str, object] = {"status": "ok"}
    if "prices" in include:
        now = datetime.now(timezone.utc)
        items: list[dict[str, object]] = []
        with Session(db_module.engine) as session:
            for name in sorted(PROVIDERS.keys()):
                last = read_last_ok(session, name)
                threshold = _threshold_seconds(name)
                if last is None:
                    age: int | None = None
                    stale = True
                else:
                    age = max(0, int((now - last).total_seconds()))
                    stale = age > threshold
                items.append(
                    {
                        "source": name,
                        "last_ok": last.isoformat() if last else None,
                        "age_seconds": age,
                        "is_stale": stale,
                        "threshold_seconds": threshold,
                    }
                )
        body["prices"] = items
    return body
