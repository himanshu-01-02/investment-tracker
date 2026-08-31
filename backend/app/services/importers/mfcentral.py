"""MF Central Consolidated Account Summary (CAS) Summary importer.

Unlike the full Detailed CAS (handled by ``cas.py`` via the ``casparser``
library), the MF Central **Summary** export is a *holdings snapshot* with
no transaction history — one row per (folio, scheme) showing units,
invested cost and current NAV. Layout from the user's sample::

    Folio No | Scheme Details | Invested Value (INR) | Balance Units |
    NAV Date | NAV | Market Value (INR) | Gain/Loss (Absolute)

We only ingest the **SoA Holdings** section (Demat Holdings are skipped —
those flow in via the depository CAS importer instead).

Idempotency / re-imports
------------------------
The route layer ``/imports/mfcentral`` calls
``revert_prior_mfcentral_imports()`` before committing, so the latest
snapshot always replaces older ones. The synthetic transactions written by
this importer therefore live and die with each PDF upload — never stacked.

Each scheme row becomes one synthetic ``BUY`` transaction recording the
current units at the average purchase cost. This preserves the cost basis
shown in the statement while letting the analytics engine reuse the same
asset/account/transaction model as everything else.
"""

from __future__ import annotations

import io
import logging
import re
from datetime import date as _date
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.models.enums import AssetClass, BrokerType, Currency, TransactionType
from app.services.importers import (
    ParseError,
    ParsedAccount,
    ParsedAsset,
    ParsedStatement,
    ParsedTransaction,
)

log = logging.getLogger(__name__)

SOURCE = "mfcentral_summary_pdf"

# Header markers that bracket the SoA Holdings table.
_SOA_MARKER = re.compile(r"SoA\s*Holdings", re.IGNORECASE)
_DEMAT_MARKER = re.compile(r"Demat\s*Holdings", re.IGNORECASE)
_AS_ON_DATE = re.compile(
    r"As\s*on\s*Date[:\s]+(\d{1,2}[-/][A-Za-z]{3}[-/]\d{4})",
    re.IGNORECASE,
)

# pdfplumber's text extraction interleaves the visual columns into a TWO-line
# block per holding row (sometimes preceded by additional scheme-continuation
# lines when the scheme name wraps in the original table cell):
#
#   <scheme name...> <invested> <market> <gain_abs>
#   (<gain_pct>%)    <folio>    <units>  <nav_date>  <nav>
#
# Negative gains use accounting parentheses: "(1,894.23)".
# The anchor we lock onto is the second line (the percent line) — it is
# unambiguous enough to never collide with header / footer rows.

_AMOUNTS_TAIL_RE = re.compile(
    r"^(?P<prefix>.*?)\s*"
    r"(?P<invested>[\d,]+\.\d{2})\s+"
    r"(?P<market>[\d,]+\.\d{2})\s+"
    r"(?P<gain>\(?-?[\d,]+\.\d{2}\)?)\s*$"
)

_PCT_LINE_RE = re.compile(
    r"^\s*\(\s*[+\-]?\d+(?:\.\d+)?\s*%\s*\)\s+"
    r"(?P<folio>\d{6,15}(?:/\d{1,3})?)\s+"
    r"(?P<units>[\d,]+\.\d+)\s+"
    r"(?P<navdate>\d{1,2}-[A-Za-z]{3}-\d{4})\s+"
    r"(?P<nav>[\d,]+\.\d+)\s*$"
)


def _parse_indian_number(token: str) -> Decimal:
    """Parse '2,37,697.37' or '(1,894.23)' (negative) into a Decimal."""
    s = token.strip()
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1]
    s = s.replace(",", "").replace("\u00a0", "").strip()
    try:
        value = Decimal(s)
    except InvalidOperation as exc:
        raise ParseError(f"Bad numeric token: {token!r}") from exc
    return -value if negative else value


