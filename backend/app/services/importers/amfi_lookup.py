"""Resolve a mutual-fund scheme name to its AMFI ISIN + scheme code.

The MF Central CAS Summary PDF (and the manual-entry endpoint) only know a
scheme's display name. Without an ISIN or scheme code, the AMFI NAV provider
in :mod:`app.services.prices.persist` has nothing to match against, so the
holding's price never gets refreshed.

This module downloads the AMFI ``NAVAll.txt`` index once per process (with a
12-hour TTL), normalises every scheme name into a token-set, and exposes
:func:`find_scheme` that does a strict subset match: every token in the
user-supplied name must appear in the AMFI scheme's tokens. The match is
considered confident only when **exactly one** AMFI scheme satisfies the
subset; ambiguous matches are returned as candidates so the caller can warn
the user instead of silently picking the wrong scheme.

Common scheme-name noise tokens (``fund``, ``plan``, ``option``, ``of``,
``the``, ``mutual``, ``scheme``, ``-``) are stripped on both sides before
matching. Distinguishing tokens like ``direct`` / ``regular`` and
``growth`` / ``idcw`` are deliberately preserved \u2014 they identify different
scheme variants.

The module is fully patchable: tests should patch :func:`_load_amfi_index`
to return a hand-built list rather than hitting the network.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable

import httpx

log = logging.getLogger(__name__)

AMFI_NAV_URL = "https://www.amfiindia.com/spages/NAVAll.txt"
_TTL_SECONDS = 12 * 60 * 60  # 12h \u2014 NAVAll is published once a day

# Tokens that don't help disambiguate; stripped from both sides before matching.
_NOISE_TOKENS = frozenset(
    {
        "fund",
        "scheme",
        "plan",
        "option",
        "the",
        "of",
        "mutual",
        "an",
        "open",
        "ended",
        "openended",
        # Punctuation residue:
        "",
    }
)
# Splits any non-alnum run into a separator (preserves alnum tokens).
_TOKEN_RE = re.compile(r"[^A-Za-z0-9]+")
# "(formerly XYZ Fund)" / "(Erstwhile ...)" — old names, never disambiguating.
_PAREN_RE = re.compile(r"\([^)]*\)")
# "Mid Cap" / "Mid-Cap" / "Midcap" → one token, so spelling variants match.
_CAP_RE = re.compile(r"\b(mid|small|large|multi|flexi|micro|mega)[\s-]*cap\b")
_SYNONYMS = {"cumulative": "growth", "dividend": "idcw"}
# Variant words a candidate may carry beyond the input name. Any *other*
# extra token (e.g. "large", "and") means a different scheme, so no match.
_PLAN_OPTION_TOKENS = frozenset(
    {"direct", "regular", "growth", "idcw", "payout", "reinvestment", "reinvest", "bonus"}
)


@dataclass(frozen=True)
class AmfiScheme:
    code: str  # numeric scheme code, used as ``Asset.ticker``
    isin: str | None
    name: str  # original scheme name as published by AMFI
    tokens: frozenset[str]  # normalised token set, lower-case
    nav: Decimal | None = None  # latest published NAV (tie-breaker, see find_scheme)


@dataclass(frozen=True)
class SchemeMatch:
    """Result of :func:`find_scheme`.

    Exactly one of ``scheme`` or ``candidates`` is meaningful:
    - ``scheme`` set + ``candidates`` empty: confident single match.
    - ``scheme`` ``None`` + ``candidates`` non-empty: ambiguous \u2014 N matches.
    - both empty: no candidate found at all.
    """

    scheme: AmfiScheme | None
    candidates: tuple[AmfiScheme, ...] = ()

    @property
    def matched(self) -> bool:
        return self.scheme is not None


# --- Index management ----------------------------------------------------

_INDEX: list[AmfiScheme] | None = None
_INDEX_AT: float = 0.0
_LOCK = threading.Lock()


def _tokenise(name: str) -> frozenset[str]:
    text = _CAP_RE.sub(r"\1cap", _PAREN_RE.sub(" ", name.lower()))
    parts = (_SYNONYMS.get(p, p) for p in _TOKEN_RE.split(text))
    return frozenset(p for p in parts if p and p not in _NOISE_TOKENS)


def _parse_navall(text: str) -> list[AmfiScheme]:
    """Parse AMFI's pipe-delimited NAVAll dump into ``AmfiScheme`` records.

    Robust to header / blank / category lines: anything whose first column
    isn't an all-digit scheme code is skipped.
    """
    schemes: list[AmfiScheme] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or ";" not in line:
            continue
        parts = line.split(";")
        if len(parts) < 4:
            continue
        code = parts[0].strip()
        if not code.isdigit():
            continue
        isin_growth = parts[1].strip()
        isin_reinv = parts[2].strip() if len(parts) > 2 else ""
        name = parts[3].strip()
        if not name:
            continue
        # Newer NAVAll files carry plan / option in their own columns
        # (code;isin;isin;name;plan;option;nav;date). Fold them into the name
        # so "Direct" / "Growth" tokens stay matchable.
        if len(parts) >= 8:
            extra = [p.strip() for p in parts[4:6] if p.strip() and p.strip() != "-"]
            if extra:
                name = " - ".join([name, *extra])
        # AMFI writes "-" for a missing ISIN.
        isin = next((i for i in (isin_growth, isin_reinv) if i not in ("", "-")), None)
        nav_col = 6 if len(parts) >= 8 else 4
        try:
            nav = Decimal(parts[nav_col].strip()) if len(parts) > nav_col else None
        except InvalidOperation:
            nav = None
        schemes.append(
            AmfiScheme(code=code, isin=isin, name=name, tokens=_tokenise(name), nav=nav)
        )
    return schemes


def _load_amfi_index(timeout: float = 30.0) -> list[AmfiScheme]:
    """Fetch + parse NAVAll.txt synchronously.

    Isolated so tests can monkeypatch this function and skip the network.
    Raises :class:`httpx.HTTPError` on transport failure (the caller is
    responsible for treating that as a soft failure).
    """
    resp = httpx.get(AMFI_NAV_URL, timeout=timeout, follow_redirects=True)
    resp.raise_for_status()
    return _parse_navall(resp.text)


def _get_index() -> list[AmfiScheme]:
    """Return the cached index, refreshing if absent or stale.

    On a network or parse failure we keep returning the empty list (rather
    than raising) so an MF Central import still succeeds \u2014 just without the
    auto-link. The user can re-run later when AMFI is reachable.
    """
    global _INDEX, _INDEX_AT
    now = time.time()
    if _INDEX is not None and (now - _INDEX_AT) < _TTL_SECONDS:
        return _INDEX
    with _LOCK:
        # Re-check inside the lock in case another thread just refreshed.
        if _INDEX is not None and (time.time() - _INDEX_AT) < _TTL_SECONDS:
            return _INDEX
        try:
            _INDEX = _load_amfi_index()
            _INDEX_AT = time.time()
            log.info("amfi_lookup: loaded %d schemes from AMFI", len(_INDEX))
        except Exception as exc:  # noqa: BLE001
            log.warning("amfi_lookup: NAVAll fetch failed: %s", exc)
            _INDEX = _INDEX or []
        return _INDEX


def reset_cache() -> None:
    """Test hook: clear the in-memory index so the next call re-loads."""
    global _INDEX, _INDEX_AT
    with _LOCK:
        _INDEX = None
        _INDEX_AT = 0.0


# --- Matching ------------------------------------------------------------


NAV_TOLERANCE = Decimal("0.03")  # 3%: covers a few days of NAV drift


def _match_by_nav(
    needle: frozenset[str], pool: list[AmfiScheme], nav_hint: Decimal
) -> AmfiScheme | None:
    """Pick the one scheme with the same base name whose NAV is near ``nav_hint``.

    ~40% of NAVAll rows leave plan / option blank, so e.g. all four
    "Motilal Oswal Midcap Fund" variants share one name. Their NAVs differ a
    lot, so a NAV from the statement (current value ÷ units) singles one out.
    """
    core = needle - _PLAN_OPTION_TOKENS
    near = [
        s
        for s in pool
        if s.nav
        and s.tokens - _PLAN_OPTION_TOKENS == core
        and abs(s.nav - nav_hint) <= s.nav * NAV_TOLERANCE
    ]
    return near[0] if len(near) == 1 else None


def find_scheme(
    name: str,
    *,
    schemes: Iterable[AmfiScheme] | None = None,
    nav_hint: Decimal | None = None,
) -> SchemeMatch:
    """Return the best AMFI match for ``name``.

    Strategy: subset filter (every input token must appear in the scheme's
    tokens, and the scheme may only add plan/option words), then prefer the
    candidate with the *smallest* token superset (most-specific match).

    Remaining ties are broken the way RTA statements name schemes: a name
    without "Direct" is the Regular plan, and one without "IDCW" / "Dividend"
    is the Growth option. If that still doesn't give one scheme and the caller
    knows a recent NAV (``nav_hint``), the scheme whose latest NAV is within
    3% wins. Anything still tied is returned as ambiguous.
    """
    needle = _tokenise(name)
    if not needle:
        return SchemeMatch(scheme=None)

    pool = list(schemes) if schemes is not None else _get_index()
    if not pool:
        return SchemeMatch(scheme=None)

    # All schemes whose tokens are a SUPERSET of the needle's tokens.
    matches = [
        s
        for s in pool
        if needle.issubset(s.tokens) and (s.tokens - needle) <= _PLAN_OPTION_TOKENS
    ]
    if not matches:
        by_nav = _match_by_nav(needle, pool, nav_hint) if nav_hint else None
        return SchemeMatch(scheme=by_nav)

    # Prefer the most-specific match (fewest extra tokens beyond the needle).
    matches.sort(key=lambda s: (len(s.tokens) - len(needle), s.name))
    best_extra = len(matches[0].tokens) - len(needle)
    finalists = [s for s in matches if (len(s.tokens) - len(needle)) == best_extra]

    for absent, default in ((("direct", "regular"), "regular"), (("growth", "idcw"), "growth")):
        if len(finalists) > 1 and not needle & set(absent):
            preferred = [s for s in finalists if default in s.tokens]
            if preferred:
                finalists = preferred

    if len(finalists) == 1:
        return SchemeMatch(scheme=finalists[0])
    by_nav = _match_by_nav(needle, pool, nav_hint) if nav_hint else None
    if by_nav is not None:
        return SchemeMatch(scheme=by_nav)
    return SchemeMatch(scheme=None, candidates=tuple(finalists[:5]))


__all__ = [
    "AmfiScheme",
    "SchemeMatch",
    "find_scheme",
    "reset_cache",
    "_load_amfi_index",
    "_parse_navall",
    "_tokenise",
]
