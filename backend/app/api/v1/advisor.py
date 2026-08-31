"""Advisor bot endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.core.config import get_settings
from app.schemas.advisor import (
    AdvisorAskRequest,
    AdvisorConfigResponse,
    AdvisorResponse,
)
from app.services.advisor import AdvisorError, run_advisor
from app.services.advisor import llm as llm_module

router = APIRouter(prefix="/advisor", tags=["advisor"])


@router.get("/config", response_model=AdvisorConfigResponse)
def advisor_config(user: CurrentUser) -> AdvisorConfigResponse:
    """Report which advisor features are enabled server-side.

    Used by the frontend to hide market-facing buttons when no news API is
    configured, and to show a "not configured" banner when the LLM is off.
    """
    _ = user  # auth required; user unused
    s = get_settings()
    return AdvisorConfigResponse(
        llm_configured=llm_module.is_configured(),
        news_configured=bool(s.advisor_news_api_key),
        llm_model=s.advisor_llm_model,
        daily_call_limit=s.advisor_daily_call_limit,
    )


@router.post("/ask", response_model=AdvisorResponse)
def advisor_ask(
    payload: AdvisorAskRequest,
    session: SessionDep,
    user: CurrentUser,
) -> AdvisorResponse:
    try:
        return run_advisor(
            session,
            user_id=user.id,
            intent=payload.intent,
            question=payload.question,
            profile=payload.profile.model_dump() if payload.profile else None,
        )
    except AdvisorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
