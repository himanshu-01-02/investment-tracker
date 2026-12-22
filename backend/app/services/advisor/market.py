"""Fetch fresh market news for MARKET_CONTEXT.

Currently supports Tavily (https://tavily.com) via a single HTTP call. Any
other OpenAI/RSS/newsapi provider can be added by returning the same
:class:`MarketContext` dict shape.

The endpoint is intentionally best-effort: on any HTTP error, timeout, or
missing API key we return an empty context. The LLM prompt is instructed to
refuse market-outlook intents when the context is empty or stale, so the
degraded path is safe.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _empty_context(reason: str) -> dict[str, Any]:
    return {
        "fetched_at": datetime.now(UTC).isoformat(),
        "provider": "none",
        "reason": reason,
        "indices": [],
        "headlines": [],
    }


def fetch_market_context(sectors: list[str] | None = None) -> dict[str, Any]:
    """Return a MARKET_CONTEXT dict for the LLM. Empty when disabled/failed."""
    settings = get_settings()
    provider = (settings.advisor_news_provider or "").lower()
    api_key = settings.advisor_news_api_key
    if not api_key or provider == "none":
        return _empty_context("news_provider_disabled")

    if provider == "tavily":
        return _fetch_tavily(api_key, sectors or [], settings.advisor_news_max_results,
                             settings.advisor_llm_timeout_seconds)

    return _empty_context(f"unknown_provider:{provider}")


def _tavily_query(sectors: list[str]) -> str:
    base = "Indian stock market movers today Nifty Sensex sectoral indices"
    if not sectors:
        return base
    # Sector labels we emit are broad ("Indian equities (broad)"). Strip
    # parenthetical suffixes to keep the query readable.
    trimmed = [s.split(" (")[0] for s in sectors[:5]]
    return f"{base} sectors: {', '.join(trimmed)}"


def _fetch_tavily(
    api_key: str, sectors: list[str], max_results: int, timeout: float
) -> dict[str, Any]:
    payload = {
        "api_key": api_key,
        "query": _tavily_query(sectors),
        "search_depth": "basic",
        "topic": "news",
        "days": 2,
        "max_results": max_results,
        "include_answer": True,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.post("https://api.tavily.com/search", json=payload)
            r.raise_for_status()
            data = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("tavily fetch failed: %s", exc)
        return _empty_context(f"provider_error:{type(exc).__name__}")

    headlines: list[dict[str, Any]] = []
    for row in data.get("results", []) or []:
        headlines.append(
            {
                "title": row.get("title") or "",
                "url": row.get("url") or "",
                "source": row.get("source") or "",
                "published_at": row.get("published_date") or "",
                "summary": (row.get("content") or "")[:400],
            }
        )

    return {
        "fetched_at": datetime.now(UTC).isoformat(),
        "provider": "tavily",
        "answer": data.get("answer") or "",
        # Indices left empty for now (no free feed) -- LLM must NOT invent them.
        "indices": [],
        "headlines": headlines,
    }


def _parse_published(value: Any) -> datetime | None:
    """Parse a headline date. Tavily sends RFC 2822 (``Mon, 15 Jan 2024 ...``);
    ISO 8601 is accepted too. Returns an aware UTC datetime, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_market_context_usable(ctx: dict[str, Any], max_age_hours: int) -> bool:
    """True when at least one headline was *published* within max_age_hours.

    Headlines that are older, or have no parseable publish date, are dropped
    from ``ctx["headlines"]`` in place, so the LLM only ever sees fresh news.
    (``fetched_at`` is when we called the provider, which says nothing about
    how old the news itself is.)
    """
    now = datetime.now(UTC)
    fresh = []
    for h in ctx.get("headlines") or []:
        published = _parse_published(h.get("published_at"))
        if published is not None and (now - published).total_seconds() <= max_age_hours * 3600:
            fresh.append(h)
    ctx["headlines"] = fresh
    return bool(fresh)


__all__ = ["fetch_market_context", "is_market_context_usable"]
