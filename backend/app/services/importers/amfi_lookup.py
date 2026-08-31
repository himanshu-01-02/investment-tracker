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


@dataclass(frozen=True)
class AmfiScheme:
    code: str  # numeric scheme code, used as ``Asset.ticker``
    isin: str | None
    name: str  # original scheme name as published by AMFI
    tokens: frozenset[str]  # normalised token set, lower-case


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
    parts = _TOKEN_RE.split(name.lower())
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
        isin = isin_growth or isin_reinv or None
        schemes.append(
            AmfiScheme(code=code, isin=isin, name=name, tokens=_tokenise(name))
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


def find_scheme(name: str, *, schemes: Iterable[AmfiScheme] | None = None) -> SchemeMatch:
    """Return the best AMFI match for ``name``.

    Strategy: subset filter (every input token must appear in the scheme's
    tokens), then prefer the candidate with the *smallest* token superset
    (most-specific match). Ties produce an ambiguous result.
    """
    needle = _tokenise(name)
    if not needle:
        return SchemeMatch(scheme=None)

    pool = list(schemes) if schemes is not None else _get_index()
    if not pool:
        return SchemeMatch(scheme=None)

    # All schemes whose tokens are a SUPERSET of the needle's tokens.
    matches = [s for s in pool if needle.issubset(s.tokens)]
    if not matches:
        return SchemeMatch(scheme=None)

    # Prefer the most-specific match (fewest extra tokens beyond the needle).
    matches.sort(key=lambda s: (len(s.tokens) - len(needle), s.name))
    best_extra = len(matches[0].tokens) - len(needle)
    finalists = [s for s in matches if (len(s.tokens) - len(needle)) == best_extra]

    if len(finalists) == 1:
        return SchemeMatch(scheme=finalists[0])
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
