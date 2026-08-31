"""Unit tests for the AMFI scheme name resolver.

We never hit the network: the conftest autouse fixture stubs
``_load_amfi_index`` to return an empty list, and individual tests that
need real matching install their own monkeypatch.
"""

from __future__ import annotations

import pytest

from app.services.importers import amfi_lookup
from app.services.importers.amfi_lookup import (
    AmfiScheme,
    _parse_navall,
    _tokenise,
    find_scheme,
)


# Hand-curated mini index covering the real schemes from the user's PDF
# plus a handful of distractors to exercise specificity / ambiguity logic.
_FIXTURE = [
    AmfiScheme(
        code="120586",
        isin="INF109K01YS5",
        name="ICICI Prudential Business Cycle Fund - Direct Plan - Growth",
        tokens=_tokenise(
            "ICICI Prudential Business Cycle Fund - Direct Plan - Growth"
        ),
    ),
    AmfiScheme(
        code="120587",
        isin="INF109K01YT3",
        name="ICICI Prudential Business Cycle Fund - Regular Plan - Growth",
        tokens=_tokenise(
            "ICICI Prudential Business Cycle Fund - Regular Plan - Growth"
        ),
    ),
    AmfiScheme(
        code="125354",
        isin="INF247L01023",
        name="Motilal Oswal Midcap Fund - Regular Plan - Growth",
        tokens=_tokenise("Motilal Oswal Midcap Fund - Regular Plan - Growth"),
    ),
    AmfiScheme(
        code="148727",
        isin="INF204KB14I2",
        name="NIPPON INDIA MULTI CAP FUND - GROWTH PLAN GROWTH OPTION",
        tokens=_tokenise(
            "NIPPON INDIA MULTI CAP FUND - GROWTH PLAN GROWTH OPTION"
        ),
    ),
    AmfiScheme(
        code="120828",
        isin="INF966L01853",
        name="quant Flexi Cap Fund - Regular Plan - Growth",
        tokens=_tokenise("quant Flexi Cap Fund - Regular Plan - Growth"),
    ),
    AmfiScheme(
        code="118565",
        isin="INF200K01QV4",
        name="SBI SMALL CAP FUND - DIRECT PLAN - GROWTH",
        tokens=_tokenise("SBI SMALL CAP FUND - DIRECT PLAN - GROWTH"),
    ),
]


@pytest.fixture(autouse=True)
def _patch_index(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        amfi_lookup, "_load_amfi_index", lambda *a, **kw: list(_FIXTURE)
    )
    amfi_lookup.reset_cache()


def test_tokenise_strips_noise_and_punctuation() -> None:
    tokens = _tokenise("SBI SMALL CAP FUND - DIRECT PLAN - GROWTH")
    # "fund", "plan" are dropped; "direct" and "growth" preserved.
    assert "fund" not in tokens
    assert "plan" not in tokens
    assert "direct" in tokens
    assert "growth" in tokens
    assert "sbi" in tokens


def test_find_scheme_exact_match_for_unique_name() -> None:
    match = find_scheme("Motilal Oswal Midcap Fund - Regular Plan - Growth")
    assert match.matched
    assert match.scheme is not None
    assert match.scheme.code == "125354"
    assert match.scheme.isin == "INF247L01023"


def test_find_scheme_disambiguates_via_direct_keyword() -> None:
    # Even with extra wording, the "direct" token narrows to one row.
    match = find_scheme("SBI Small Cap Fund Direct Plan Growth")
    assert match.matched
    assert match.scheme is not None
    assert match.scheme.code == "118565"


def test_find_scheme_returns_candidates_when_ambiguous() -> None:
    # PDF row lacks Direct/Regular distinction \u2192 two ICICI variants tie.
    match = find_scheme("ICICI Prudential Business Cycle Fund Growth")
    assert not match.matched
    assert match.scheme is None
    cand_codes = {c.code for c in match.candidates}
    assert cand_codes == {"120586", "120587"}


def test_find_scheme_returns_no_match_for_unknown_scheme() -> None:
    match = find_scheme("Acme Galactic Equity Fund Growth")
    assert not match.matched
    assert match.scheme is None
    assert match.candidates == ()


def test_find_scheme_handles_quirky_casing_and_repeated_growth() -> None:
    # Real PDF emits "NIPPON INDIA MULTI CAP FUND - GROWTH PLAN GROWTH OPTION"
    # and brand "quant" lowercased. Both should still match cleanly.
    nippon = find_scheme("NIPPON INDIA MULTI CAP FUND - GROWTH PLAN GROWTH OPTION")
    assert nippon.matched and nippon.scheme is not None
    assert nippon.scheme.code == "148727"

    quant = find_scheme("quant Flexi Cap Fund - Regular Plan - Growth")
    assert quant.matched and quant.scheme is not None
    assert quant.scheme.code == "120828"


def test_parse_navall_skips_headers_and_blank_lines() -> None:
    raw = (
        "Open Ended Schemes(Equity)\n"
        "\n"
        "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date\n"
        "120586;INF109K01YS5;-;ICICI Prudential Business Cycle Fund - Direct Plan - Growth;25.4321;15-Jun-2026\n"
        "garbage line without semicolons\n"
        "999;;;;;\n"  # blank scheme name \u2192 dropped
    )
    schemes = _parse_navall(raw)
    assert len(schemes) == 1
    assert schemes[0].code == "120586"
    assert schemes[0].isin == "INF109K01YS5"


def test_find_scheme_with_explicit_pool_skips_index_load() -> None:
    # Passing schemes= bypasses the cached index entirely \u2014 useful for
    # callers that already loaded a custom set.
    pool = [_FIXTURE[0]]
    match = find_scheme(
        "ICICI Prudential Business Cycle Fund - Direct Plan - Growth",
        schemes=pool,
    )
    assert match.matched
    assert match.scheme is not None
    assert match.scheme.code == "120586"