def _parse_date(token: str) -> _date:
    s = token.strip().replace("/", "-")
    for fmt in ("%d-%b-%Y", "%d-%B-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"Unrecognised date: {token!r}")


def _classify_scheme_name(name: str) -> AssetClass:
    """Name-based fallback classification (Summary PDF lacks a scheme-type column)."""
    n = name.upper()
    if any(k in n for k in ("LIQUID", "DEBT", "BOND", "INCOME", "GILT", "OVERNIGHT")):
        return AssetClass.MF_DEBT
    if any(k in n for k in ("HYBRID", "BALANCED", "MULTI ASSET", "ASSET ALLOC")):
        return AssetClass.MF_HYBRID
    return AssetClass.MF_EQUITY


def _normalise_scheme(name: str) -> str:
    """Collapse whitespace and lowercase for stable asset/external-ref keys."""
    return " ".join(name.split()).lower()


def _extract_text_pages(content: bytes, password: str | None) -> list[str]:
    """Return per-page text. Uses pdfplumber lazily to keep startup fast."""
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(content), password=password or "")
    except Exception as exc:  # noqa: BLE001
        # pdfplumber raises PDFPasswordIncorrect (or generic) for bad/missing
        # passwords. Surface a helpful 422 rather than a 500.
        msg = str(exc).lower()
        if "password" in msg or "encrypted" in msg:
            raise ParseError(
                "PDF is password-protected or the supplied password is wrong"
            ) from exc
        raise ParseError(f"Could not open PDF: {exc}") from exc
    with pdf:
        return [p.extract_text() or "" for p in pdf.pages]


def _extract_tables(content: bytes, password: str | None) -> list[list[list[str]]]:
    """Return ALL tables on ALL pages as raw cell strings.

    The MF Central Summary PDF renders a real bordered table. ``extract_tables``
    preserves the visual column layout, which is far more reliable than
    ``extract_text``'s heuristic line reflow. Each cell is a raw string
    (possibly multi-line for wrapped scheme names).
    """
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(content), password=password or "")
    except Exception as exc:  # noqa: BLE001
        msg = str(exc).lower()
        if "password" in msg or "encrypted" in msg:
            raise ParseError(
                "PDF is password-protected or the supplied password is wrong"
            ) from exc
        raise ParseError(f"Could not open PDF: {exc}") from exc
    out: list[list[list[str]]] = []
    with pdf:
        for page in pdf.pages:
            try:
                tables = page.extract_tables() or []
            except Exception as exc:  # noqa: BLE001
                log.warning("mfcentral: extract_tables failed on a page: %s", exc)
                continue
            for tbl in tables:
                # Normalise None→"" and strip whitespace per cell.
                norm = [[(c or "").strip() for c in row] for row in tbl]
                if norm:
                    out.append(norm)
    return out


# Detect the SoA Holdings header row anywhere in a table.
_HDR_FOLIO = re.compile(r"folio", re.IGNORECASE)
_HDR_SCHEME = re.compile(r"scheme", re.IGNORECASE)
_HDR_INVESTED = re.compile(r"invested", re.IGNORECASE)
_HDR_UNITS = re.compile(r"units|balance", re.IGNORECASE)
_HDR_NAVDATE = re.compile(r"nav\s*date", re.IGNORECASE)
# The Demat header has an ISIN column — use that as a discriminator.
_HDR_ISIN = re.compile(r"isin", re.IGNORECASE)


def _identify_columns(header_row: list[str]) -> dict[str, int] | None:
    """Map header cell text to the canonical column index. Returns ``None`` if
    the header doesn't look like an MF Central SoA Holdings table.
    """
    cols: dict[str, int] = {}
    joined = " | ".join(c.lower() for c in header_row)
    if _HDR_ISIN.search(joined):
        return None  # Demat Holdings table — skip.
    for idx, cell in enumerate(header_row):
        c = cell.lower()
        if "folio" in c and "folio" not in cols:
            cols["folio"] = idx
        elif "scheme" in c and "scheme" not in cols:
            cols["scheme"] = idx
        elif "invested" in c and "invested" not in cols:
            cols["invested"] = idx
        elif ("units" in c or "balance" in c) and "units" not in cols:
            cols["units"] = idx
        elif "nav" in c and "date" in c and "navdate" not in cols:
            cols["navdate"] = idx
        elif c.strip() == "nav" and "nav" not in cols:
            cols["nav"] = idx
        elif "market" in c and "market" not in cols:
            cols["market"] = idx
        elif ("gain" in c or "loss" in c) and "gain" not in cols:
            cols["gain"] = idx
    needed = {"folio", "scheme", "invested", "units", "navdate", "nav"}
    if not needed.issubset(cols.keys()):
        return None
    return cols


