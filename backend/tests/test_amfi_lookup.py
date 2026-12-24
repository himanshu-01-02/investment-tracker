"""Unit tests for the AMFI scheme name resolver.

We never hit the network: the conftest autouse fixture stubs
``_load_amfi_index`` to return an empty list, and individual tests that
need real matching install their own monkeypatch.
"""

from __future__ import annotations

from decimal import Decimal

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


def test_find_scheme_defaults_to_regular_plan_when_direct_not_named() -> None:
    # RTA statements always say "Direct" for direct plans, so a name without
    # Direct/Regular is the Regular plan rather than an ambiguous match.
    match = find_scheme("ICICI Prudential Business Cycle Fund Growth")
    assert match.scheme is not None
    assert match.scheme.code == "120587"


def test_find_scheme_returns_candidates_when_truly_ambiguous() -> None:
    pool = [
        AmfiScheme(code="1", isin="X1", name="Acme Fund", tokens=_tokenise("Acme Fund")),
        AmfiScheme(code="2", isin="X2", name="Acme Fund", tokens=_tokenise("Acme Fund")),
    ]
    match = find_scheme("Acme Fund", schemes=pool)
    assert match.scheme is None
    assert {c.code for c in match.candidates} == {"1", "2"}


def test_find_scheme_rejects_candidates_with_extra_name_words() -> None:
    # "Midcap" must not resolve to "Large and Midcap" just because it is a
    # superset; only plan/option words may be added.
    pool = [
        AmfiScheme(
            code="9",
            isin="INF247L01965",
            name="Motilal Oswal Large and Midcap Fund - Regular Plan - Growth",
            tokens=_tokenise("Motilal Oswal Large and Midcap Fund - Regular Plan - Growth"),
        )
    ]
    assert find_scheme("Motilal Oswal Midcap Fund - Regular Plan Growth", schemes=pool).scheme is None


def test_find_scheme_normalises_formerly_and_cap_spelling() -> None:
    pool = [
        AmfiScheme(
            code="7",
            isin="INF200K01T51",
            name="SBI Small Cap Fund - Direct Plan - Growth",
            tokens=_tokenise("SBI Small Cap Fund - Direct Plan - Growth"),
        )
    ]
    match = find_scheme(
        "SBI Smallcap Fund Direct Growth (formerly SBI Small & Midcap Fund)", schemes=pool
    )
    assert match.scheme is not None and match.scheme.code == "7"


def test_find_scheme_uses_nav_hint_for_unlabelled_variants() -> None:
    # AMFI leaves plan/option blank for some schemes: four identical names.
    pool = [
        AmfiScheme(code=c, isin=f"I{c}", name="Motilal Oswal Midcap Fund",
                   tokens=_tokenise("Motilal Oswal Midcap Fund"), nav=Decimal(nav))
        for c, nav in (("39", "104.94"), ("40", "47.42"), ("42", "121.55"), ("44", "49.58"))
    ]
    name = "Motilal Oswal Midcap Fund - Regular Plan Growth"
    assert find_scheme(name, schemes=pool).scheme is None  # no hint \u2192 can't tell
    match = find_scheme(name, schemes=pool, nav_hint=Decimal("103.10"))
    assert match.scheme is not None and match.scheme.code == "39"
    # 47.42 vs 49.58 are within 3% of 48.5 both \u2192 still ambiguous, not a guess.
    assert find_scheme(name, schemes=pool, nav_hint=Decimal("48.5")).scheme is None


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


def test_parse_navall_folds_plan_and_option_columns_into_name() -> None:
    raw = (
        "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;"
        "Plan;Option;Net Asset Value;Date\n"
        "118989;INF179K01XQ0;-;HDFC Mid Cap Fund;Direct Plan;Growth Option;233.24;23-Dec-2026\n"
        "105758;INF179K01CR2;-;HDFC Mid Cap Fund;Regular Plan;Growth Option;209.98;23-Dec-2026\n"
    )
    schemes = _parse_navall(raw)
    assert [s.name for s in schemes] == [
        "HDFC Mid Cap Fund - Direct Plan - Growth Option",
        "HDFC Mid Cap Fund - Regular Plan - Growth Option",
    ]
    match = find_scheme("HDFC Mid Cap Fund - Direct Plan - Growth Option", schemes=schemes)
    assert match.scheme is not None and match.scheme.isin == "INF179K01XQ0"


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
