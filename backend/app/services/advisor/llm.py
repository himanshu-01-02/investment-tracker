"""Thin, provider-agnostic wrapper around chat-completion LLMs.

Supports any OpenAI-compatible endpoint (OpenAI, Groq, Together, DeepSeek,
Ollama, LM Studio, ...). The concrete provider is selected via
``advisor_llm_provider`` in settings; ``openai-compatible`` uses the same code
path with a custom ``base_url``.

The ``openai`` package is imported lazily so the app still boots when the
optional dependency is not installed -- ``call_llm`` then raises
:class:`LlmNotConfigured` which the API layer converts to HTTP 503.
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class LlmNotConfigured(RuntimeError):
    """Raised when the LLM cannot be called (missing key or SDK)."""


class LlmCallError(RuntimeError):
    """Raised when the provider returns an error we cannot recover from."""


def is_configured() -> bool:
    settings = get_settings()
    return bool(settings.advisor_llm_api_key)


def call_llm(
    messages: list[dict[str, str]],
    *,
    response_format_json: bool = True,
) -> str:
    """Send ``messages`` to the configured LLM and return the raw text reply.

    Parameters
    ----------
    messages:
        A list of ``{"role": ..., "content": ...}`` dicts in OpenAI Chat
        Completions shape.
    response_format_json:
        When True, ask the model to guarantee JSON output. Providers that do
        not support this flag silently ignore it -- we still validate JSON in
        Python afterwards.
    """
    settings = get_settings()
    if not settings.advisor_llm_api_key:
        raise LlmNotConfigured(
            "Advisor LLM not configured. Set ADVISOR_LLM_API_KEY."
        )

    try:
        from openai import OpenAI  # type: ignore
    except ImportError as exc:  # pragma: no cover -- environment-specific
        raise LlmNotConfigured(
            "The `openai` package is not installed. Run `pip install openai`."
        ) from exc

    client = OpenAI(
        api_key=settings.advisor_llm_api_key,
        base_url=settings.advisor_llm_base_url or None,
        timeout=settings.advisor_llm_timeout_seconds,
    )

    kwargs: dict[str, Any] = {
        "model": settings.advisor_llm_model,
        "messages": messages,
        "temperature": settings.advisor_llm_temperature,
        "max_tokens": settings.advisor_llm_max_tokens,
    }
    if response_format_json:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        resp = client.chat.completions.create(**kwargs)
    except Exception as exc:  # noqa: BLE001 -- provider SDK raises many types
        logger.exception("LLM call failed")
        raise LlmCallError(str(exc)) from exc

    choice = resp.choices[0] if resp.choices else None
    if choice is None or choice.message is None or choice.message.content is None:
        raise LlmCallError("LLM returned no content")
    return choice.message.content


__all__ = ["LlmCallError", "LlmNotConfigured", "call_llm", "is_configured"]
