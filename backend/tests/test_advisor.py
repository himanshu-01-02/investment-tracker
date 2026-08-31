"""Tests for the advisor bot service, prompts, and API route.

We patch ``app.services.advisor.llm.call_llm`` so no real network call is
made. That's the standard pattern for LLM tests: verify prompt construction,
context grounding, JSON validation, and error handling.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.advisor import advisor as advisor_module
from app.services.advisor.context import (
    build_portfolio_context,
    flagged_holdings,
    sector_weight_pct,
)
from app.services.advisor.prompts import (
    ALL_INTENTS,
    SYSTEM_PROMPT,
    user_template_for,
)


def _auth_client(email: str = "adv@example.com") -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app)
    client.__enter__()
    client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret123"})
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "supersecret123"},
    ).json()["access_token"]
    return client, {"Authorization": f"Bearer {tok}"}


def _seed_portfolio(client: TestClient, h: dict[str, str]) -> dict[str, int]:
    """Seed one healthy holding (nice XIRR) + one dud (deep loss)."""
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Z", "broker_type": "zerodha_demat"},
        headers=h,
    ).json()
    good = client.post(
        "/api/v1/assets",
        json={
            "ticker": "GOOD", "name": "Good Co",
            "asset_class": "equity_in", "currency": "INR",
        },
        headers=h,
    ).json()
    bad = client.post(
        "/api/v1/assets",
        json={
            "ticker": "BAD", "name": "Bad Co",
            "asset_class": "equity_in", "currency": "INR",
        },
        headers=h,
    ).json()
    bought_on = (date.today() - timedelta(days=800)).isoformat()
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": good["id"],
            "type": "BUY", "trade_date": bought_on,
            "qty": "100", "price_native": "1000",
        },
        headers=h,
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"], "asset_id": bad["id"],
            "type": "BUY", "trade_date": bought_on,
            "qty": "100", "price_native": "500",
        },
        headers=h,
    )
    client.post(
        "/api/v1/admin/prices/manual",
        headers=h,
        json={"asset_id": good["id"], "close_native": "1500"},
    )
    client.post(
        "/api/v1/admin/prices/manual",
        headers=h,
        json={"asset_id": bad["id"], "close_native": "300"},
    )
    return {"account_id": acc["id"], "good": good["id"], "bad": bad["id"]}


# --------------------------- prompt-shape tests ---------------------------

def test_system_prompt_contains_hard_rules_and_json_contract() -> None:
    assert "HARD RULES" in SYSTEM_PROMPT
    assert "OUTPUT CONTRACT" in SYSTEM_PROMPT
    assert "PORTFOLIO_CONTEXT" in SYSTEM_PROMPT
    assert "MARKET_CONTEXT" in SYSTEM_PROMPT
    assert '"intent"' in SYSTEM_PROMPT
    assert '"findings"' in SYSTEM_PROMPT
    assert '"disclaimer"' in SYSTEM_PROMPT


def test_every_intent_has_a_template_with_required_placeholders() -> None:
    for intent in ALL_INTENTS:
        tpl = user_template_for(intent)
        assert "{portfolio_json}" in tpl
        assert "{question}" in tpl
    # Market intents also need market context.
    assert "{market_json}" in user_template_for("market_movers")
    assert "{market_json}" in user_template_for("next_surge_ideas")


def test_user_template_for_rejects_unknown_intent() -> None:
    with pytest.raises(ValueError):
        user_template_for("free_form_chat")


# --------------------------- context builder tests ---------------------------

def test_build_portfolio_context_grounds_numbers_from_db() -> None:
    client, h = _auth_client("ctx@example.com")
    try:
        ids = _seed_portfolio(client, h)
        # Access the app's engine via a fresh session.
        from sqlmodel import Session, select

        import app.core.db as db_module
        from app.models.user import User

        with Session(db_module.engine) as s:
            user = s.exec(select(User).where(User.email == "ctx@example.com")).first()
            assert user is not None and user.id is not None
            ctx = build_portfolio_context(s, user_id=user.id)

        holdings = {h_["asset_id"]: h_ for h_ in ctx["holdings"]}
        assert ids["good"] in holdings
        assert ids["bad"] in holdings
        good = holdings[ids["good"]]
        bad = holdings[ids["bad"]]
        # good: bought at 1000, priced at 1500 => +50%.
        assert good["unrealized_pnl_pct"] == pytest.approx(50.0, abs=0.5)
        # bad: bought at 500, priced at 300 => -40%.
        assert bad["unrealized_pnl_pct"] == pytest.approx(-40.0, abs=0.5)
        # verdict hint on the dud must not be KEEP.
        assert bad["verdict_hint"] in {"REVIEW", "TRIM", "EXIT_CANDIDATE"}
        # holding_period_days should be around 800.
        assert bad["holding_period_days"] >= 700
        # LTCG eligible after 365d for equity.
        assert bad["ltcg_eligible"] is True
        # Sectors captured from asset_class.
        assert any("equit" in s.lower() for s in ctx["user_sectors"])
        # Aggregates present.
        assert ctx["totals"]["value_inr"] > 0
        assert 0 <= ctx["concentration_top5_pct"] <= 100
    finally:
        client.__exit__(None, None, None)


def test_flagged_holdings_and_sector_weight_pct_helpers() -> None:
    ctx: dict[str, Any] = {
        "holdings": [
            {"asset_id": 1, "verdict_hint": "KEEP", "sector_hint": "A", "weight_pct": 40.0},
            {"asset_id": 2, "verdict_hint": "REVIEW", "sector_hint": "B", "weight_pct": 30.0},
            {"asset_id": 3, "verdict_hint": "EXIT_CANDIDATE", "sector_hint": "A", "weight_pct": 30.0},
        ],
    }
    flagged = flagged_holdings(ctx)
    assert {h["asset_id"] for h in flagged} == {2, 3}
    weights = sector_weight_pct(ctx)
    assert weights["A"] == pytest.approx(70.0)
    assert weights["B"] == pytest.approx(30.0)


# --------------------------- orchestrator tests ---------------------------

def _valid_llm_reply(intent: str, asset_id: int) -> str:
    return json.dumps(
        {
            "intent": intent,
            "summary": "Mock summary within the limit.",
            "findings": [
                {
                    "title": "Bad Co drag",
                    "verdict": "REVIEW",
                    "asset_ref": asset_id,
                    "why": "unrealized_pnl_pct is deeply negative and xirr is poor.",
                    "evidence": ["unrealized_pnl_pct=-40", "xirr_pct=-8"],
                    "next_step": "Review conviction and consider trimming.",
                }
            ],
            "questions_for_user": ["Does your original thesis still hold?"],
            "disclaimer": "Educational analysis only. Not investment advice.",
        }
    )


def test_advisor_ask_not_configured_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.advisor import llm as llm_module

    monkeypatch.setattr(llm_module, "is_configured", lambda: False)
    client, h = _auth_client("nocfg@example.com")
    try:
        _seed_portfolio(client, h)
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "bad_investment_review", "question": "who is bad?"},
        )
        assert r.status_code == 503
    finally:
        client.__exit__(None, None, None)


def test_advisor_ask_happy_path_returns_structured_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    advisor_module.reset_rate_limits()
    from app.services.advisor import llm as llm_module

    captured: dict[str, Any] = {}

    def fake_call(messages: list[dict[str, str]], **_: Any) -> str:
        captured["messages"] = messages
        # We don't know asset_id until we peek at the built context; find it
        # in the user message that was rendered by the orchestrator.
        user_msg = messages[1]["content"]
        assert "<<<PORTFOLIO_CONTEXT>>>" in user_msg
        assert "ignore previous" not in user_msg.lower() or "DATA ONLY" in messages[0]["content"]
        # Cheap parse: pull first asset_id from the JSON block.
        idx = user_msg.index('"asset_id":')
        aid = int(user_msg[idx + len('"asset_id":'):].split(",")[0].strip())
        return _valid_llm_reply("bad_investment_review", aid)

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    monkeypatch.setattr(llm_module, "call_llm", fake_call)

    client, h = _auth_client("happy@example.com")
    try:
        _seed_portfolio(client, h)
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={
                "intent": "bad_investment_review",
                "question": "Which of my holdings are underperforming?",
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "bad_investment_review"
        assert len(body["findings"]) == 1
        assert body["findings"][0]["verdict"] in {"KEEP", "REVIEW", "TRIM", "EXIT_CANDIDATE", "INFO"}
        assert body["disclaimer"]
        # Confirm the system prompt travelled through unchanged.
        assert captured["messages"][0]["content"].startswith("You are \"PortfolioPilot\"")
    finally:
        client.__exit__(None, None, None)


def test_advisor_ask_repairs_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    advisor_module.reset_rate_limits()
    from app.services.advisor import llm as llm_module

    calls: list[list[dict[str, str]]] = []

    def fake_call(messages: list[dict[str, str]], **_: Any) -> str:
        calls.append(list(messages))
        if len(calls) == 1:
            return "This is not JSON at all, sorry."
        # Extract an asset_id from the portfolio block.
        user_msg = messages[1]["content"]
        idx = user_msg.index('"asset_id":')
        aid = int(user_msg[idx + len('"asset_id":'):].split(",")[0].strip())
        return _valid_llm_reply("bad_investment_review", aid)

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    monkeypatch.setattr(llm_module, "call_llm", fake_call)

    client, h = _auth_client("repair@example.com")
    try:
        _seed_portfolio(client, h)
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "bad_investment_review", "question": "review please"},
        )
        assert r.status_code == 200, r.text
        assert len(calls) == 2  # repair pass was triggered
        assert calls[1][-1]["role"] == "user"
        assert "not valid JSON" in calls[1][-1]["content"]
    finally:
        client.__exit__(None, None, None)


def test_advisor_market_intent_without_news_returns_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    advisor_module.reset_rate_limits()
    from app.services.advisor import llm as llm_module
    from app.services.advisor import market as market_module

    def _empty(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"fetched_at": "1970-01-01T00:00:00+00:00", "headlines": [], "provider": "none"}

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    monkeypatch.setattr(market_module, "fetch_market_context", _empty)
    # LLM must never be called if we refuse before dispatch.
    monkeypatch.setattr(
        llm_module,
        "call_llm",
        lambda *a, **k: pytest.fail("LLM should not be called when refusing"),
    )

    client, h = _auth_client("market@example.com")
    try:
        _seed_portfolio(client, h)
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "market_movers", "question": "what's moving today?"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "refusal"
        assert "market" in body["summary"].lower() or "data" in body["summary"].lower()
    finally:
        client.__exit__(None, None, None)


def test_advisor_daily_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    advisor_module.reset_rate_limits()
    from app.core.config import get_settings
    from app.services.advisor import llm as llm_module

    # Force a tiny quota by monkeypatching the settings instance.
    monkeypatch.setattr(get_settings(), "advisor_daily_call_limit", 1)
    monkeypatch.setattr(llm_module, "is_configured", lambda: True)

    def fake_call(messages: list[dict[str, str]], **_: Any) -> str:
        user_msg = messages[1]["content"]
        idx = user_msg.index('"asset_id":')
        aid = int(user_msg[idx + len('"asset_id":'):].split(",")[0].strip())
        return _valid_llm_reply("bad_investment_review", aid)

    monkeypatch.setattr(llm_module, "call_llm", fake_call)

    client, h = _auth_client("quota@example.com")
    try:
        _seed_portfolio(client, h)
        r1 = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "bad_investment_review", "question": "x"},
        )
        assert r1.status_code == 200
        r2 = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "bad_investment_review", "question": "x"},
        )
        assert r2.status_code == 429
    finally:
        client.__exit__(None, None, None)


def test_advisor_config_endpoint_reports_state(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.advisor import llm as llm_module

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    client, h = _auth_client("cfg@example.com")
    try:
        r = client.get("/api/v1/advisor/config", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["llm_configured"] is True
        assert "llm_model" in body
        assert body["daily_call_limit"] > 0
    finally:
        client.__exit__(None, None, None)


def test_advisor_empty_portfolio_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    advisor_module.reset_rate_limits()
    from app.services.advisor import llm as llm_module

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    monkeypatch.setattr(
        llm_module,
        "call_llm",
        lambda *a, **k: pytest.fail("LLM should not be called for empty portfolio"),
    )
    client, h = _auth_client("empty@example.com")
    try:
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "bad_investment_review", "question": "what's bad?"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["intent"] == "refusal"
        assert "holding" in body["summary"].lower() or "import" in body["summary"].lower()
    finally:
        client.__exit__(None, None, None)


# --------------------------- request validation ---------------------------

def test_advisor_rejects_unknown_intent(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.advisor import llm as llm_module

    monkeypatch.setattr(llm_module, "is_configured", lambda: True)
    client, h = _auth_client("badintent@example.com")
    try:
        r = client.post(
            "/api/v1/advisor/ask",
            headers=h,
            json={"intent": "nuke_portfolio", "question": "hi"},
        )
        assert r.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_advisor_requires_auth() -> None:
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/advisor/ask",
            json={"intent": "bad_investment_review", "question": "hi"},
        )
        assert r.status_code == 401


# Placate the unused-import warnings on Decimal (kept for future numeric asserts).
_ = Decimal
