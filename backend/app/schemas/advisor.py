"""Pydantic schemas for the advisor bot endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal[
    "bad_investment_review",
    "allocation_advice",
    "market_movers",
    "next_surge_ideas",
    "refusal",
]

Verdict = Literal["KEEP", "REVIEW", "TRIM", "EXIT_CANDIDATE", "INFO"]

RiskTolerance = Literal["low", "moderate", "high"]


class AdvisorFinding(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    verdict: Verdict
    asset_ref: int | None = None
    why: str = Field(min_length=1, max_length=1500)
    evidence: list[str] = Field(default_factory=list)
    next_step: str = Field(default="", max_length=500)


class AdvisorResponse(BaseModel):
    intent: Intent
    summary: str = Field(min_length=1, max_length=1000)
    findings: list[AdvisorFinding] = Field(default_factory=list)
    questions_for_user: list[str] = Field(default_factory=list)
    disclaimer: str = Field(min_length=1, max_length=500)


class UserProfile(BaseModel):
    age: int | None = Field(default=None, ge=18, le=100)
    investment_horizon_years: int | None = Field(default=None, ge=1, le=50)
    risk_tolerance: RiskTolerance | None = None
    monthly_sip_capacity_inr: int | None = Field(default=None, ge=0)


class AdvisorAskRequest(BaseModel):
    intent: Literal[
        "bad_investment_review",
        "allocation_advice",
        "market_movers",
        "next_surge_ideas",
    ]
    question: str = Field(min_length=1, max_length=2000)
    profile: UserProfile | None = None


class AdvisorConfigResponse(BaseModel):
    llm_configured: bool
    news_configured: bool
    llm_model: str
    daily_call_limit: int