def _is_total_row(row: list[str]) -> bool:
    return any(re.search(r"^\s*total\b", c, re.IGNORECASE) for c in row)


def _extract_rows_from_tables(
    tables: list[list[list[str]]],
) -> list[dict[str, str]]:
    """Walk every extracted table; pull SoA Holdings rows.

    The Summary PDF's tables have multi-row HEADERS (cells like ``Invested
    Value\\n(INR)`` or even split across two physical rows). We coalesce
    consecutive non-data rows into a single "header" until we find one that
    matches our column signature, then read data rows that follow.
    """
    rows: list[dict[str, str]] = []
    for tbl in tables:
        if not tbl:
            continue
        # Coalesce up to the first 4 leading rows in case the header wraps.
        cols: dict[str, int] | None = None
        header_end = 0
        max_hdr = min(4, len(tbl))
        for n in range(1, max_hdr + 1):
            merged = [
                "\n".join(filter(None, (tbl[r][c] for r in range(n) if c < len(tbl[r]))))
                for c in range(max(len(r) for r in tbl[:n]))
            ]
            cols = _identify_columns(merged)
            if cols is not None:
                header_end = n
                break
        if cols is None:
            continue

        for raw_row in tbl[header_end:]:
            if not raw_row or _is_total_row(raw_row):
                continue
            try:
                folio = raw_row[cols["folio"]].strip()
                scheme = raw_row[cols["scheme"]].strip()
                invested = raw_row[cols["invested"]].strip()
                units = raw_row[cols["units"]].strip()
                navdate = raw_row[cols["navdate"]].strip()
                nav = raw_row[cols["nav"]].strip()
            except IndexError:
                continue
            # Drop empty / partial / footer rows.
            if not folio or not scheme or not units:
                continue
            if not re.match(r"^\d{6,15}(?:/\d{1,3})?$", folio):
                continue
            # Multi-line scheme name → collapse newlines into spaces.
            scheme = " ".join(scheme.split())
            rows.append(
                {
                    "folio": folio,
                    "scheme": scheme,
                    "invested": invested,
                    "units": units,
                    "navdate": navdate,
                    "nav": nav,
                }
            )
    return rows


def _isolate_soa_section(full_text: str) -> str:
    """Return the SoA Holdings sub-string. Falls back to whole text if markers
    are missing.

    The MF Central Summary PDF prints the section tabs (``SoA Holdings`` and
    ``Demat Holdings``) on the SAME line in the visual layout, so the literal
    ``Demat Holdings`` token appears IMMEDIATELY after ``SoA Holdings`` even
    when the SoA tab is currently active. We therefore only treat the
    ``Demat Holdings`` marker as a real section break when it occurs after a
    blank line OR sufficiently far from the SoA marker (heuristic: at the
    start of its own line and at least 200 chars past the SoA marker).
    """
    soa_match = _SOA_MARKER.search(full_text)
    start = soa_match.end() if soa_match else 0
    end = len(full_text)
    for demat_match in _DEMAT_MARKER.finditer(full_text, pos=start):
        # Same-line tab label (Demat Holdings is the inactive tab) → ignore.
        if demat_match.start() - start < 200:
            continue
        end = demat_match.start()
        break
    return full_text[start:end]


