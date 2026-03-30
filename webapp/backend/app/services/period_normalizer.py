"""
Period Normalizer Service

Canonicalizes fiscal/calendar period strings so that variant expressions
of the same period match reliably during ground truth row disambiguation.

Examples of strings normalized to the same canonical form:
  "Q2 FY25"  == "Q2 FY2025" == "Q2'25" == "Second Quarter 2025"
  "FY2025"   == "FY25"      == "Full Year 2025"
  "H1 2025"  == "First Half 2025"
"""
import re
from typing import Any, Dict, Optional


_QUARTER_WORDS: Dict[str, int] = {
    "first": 1, "second": 2, "third": 3, "fourth": 4,
    "1st": 1, "2nd": 2, "3rd": 3, "4th": 4,
}

_HALF_WORDS: Dict[str, int] = {
    "first": 1, "second": 2,
    "1st": 1, "2nd": 2,
}

_MONTH_MAP: Dict[str, int] = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _normalize_year(raw: str) -> Optional[int]:
    """Parse a 2-digit or 4-digit year string into an int."""
    raw = raw.strip()
    if re.match(r'^\d{4}$', raw):
        return int(raw)
    if re.match(r'^\d{2}$', raw):
        y = int(raw)
        # 2-digit years: ≤50 → 2000s, >50 → 1900s
        return 2000 + y if y <= 50 else 1900 + y
    return None


def normalize_period(text: str) -> Optional[Dict[str, Any]]:
    """
    Normalize a period string to a canonical dict.

    Recognized forms and output types:
      "Q2 FY25"      → {"type": "quarter", "quarter": 2, "year": 2025}
      "H1 2025"      → {"type": "half", "half": 1, "year": 2025}
      "FY2025"       → {"type": "annual", "year": 2025}
      "2025"         → {"type": "annual", "year": 2025}
      "March 2025"   → {"type": "month", "month": 3, "year": 2025}
      "LTM"          → {"type": "ltm"}
      "YTD"          → {"type": "ytd"}

    Returns None if the string cannot be recognized.
    """
    if not text or not isinstance(text, str):
        return None

    text_lower = text.strip().lower()

    # ── Trailing-only forms ──────────────────────────────────

    # LTM / TTM / Trailing Twelve Months
    if re.search(r'\b(ltm|ttm|trailing\s+twelve|last\s+twelve)\b', text_lower):
        return {"type": "ltm"}

    # YTD
    if re.search(r'\bytd\b', text_lower):
        return {"type": "ytd"}

    # ── Quarter patterns ─────────────────────────────────────

    # Q2 FY25, Q2 FY2025, Q2'25, Q2 2025, Q2-2025
    m = re.search(r'\bq([1-4])\s*(?:fy|fiscal)?\s*[\'`]?(\d{2,4})\b', text_lower)
    if m:
        q = int(m.group(1))
        yr = _normalize_year(m.group(2))
        return {"type": "quarter", "quarter": q, "year": yr}

    # "Second Quarter 2025", "2nd Quarter FY2025"
    m = re.search(
        r'\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+quarter'
        r'(?:\s+(?:fy|fiscal))?\s*[\'`]?(\d{2,4})?\b',
        text_lower,
    )
    if m:
        q = _QUARTER_WORDS.get(m.group(1), 0)
        yr_str = m.group(2)
        yr = _normalize_year(yr_str) if yr_str else None
        if q:
            return {"type": "quarter", "quarter": q, "year": yr}

    # ── Half-year patterns ────────────────────────────────────

    # H1 2025, H2 FY2025
    m = re.search(r'\bh([12])\s*(?:fy|fiscal)?\s*[\'`]?(\d{2,4})\b', text_lower)
    if m:
        h = int(m.group(1))
        yr = _normalize_year(m.group(2))
        return {"type": "half", "half": h, "year": yr}

    # "First Half 2025", "Second Half FY2025"
    m = re.search(
        r'\b(first|second|1st|2nd)\s+half'
        r'(?:\s+(?:fy|fiscal))?\s*[\'`]?(\d{2,4})?\b',
        text_lower,
    )
    if m:
        h = _HALF_WORDS.get(m.group(1), 0)
        yr_str = m.group(2)
        yr = _normalize_year(yr_str) if yr_str else None
        if h:
            return {"type": "half", "half": h, "year": yr}

    # ── Annual patterns ───────────────────────────────────────

    # FY2025, FY25, Fiscal Year 2025
    m = re.search(r'\b(?:fy|fiscal\s+year)\s*[\'`]?(\d{2,4})\b', text_lower)
    if m:
        yr = _normalize_year(m.group(1))
        return {"type": "annual", "year": yr}

    # "CY2025", "Calendar Year 2025", "Year 2025", "Annual 2025"
    m = re.search(r'\b(?:cy|calendar\s+year|year)\s+(\d{4})\b', text_lower)
    if m:
        yr = _normalize_year(m.group(1))
        return {"type": "annual", "year": yr}

    # Bare 4-digit year with no quarter/half context
    m = re.fullmatch(r'\s*(\d{4})\s*', text.strip())
    if m:
        yr = _normalize_year(m.group(1))
        return {"type": "annual", "year": yr}

    # ── Month patterns ─────────────────────────────────────────

    for month_name, month_num in _MONTH_MAP.items():
        pattern = rf'\b{month_name}\s+(\d{{4}})\b'
        m = re.search(pattern, text_lower)
        if m:
            yr = _normalize_year(m.group(1))
            return {"type": "month", "month": month_num, "year": yr}

    # ISO-style YYYY-MM
    m = re.search(r'(\d{4})-(\d{2})\b', text_lower)
    if m:
        yr = _normalize_year(m.group(1))
        month = int(m.group(2))
        if 1 <= month <= 12:
            return {"type": "month", "month": month, "year": yr}

    return None


def periods_match(a: str, b: str) -> bool:
    """Return True if two period strings represent the same period after normalization."""
    na = normalize_period(a)
    nb = normalize_period(b)
    if na is None or nb is None:
        return False
    return na == nb


def period_match_score(claim_period: str, cell_value: str) -> int:
    """
    Return a bonus score for use in _context_score when the normalized
    claim period matches a cell value.

    +5 — exact normalized match (same type + quarter/half/year)
    +2 — year-only match (looser — different period type but same year)
     0 — no recognizable match

    This is purely additive — callers fall back to existing token matching
    when this returns 0.
    """
    nc = normalize_period(claim_period)
    nv = normalize_period(cell_value)
    if nc is None or nv is None:
        return 0
    if nc == nv:
        return 5
    # Same year even if period type differs
    yr_c = nc.get("year")
    yr_v = nv.get("year")
    if yr_c and yr_v and yr_c == yr_v:
        return 2
    return 0
