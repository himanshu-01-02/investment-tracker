"""Orchestrator: intent -> gather context -> call LLM -> validate JSON.

The public function :func:`run_advisor` is called from the FastAPI route. It:

  1. Builds a grounded PORTFOLIO_CONTEXT via :mod:`context`.
  2. Fetches MARKET_CONTEXT for market-facing intents.
  3. Renders the intent-specific user prompt.
  4. Calls the LLM once, then once more (repair pass) if the JSON is invalid.
  5. Validates the JSON against ``AdvisorResponse`` and returns it.

Rate limiting is a simple in-memory per-user daily counter -- adequate for a
single-worker deployment. Move to Redis if you go multi-worker.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import UTC, date, datetime
from typing import Any

from pydantic import ValidationError
from sqlmodel import Session

from app.core.config import get_settings
from app.schemas.advisor import AdvisorResponse
from app.services.advisor import llm as llm_module
from app.services.advisor.context import build_portfolio_context
from app.services.advisor.market import fetch_market_context, is_market_context_usable
from app.services.advisor.prompts import (
    ALL_INTENTS,
    INTENT_ALLOCATION,
    INTENT_BAD_INVESTMENT,
    INTENT_MARKET_MOVERS,
    INTENT_NEXT_SURGE,
    INTENT_REFUSAL,
    REPAIR_USER_MESSAGE,
    SYSTEM_PROMPT,
    user_template_for,
)

logger = logging.getLogger(__name__)


class AdvisorError(RuntimeError):
    """Raised for any advisor failure that should surface as HTTP 4xx/5xx."""

    def __init__(self, message: str, *, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


# ---------- rate limiting ----------

_rate_lock = threading.Lock()
_rate_counters: dict[int, tuple[date, int]] = {}


def _check_rate_limit(user_id: int, daily_limit: int) -> None:
    today = datetime.now(UTC).date()
    with _rate_lock:
        entry = _rate_counters.get(user_id)
        if entry is None or entry[0] != today:
            _rate_counters[user_id] = (today, 1)
            return
        day, count = entry
        if count >= daily_limit:
            raise AdvisorError(
                f"Daily advisor quota reached ({daily_limit} calls). "
                "Try again tomorrow.",
                status_code=429,
            )
        _rate_counters[user_id] = (day, count + 1)


def reset_rate_limits() -> None:
    """Test helper: clear the in-memory quota counters."""
    with _rate_lock:
        _rate_counters.clear()


# ---------- orchestration ----------

def _needs_market_context(intent: str) -> bool:
    return intent in (INTENT_MARKET_MOVERS, INTENT_NEXT_SURGE)


def _build_user_message(
    intent: str,
    *,
    portfolio_ctx: dict[str, Any],
    market_ctx: dict[str, Any],
    profile: dict[str, Any] | None,
    question: str,
) -> str:
    template = user_template_for(intent)
    portfolio_json = json.dumps(portfolio_ctx, indent=2, default=str)
    market_json = json.dumps(market_ctx, indent=2, default=str)
    profile_json = json.dumps(profile or {}, indent=2, default=str)
    return template.format(
        portfolio_json=portfolio_json,
        market_json=market_json,
        profile_json=profile_json,
        question=question.strip(),
    )


def _parse_response(raw: str, *, intent: str) -> AdvisorResponse:
    text = raw.strip()
    # Strip markdown fences if the model wrapped its JSON.
    if text.startswith("```"):
        text = text.strip("`")
        if "\n" in text:
            text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0].strip()
    data = json.loads(text)
    obj = AdvisorResponse.model_validate(data)
    # Guard against the model returning an unrelated intent.
    if obj.intent not in (intent, INTENT_REFUSAL):
        raise ValueError(f"Model returned wrong intent: {obj.intent!r}")
    return obj


def _refusal(reason: str) -> AdvisorResponse:
    return AdvisorResponse(
        intent=INTENT_REFUSAL,
        summary=reason,
        findings=[],
        questions_for_user=[],
        disclaimer="Educational analysis only. Not investment advice.",
    )


def run_advisor(
    session: Session,
    *,
    user_id: int,
    intent: str,
    question: str,
    profile: dict[str, Any] | None = None,
) -> AdvisorResponse:
    """Run the advisor pipeline end-to-end. Raises :class:`AdvisorError` on
    caller-visible failures (not configured, quota, bad JSON after repair)."""
    if intent not in ALL_INTENTS:
        raise AdvisorError(f"Unsupported intent: {intent}", status_code=400)
    if not question or not question.strip():
        raise AdvisorError("Question must be non-empty", status_code=400)
    if len(question) > 2000:
        raise AdvisorError("Question too long (max 2000 chars)", status_code=400)

    settings = get_settings()
    if not llm_module.is_configured():
        raise AdvisorError(
            "Advisor bot is not configured on this server. "
            "Ask the administrator to set ADVISOR_LLM_API_KEY.",
            status_code=503,
        )

    _check_rate_limit(user_id, settings.advisor_daily_call_limit)

    portfolio_ctx = build_portfolio_context(session, user_id=user_id)

    if _needs_market_context(intent):
        market_ctx = fetch_market_context(sectors=portfolio_ctx.get("user_sectors", []))
        if not is_market_context_usable(market_ctx, settings.advisor_news_max_age_hours):
            return _refusal(
                "Live market data is unavailable or stale, so I can't make a "
                "forward-looking call right now. Configure a news provider "
                "(ADVISOR_NEWS_API_KEY) or ask a portfolio question instead."
            )
    else:
        market_ctx = {"headlines": [], "provider": "none", "reason": "not_required"}

    # For allocation, an empty portfolio is a bad UX -- refuse early.
    if intent != INTENT_MARKET_MOVERS and not portfolio_ctx.get("holdings") \
            and intent != INTENT_NEXT_SURGE:
        return _refusal(
            "You have no holdings yet. Add transactions or import a CAS/broker "
            "statement first, then ask again."
        )

    user_message = _build_user_message(
        intent,
        portfolio_ctx=portfolio_ctx,
        market_ctx=market_ctx,
        profile=profile,
        question=question,
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]

    try:
        raw = llm_module.call_llm(messages)
    except llm_module.LlmNotConfigured as exc:
        raise AdvisorError(str(exc), status_code=503) from exc
    except llm_module.LlmCallError as exc:
        raise AdvisorError(f"LLM error: {exc}", status_code=502) from exc

    try:
        return _parse_response(raw, intent=intent)
    except (json.JSONDecodeError, ValidationError, ValueError) as first_err:
        logger.warning("advisor first parse failed: %s", first_err)
        messages.append({"role": "assistant", "content": raw})
        messages.append({"role": "user", "content": REPAIR_USER_MESSAGE})
        try:
            raw2 = llm_module.call_llm(messages)
            return _parse_response(raw2, intent=intent)
        except llm_module.LlmCallError as exc:
            raise AdvisorError(f"LLM error: {exc}", status_code=502) from exc
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise AdvisorError(
                "Advisor produced an invalid response after retry. Try again.",
                status_code=502,
            ) from exc


__all__ = ["AdvisorError", "run_advisor", "reset_rate_limits"]