def _extract_rows(section_text: str) -> list[dict[str, str]]:
    """Walk the SoA section line-by-line and emit one dict per holding row.

    See ``_AMOUNTS_TAIL_RE`` / ``_PCT_LINE_RE`` for the two-line block format.
    Scheme-name wraps produce additional lines BEFORE the amounts line; those
    are concatenated onto the scheme name.
    """
    rows: list[dict[str, str]] = []
    # Pending lines accumulated since the last completed row.
    pending: list[str] = []

    skip_prefixes = (
        "total",
        "demat holdings",
        "soa holdings",
        "folio no",
        "scheme details",
        "invested value",
        "market value",
        "gain/loss",
        "balance",
        "units",
        "nav date",
        "nav",
        "(inr)",
        "(absolute)",
    )

    for raw in section_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        # Drop header / totals chrome — these would otherwise pollute scheme
        # name capture for the FIRST row.
        if any(low == p or low.startswith(p + " ") or low == f"{p}." for p in skip_prefixes):
            continue

        pct_match = _PCT_LINE_RE.match(line)
        if pct_match and pending:
            # The most recent pending line is the amounts tail; everything
            # before it is wrapped scheme name.
            amounts_line = pending[-1]
            scheme_prelude = pending[:-1]
            am = _AMOUNTS_TAIL_RE.match(amounts_line)
            if am is None:
                # Anchor without a preceding amounts line — drop and resync.
                pending.clear()
                continue
            scheme_parts = [s.strip() for s in scheme_prelude] + [
                am.group("prefix").strip()
            ]
            scheme_name = " ".join(p for p in scheme_parts if p)
            if not scheme_name:
                pending.clear()
                continue
            rows.append(
                {
                    "scheme": scheme_name,
                    "invested": am.group("invested"),
                    "market": am.group("market"),
                    "gain": am.group("gain"),
                    "folio": pct_match.group("folio"),
                    "units": pct_match.group("units"),
                    "navdate": pct_match.group("navdate"),
                    "nav": pct_match.group("nav"),
                }
            )
            pending.clear()
            continue

        pending.append(line)

    return rows


def parse_mfcentral_pdf(
    content: bytes, password: str | None = None
) -> ParsedStatement:
    """Parse an MF Central CAS Summary PDF (SoA Holdings only) into a statement.

    Strategy: try ``extract_tables()`` first (preserves column structure),
    fall back to text-based extraction, and on total failure emit a
    diagnostic snippet so the user can paste it into manual entry.
    """
    if not content:
        raise ParseError("Empty file")

    # Try the structured-table strategy first — it's far more reliable.
    tables = _extract_tables(content, password)
    rows = _extract_rows_from_tables(tables)
    used_strategy = "tables"

    pages = _extract_text_pages(content, password)
    full_text = "\n".join(pages)
    if not rows:
        # Fallback: text-based heuristic.
        if not full_text.strip():
            raise ParseError(
                "PDF contains no extractable text (scanned image?). "
                "Use 'Add MF holding manually' below."
            )
        section = _isolate_soa_section(full_text)
        rows = _extract_rows(section)
        used_strategy = "text"

    if not rows:
        snippet = full_text[:600].replace("\n", " | ")
        log.warning(
            "mfcentral: no rows found via tables or text. tables=%d, text_len=%d, snippet=%r",
            len(tables),
            len(full_text),
            snippet,
        )
        raise ParseError(
            "No SoA Holdings rows found. The PDF layout may have changed — "
            "please use 'Add MF holding manually' on the imports page."
        )

    log.info("mfcentral: parsed %d rows via %s strategy", len(rows), used_strategy)

    # Snapshot date from the page header; fall back to per-row NAV date if missing.
    as_of: _date | None = None
    m = _AS_ON_DATE.search(full_text)
    if m:
        try:
            as_of = _parse_date(m.group(1))
        except ParseError:
            as_of = None

    return _build_statement_from_rows(rows, as_of)


def _build_statement_from_rows(
    rows: list[dict[str, str]], as_of: _date | None
) -> ParsedStatement:
    """Convert parsed/manual rows into a ``ParsedStatement``.

    Shared by the PDF importer and the manual-entry endpoint, so both paths
    produce identical asset/account keys and external_refs (which means a
    later PDF import can cleanly replace prior manual entries via the same
    snapshot-revert mechanism).

    Each scheme is also matched against AMFI's NAVAll index by name so the
    resulting Asset gets an ISIN + scheme code. That's what allows the
    AMFI price provider to refresh NAVs for these holdings on the next
    scheduled run \u2014 without it, the holdings would never show a current
    price. Per-row ``isin`` / ``scheme_code`` overrides (used by the manual
    entry endpoint) bypass the fuzzy match.
    """
    # Lazy-import to keep the module import cheap; matters for tests that
    # patch ``find_scheme`` and don't want the AMFI index loaded eagerly.
    from app.services.importers.amfi_lookup import find_scheme

    stmt = ParsedStatement(source=SOURCE)
    parsed_count = 0
    warnings: list[str] = []

    for fields in rows:
        folio = fields["folio"]
        scheme_name = " ".join(fields["scheme"].split())
        if not scheme_name:
            warnings.append("skipped row with empty scheme name")
            continue
        invested = _parse_indian_number(fields["invested"])
        units = _parse_indian_number(fields["units"])
        nav_date = _parse_date(fields["navdate"])
        trade_date = as_of or nav_date

        if units <= 0:
            warnings.append(f"skipped zero-unit row for {scheme_name}")
            continue

        price = (invested / units).quantize(Decimal("0.0001"))
        scheme_key = _normalise_scheme(scheme_name)
        asset_key = f"mfcentral:scheme:{scheme_key}"
        account_key = f"mfcentral:folio:{folio}"

        if account_key not in stmt.accounts:
            stmt.accounts[account_key] = ParsedAccount(
                name=f"MF Central - {folio}",
                broker_type=BrokerType.MUTUAL_FUND,
                currency=Currency.INR,
                external_ref=account_key,
                notes="Imported from MF Central CAS Summary",
            )
        if asset_key not in stmt.assets:
            # Resolve to AMFI ISIN/code: prefer caller-provided values, else
            # fuzzy-match by name. Unmatched schemes still get an Asset row
            # \u2014 we just can't auto-refresh their NAV.
            row_isin = (fields.get("isin") or "").strip() or None
            row_code = (fields.get("scheme_code") or "").strip() or None
            if not (row_isin and row_code):
                match = find_scheme(scheme_name)
                if match.matched and match.scheme is not None:
                    row_isin = row_isin or match.scheme.isin
                    row_code = row_code or match.scheme.code
                elif match.candidates:
                    # Render each candidate with its ISIN so the user can
                    # copy-paste the right one straight into the holdings
                    # edit dialog.
                    cand_str = "; ".join(
                        f"{c.name} (ISIN {c.isin or '?'}, code {c.code})"
                        for c in match.candidates[:3]
                    )
                    warnings.append(
                        f"Ambiguous AMFI match for '{scheme_name}': "
                        f"{cand_str}. NAV auto-refresh disabled \u2014 edit "
                        f"the asset to set its ISIN/scheme code."
                    )
                else:
                    warnings.append(
                        f"No AMFI match for '{scheme_name}'. NAV auto-refresh "
                        f"disabled \u2014 edit the asset to set its ISIN/scheme code."
                    )
            stmt.assets[asset_key] = ParsedAsset(
                name=scheme_name,
                asset_class=_classify_scheme_name(scheme_name),
                currency=Currency.INR,
                isin=row_isin,
                ticker=row_code,
            )

        stmt.transactions.append(
            ParsedTransaction(
                asset_key=asset_key,
                account_key=account_key,
                type=TransactionType.BUY,
                trade_date=trade_date,
                qty=units,
                price_native=price,
                amount_native=invested,
                fees_native=Decimal(0),
                native_currency=Currency.INR,
                external_ref=f"mfcentral:{folio}:{scheme_key}",
                notes=f"MF Central snapshot {as_of.isoformat() if as_of else nav_date.isoformat()}",
            )
        )
        parsed_count += 1

    if parsed_count == 0:
        raise ParseError(
            "No valid SoA Holdings rows could be parsed. "
            "Confirm this is the MF Central 'Consolidated Account Summary' PDF."
        )

    stmt.warnings.extend(warnings)
    log.info(
        "mfcentral parsed: %d rows, %d folios, %d schemes",
        parsed_count,
        len(stmt.accounts),
        len(stmt.assets),
    )
    return stmt


def build_manual_statement(
    entries: list[dict[str, str]], as_of: _date | None = None
) -> ParsedStatement:
    """Public helper for the manual-entry route. ``entries`` keys mirror the
    PDF row dicts (``folio``, ``scheme``, ``invested``, ``units``,
    ``navdate``, ``nav``)."""
    return _build_statement_from_rows(entries, as_of)
