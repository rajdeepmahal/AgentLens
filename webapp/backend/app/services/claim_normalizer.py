"""
Claim Normalizer — Pre-verification normalization pipeline.

Normalizes extracted claims before they are verified against ground truth.
Handles: number formats, units, percentages, dates, qualifiers, deduplication.

This module sits between claim extraction and claim verification in the
grounded evaluator pipeline. It ensures that values from different sources
(agent response vs ground truth) are in comparable formats before the
type-aware comparators run.
"""
import re
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# ── Constants ────────────────────────────────────────────────────

# European number format: dots as thousands separators, comma as decimal
# e.g. "1.234.567,89" or "1.234,56"
_EUROPEAN_NUMBER_RE = re.compile(
    r"^-?\d{1,3}(?:\.\d{3})+,\d+$"
)

# Indian number format: X,XX,XX,XXX (groups of 2 after initial group of 3 from right)
# e.g. "1,23,45,678" or "12,34,567"
_INDIAN_NUMBER_RE = re.compile(
    r"^-?\d{1,2}(?:,\d{2})*,\d{3}$"
)

# Currency symbols and their ISO codes
_CURRENCY_SYMBOLS: Dict[str, str] = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "₹": "INR",
    "₩": "KRW",
    "₽": "RUB",
    "R$": "BRL",
    "C$": "CAD",
    "A$": "AUD",
    "CHF": "CHF",
}

# Scale suffixes for unit normalization
_SCALE_SUFFIXES: Dict[str, float] = {
    "k": 1e3,
    "K": 1e3,
    "thousand": 1e3,
    "thousands": 1e3,
    "m": 1e6,
    "M": 1e6,
    "mn": 1e6,
    "mm": 1e6,
    "MM": 1e6,
    "mil": 1e6,
    "million": 1e6,
    "millions": 1e6,
    "b": 1e9,
    "B": 1e9,
    "bn": 1e9,
    "billion": 1e9,
    "billions": 1e9,
    "t": 1e12,
    "T": 1e12,
    "tn": 1e12,
    "trillion": 1e12,
    "trillions": 1e12,
    "lakh": 1e5,
    "lakhs": 1e5,
    "lac": 1e5,
    "lacs": 1e5,
    "crore": 1e7,
    "crores": 1e7,
    "cr": 1e7,
}

# Unit patterns detected in GT column headers
_HEADER_UNIT_RE = re.compile(
    r"\(?\s*(?:in\s+)?"
    r"(thousands|millions|billions|trillions|lakhs?|crores?|000s|000's|mn|MM|bn|bps|basis\s+points|%|percent)"
    r"\s*\)?",
    re.IGNORECASE,
)

# Header unit string to scale multiplier
_HEADER_UNIT_SCALE: Dict[str, float] = {
    "thousands": 1e3,
    "000s": 1e3,
    "000's": 1e3,
    "millions": 1e6,
    "mn": 1e6,
    "mm": 1e6,
    "billions": 1e9,
    "bn": 1e9,
    "trillions": 1e12,
    "lakhs": 1e5,
    "lakh": 1e5,
    "crores": 1e7,
    "crore": 1e7,
}

# Basis point units
_BPS_UNITS = {"bps", "bp", "basis points", "basis point"}

# Context qualifiers — ordered from most specific to least
_QUALIFIER_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bnon[- ]?GAAP\b", re.IGNORECASE), "non-GAAP"),
    (re.compile(r"\badjusted\b", re.IGNORECASE), "adjusted"),
    (re.compile(r"\bpro[- ]?forma\b", re.IGNORECASE), "pro forma"),
    (re.compile(r"\bas[- ]?reported\b", re.IGNORECASE), "as reported"),
    (re.compile(r"\bexcluding\s+special\s+items\b", re.IGNORECASE), "excluding special items"),
    (re.compile(r"\bexcluding\s+one[- ]?time\b", re.IGNORECASE), "excluding one-time items"),
    (re.compile(r"\bGAAP\b"), "GAAP"),
    (re.compile(r"\bnormalized\b", re.IGNORECASE), "normalized"),
    (re.compile(r"\bunderlying\b", re.IGNORECASE), "underlying"),
    (re.compile(r"\bcore\b", re.IGNORECASE), "core"),
    (re.compile(r"\borganic\b", re.IGNORECASE), "organic"),
]

# Date patterns for normalization
_MONTH_MAP: Dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

# Quarter to month-start mapping
_QUARTER_START_MONTH: Dict[int, int] = {1: 1, 2: 4, 3: 7, 4: 10}

# Fiscal year / half-year patterns
_FY_RE = re.compile(r"^FY\s*(\d{2,4})$", re.IGNORECASE)
_QUARTER_RE = re.compile(r"^Q([1-4])\s*(\d{2,4})$", re.IGNORECASE)
_QUARTER_YEAR_RE = re.compile(r"^(\d{2,4})\s*Q([1-4])$", re.IGNORECASE)
_HALF_RE = re.compile(r"^([12H])\s*H\s*(\d{2,4})$", re.IGNORECASE)
_HALF_ALT_RE = re.compile(r"^H([12])\s*(\d{2,4})$", re.IGNORECASE)

# Full date patterns
_DATE_MDY_RE = re.compile(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$")
_DATE_DMY_RE = re.compile(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$")
_DATE_YMD_RE = re.compile(r"^(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})$")
_DATE_NAMED_RE = re.compile(
    r"^(\w+)\s+(\d{1,2}),?\s+(\d{4})$", re.IGNORECASE
)
_DATE_DMY_NAMED_RE = re.compile(
    r"^(\d{1,2})\s+(\w+),?\s+(\d{4})$", re.IGNORECASE
)


class ClaimNormalizer:
    """
    Normalizes claims before verification against ground truth.

    Runs a pipeline of normalization steps in order:
      1. Number format normalization (European, Indian formats)
      2. Unit normalization (currency, scale, header-derived units)
      3. Percentage/decimal detection
      4. Date normalization (ISO 8601)
      5. Qualifier extraction (non-GAAP, adjusted, etc.)
      6. Deduplication

    Usage:
        normalizer = ClaimNormalizer()
        normalized_claims, dedup_count = normalizer.normalize(claims, gt_column_units)
    """

    # ── Public API ───────────────────────────────────────────────

    def normalize(
        self,
        claims: List[Dict[str, Any]],
        gt_column_units: Optional[Dict[str, str]] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Run the full normalization pipeline on extracted claims.

        Args:
            claims: List of claim dicts from the extraction step. Each claim
                    should have at least 'value', 'claim_type', and 'attribute'.
            gt_column_units: Optional mapping of GT column names to their unit
                             strings (e.g. {"Revenue": "in millions"}).

        Returns:
            Tuple of (normalized_claims, dedup_count) where dedup_count is
            the number of duplicate claims removed.
        """
        if not claims:
            return [], 0

        normalized: List[Dict[str, Any]] = []
        for claim in claims:
            try:
                c = dict(claim)  # shallow copy to avoid mutating original

                # Step 1: Number format normalization
                value = c.get("value")
                if isinstance(value, str):
                    c["value"] = self._normalize_number_format(value)

                # Step 2: Unit normalization
                c = self._normalize_units(c, gt_column_units)

                # Step 3: Percentage / decimal detection
                c = self._normalize_percentage(c)

                # Step 4: Date normalization
                if c.get("claim_type") == "date" or self._looks_like_date(c.get("value")):
                    date_val, precision = self._normalize_date(c.get("value"))
                    if date_val is not None:
                        c["value"] = date_val
                        c["date_precision"] = precision

                # Step 5: Qualifier extraction
                c = self._extract_qualifier(c)

                normalized.append(c)
            except Exception:
                logger.exception(
                    "Error normalizing claim: %s", claim.get("attribute", "<unknown>")
                )
                # Keep the original claim unchanged on error
                normalized.append(dict(claim))

        # Step 6: Deduplication
        deduped, dedup_count = self.deduplicate(normalized)
        return deduped, dedup_count

    # ── Step 1: Number Format Normalization ──────────────────────

    def _normalize_number_format(self, value: str) -> str:
        """
        Normalize number string formats to standard US/programming format.

        Handles:
          - European format (dot thousands, comma decimal): "1.234.567,89" -> "1234567.89"
          - Indian grouping: "1,23,45,678" -> "12345678"
          - Currency prefixes/suffixes: "$10.5M" keeps the numeric part normalized

        Args:
            value: Raw string value from a claim.

        Returns:
            Normalized string. Non-numeric strings are returned unchanged.
        """
        if not isinstance(value, str):
            return value

        stripped = value.strip()
        if not stripped:
            return value

        # Remove leading/trailing whitespace and currency symbols for detection
        # but preserve them for later unit extraction
        test_val = stripped

        # Strip common currency symbols for number pattern detection
        for sym in _CURRENCY_SYMBOLS:
            if test_val.startswith(sym):
                test_val = test_val[len(sym):].strip()
                break

        # Remove trailing scale suffixes for pattern detection
        test_val_no_suffix = re.sub(
            r"\s*(thousand|million|billion|trillion|mn|MM|bn|tn|lakh|lac|crore|cr|[kKmMbBtT])s?\s*$",
            "",
            test_val,
            flags=re.IGNORECASE,
        ).strip()

        # Check for European format: "1.234,56" or "1.234.567,89"
        if _EUROPEAN_NUMBER_RE.match(test_val_no_suffix):
            # Remove dot thousands separators, replace comma with dot decimal
            converted = test_val_no_suffix.replace(".", "").replace(",", ".")
            # Reconstruct with any prefix/suffix that was in the original
            return stripped.replace(test_val_no_suffix, converted)

        # Check for Indian format: "1,23,45,678"
        if _INDIAN_NUMBER_RE.match(test_val_no_suffix):
            converted = test_val_no_suffix.replace(",", "")
            return stripped.replace(test_val_no_suffix, converted)

        # Standard format: just return as-is (commas in "1,234,567" are
        # handled by downstream _to_float in the evaluator)
        return stripped

    # ── Step 2: Unit Normalization ───────────────────────────────

    def _normalize_units(
        self,
        claim: Dict[str, Any],
        gt_column_units: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Parse and normalize units from the claim value and GT column headers.

        Handles:
          - Embedded scale in value string: "$10 billion" -> value=10000000000, unit="USD"
          - Basis points: "150 bps" -> value=150, unit="bps", percentage_equivalent=1.5
          - GT header units: if header says "(in millions)", records gt_unit_scale
          - Currency detection from symbols

        Args:
            claim: Claim dict with 'value', 'unit', 'attribute' fields.
            gt_column_units: Optional mapping of GT column names to unit strings.

        Returns:
            Updated claim dict with normalized unit information.
        """
        value = claim.get("value")
        unit = claim.get("unit")
        attribute = claim.get("attribute", "")

        # --- Parse units from value string ---
        if isinstance(value, str):
            parsed_value, parsed_unit, parsed_scale = self._parse_value_with_unit(value)
            if parsed_value is not None:
                claim["value"] = parsed_value
                if parsed_unit and not unit:
                    claim["unit"] = parsed_unit
                elif parsed_unit and unit:
                    # Keep existing unit but note the parsed one
                    claim["parsed_unit"] = parsed_unit

        # --- Handle basis points ---
        current_unit = claim.get("unit", "")
        if isinstance(current_unit, str) and current_unit.lower().strip() in _BPS_UNITS:
            claim["unit"] = "bps"
            try:
                numeric_val = float(claim["value"])
                claim["percentage_equivalent"] = numeric_val / 100.0
            except (TypeError, ValueError):
                pass

        # --- Detect units from GT column headers ---
        if gt_column_units and attribute:
            gt_unit_str = self._find_gt_unit_for_attribute(attribute, gt_column_units)
            if gt_unit_str:
                claim["gt_unit_hint"] = gt_unit_str
                scale = self._parse_header_unit_scale(gt_unit_str)
                if scale is not None and scale != 1.0:
                    claim["gt_unit_scale"] = scale

                # --- Currency mismatch detection ---
                # If claim has a currency and GT header specifies a different one,
                # flag for downstream awareness (we don't auto-convert currencies)
                claim_currency = claim.get("unit") or claim.get("parsed_unit")
                if claim_currency and isinstance(claim_currency, str):
                    gt_unit_lower = gt_unit_str.lower()
                    # Check if GT header specifies a currency
                    for sym, code in _CURRENCY_SYMBOLS.items():
                        if code.lower() in gt_unit_lower or sym in gt_unit_str:
                            if claim_currency.upper() != code:
                                claim["_currency_mismatch"] = {
                                    "claim_currency": claim_currency,
                                    "gt_currency": code,
                                }
                            break

        return claim

    def _parse_value_with_unit(
        self, value: str
    ) -> Tuple[Optional[str], Optional[str], float]:
        """
        Extract numeric value, currency, and scale from a value string.

        Examples:
            "$10 billion" -> ("10000000000", "USD", 1e9)
            "€1.5mn"      -> ("1500000", "EUR", 1e6)
            "150 bps"     -> ("150", "bps", 1.0)
            "5.2x"        -> ("5.2", "x", 1.0)

        Returns:
            (cleaned_value, unit, scale) or (None, None, 1.0) if not parseable.
        """
        if not isinstance(value, str):
            return None, None, 1.0

        s = value.strip()
        if not s:
            return None, None, 1.0

        currency = None
        # Detect and strip currency symbol
        for sym, code in _CURRENCY_SYMBOLS.items():
            if s.startswith(sym):
                currency = code
                s = s[len(sym):].strip()
                break
            if s.endswith(sym):
                currency = code
                s = s[: -len(sym)].strip()
                break

        # Check for "cents" / "pence" (convert to dollars/pounds)
        cents_match = re.match(r"^(-?[\d,.\s]+)\s*(cents?|pence|pennies|p)$", s, re.IGNORECASE)
        if cents_match:
            num_str = cents_match.group(1).replace(",", "").replace(" ", "").strip()
            try:
                numeric = float(num_str) / 100.0
                return str(numeric), currency or "USD", 0.01
            except ValueError:
                pass

        # Check for basis points
        bps_match = re.match(r"^(-?[\d,.\s]+)\s*(bps|bp|basis\s+points?)$", s, re.IGNORECASE)
        if bps_match:
            num_str = bps_match.group(1).replace(",", "").replace(" ", "").strip()
            return num_str, "bps", 1.0

        # Check for multiplier suffix "x"
        x_match = re.match(r"^(-?[\d,.\s]+)\s*x$", s, re.IGNORECASE)
        if x_match:
            num_str = x_match.group(1).replace(",", "").replace(" ", "").strip()
            return num_str, "x", 1.0

        # Check for scale suffix
        scale_match = re.match(
            r"^(-?[\d,.\s]+)\s*(thousand|million|billion|trillion|mn|MM|bn|tn|mil|lakh|lac|crore|cr|[kKmMbBtT])s?\s*$",
            s,
            re.IGNORECASE,
        )
        if scale_match:
            num_str = scale_match.group(1).replace(",", "").replace(" ", "").strip()
            suffix = scale_match.group(2).rstrip("s")
            scale = _SCALE_SUFFIXES.get(suffix, 1.0)
            # Also try case-insensitive lookup
            if scale == 1.0:
                scale = _SCALE_SUFFIXES.get(suffix.lower(), 1.0)
            try:
                numeric = float(num_str) * scale
                # Format without unnecessary decimals
                if numeric == int(numeric):
                    return str(int(numeric)), currency, scale
                return str(numeric), currency, scale
            except ValueError:
                pass

        # No scale suffix found; if we extracted a currency, return cleaned value
        if currency:
            cleaned = s.replace(",", "").strip()
            return cleaned, currency, 1.0

        return None, None, 1.0

    def _find_gt_unit_for_attribute(
        self, attribute: str, gt_column_units: Dict[str, str]
    ) -> Optional[str]:
        """
        Find the GT unit string for a given claim attribute.

        Performs case-insensitive matching and substring containment.

        Args:
            attribute: The claim attribute name (e.g. "Revenue").
            gt_column_units: Mapping of GT column names to unit strings.

        Returns:
            The unit string if found, None otherwise.
        """
        attr_lower = attribute.lower().strip()
        # Exact match (case-insensitive)
        for col, unit_str in gt_column_units.items():
            if col.lower().strip() == attr_lower:
                return unit_str
        # Substring containment
        for col, unit_str in gt_column_units.items():
            if attr_lower in col.lower() or col.lower() in attr_lower:
                return unit_str
        return None

    def _parse_header_unit_scale(self, unit_str: str) -> Optional[float]:
        """
        Parse a GT column header unit string into a numeric scale multiplier.

        Examples:
            "(in millions)" -> 1e6
            "000s"          -> 1e3
            "($ in billions)" -> 1e9
            "%"             -> None (not a scale)

        Args:
            unit_str: Raw unit string from a GT column header.

        Returns:
            Scale multiplier, or None if not a scale-type unit.
        """
        if not unit_str:
            return None

        match = _HEADER_UNIT_RE.search(unit_str)
        if match:
            unit_token = match.group(1).lower().strip()
            return _HEADER_UNIT_SCALE.get(unit_token)
        return None

    # ── Step 3: Percentage / Decimal Detection ───────────────────

    def _normalize_percentage(self, claim: Dict[str, Any]) -> Dict[str, Any]:
        """
        Detect and normalize percentage vs decimal representation.

        Rules:
          - If unit is "%" but value is in (0.0, 1.0) exclusive, multiply by 100
            (likely a decimal that should be a percentage).
          - If no unit and value is in (0.0, 1.0) exclusive, flag as
            "possible_percentage" for downstream auto-detection.

        This is a PRE-PROCESSING step. The actual comparison and further
        percentage/decimal collision resolution happens in the evaluator's
        _compare_numeric method.

        Args:
            claim: Claim dict with 'value' and 'unit' fields.

        Returns:
            Updated claim dict.
        """
        value = claim.get("value")
        unit = claim.get("unit")
        claim_type = claim.get("claim_type", "")

        if claim_type != "numeric":
            return claim

        # Try to get a float
        numeric_val = self._safe_float(value)
        if numeric_val is None:
            return claim

        # Case 1: Unit is "%" but value looks like a raw decimal (0.0 < v < 1.0)
        if unit == "%" and 0.0 < abs(numeric_val) < 1.0:
            corrected = numeric_val * 100.0
            claim["value"] = corrected
            claim["_pct_auto_corrected"] = True
            logger.debug(
                "Auto-corrected percentage decimal: %s -> %s for '%s'",
                numeric_val,
                corrected,
                claim.get("attribute", ""),
            )

        # Case 2: No unit, value in (0, 1) — flag for auto-detection
        elif (unit is None or unit == "") and 0.0 < abs(numeric_val) < 1.0:
            claim["_possible_percentage"] = True

        return claim

    # ── Step 4: Date Normalization ───────────────────────────────

    def _normalize_date(self, value: Any) -> Tuple[Optional[str], str]:
        """
        Normalize a date value to ISO 8601 format (YYYY-MM-DD).

        Handles:
          - Named dates: "March 15, 2025", "15 March 2025"
          - Numeric dates: "03/15/2025", "15-03-2025", "2025-03-15"
          - Fiscal years: "FY2025", "FY25"
          - Quarters: "Q1 2025", "2025Q1"
          - Half-years: "1H25", "H1 2025"
          - Plain years: "2025"

        For partial dates (year only, quarter, half-year), the precision
        level is returned alongside the normalized date.

        Args:
            value: The date value to normalize (string, int, float, or None).

        Returns:
            Tuple of (normalized_date_string, precision) where precision is
            one of: "day", "month", "quarter", "half", "year", "fiscal_year".
            Returns (None, "unknown") if the value cannot be parsed.
        """
        if value is None:
            return None, "unknown"

        s = str(value).strip()
        if not s:
            return None, "unknown"

        # Already ISO format: YYYY-MM-DD
        iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
        if iso_match:
            return s, "day"

        # FY2025 / FY25
        fy_match = _FY_RE.match(s)
        if fy_match:
            year = self._expand_year(fy_match.group(1))
            return f"{year}-01-01", "fiscal_year"

        # Q1 2025 or Q12025
        q_match = _QUARTER_RE.match(s)
        if q_match:
            quarter = int(q_match.group(1))
            year = self._expand_year(q_match.group(2))
            month = _QUARTER_START_MONTH[quarter]
            return f"{year}-{month:02d}-01", "quarter"

        # 2025Q1 or 2025 Q1
        q_alt_match = _QUARTER_YEAR_RE.match(s)
        if q_alt_match:
            year = self._expand_year(q_alt_match.group(1))
            quarter = int(q_alt_match.group(2))
            month = _QUARTER_START_MONTH[quarter]
            return f"{year}-{month:02d}-01", "quarter"

        # Half-year: 1H25, 2H2025
        h_match = _HALF_RE.match(s)
        if h_match:
            half = int(h_match.group(1)) if h_match.group(1).isdigit() else 1
            year = self._expand_year(h_match.group(2))
            month = 1 if half == 1 else 7
            return f"{year}-{month:02d}-01", "half"

        # H1 2025, H2 25
        h_alt_match = _HALF_ALT_RE.match(s)
        if h_alt_match:
            half = int(h_alt_match.group(1))
            year = self._expand_year(h_alt_match.group(2))
            month = 1 if half == 1 else 7
            return f"{year}-{month:02d}-01", "half"

        # Named: "March 15, 2025" or "March 2025"
        named_match = _DATE_NAMED_RE.match(s)
        if named_match:
            month_str = named_match.group(1).lower()
            month_num = _MONTH_MAP.get(month_str)
            if month_num:
                day = int(named_match.group(2))
                year = int(named_match.group(3))
                return f"{year}-{month_num:02d}-{day:02d}", "day"

        # Named with day first: "15 March 2025"
        dmy_named_match = _DATE_DMY_NAMED_RE.match(s)
        if dmy_named_match:
            day = int(dmy_named_match.group(1))
            month_str = dmy_named_match.group(2).lower()
            month_num = _MONTH_MAP.get(month_str)
            if month_num:
                year = int(dmy_named_match.group(3))
                return f"{year}-{month_num:02d}-{day:02d}", "day"

        # "Month Year" without day: "March 2025"
        month_year_match = re.match(r"^(\w+)\s+(\d{4})$", s, re.IGNORECASE)
        if month_year_match:
            month_str = month_year_match.group(1).lower()
            month_num = _MONTH_MAP.get(month_str)
            if month_num:
                year = int(month_year_match.group(2))
                return f"{year}-{month_num:02d}-01", "month"

        # YYYY-MM-DD already handled; YYYY/MM/DD
        ymd_match = _DATE_YMD_RE.match(s)
        if ymd_match:
            year = int(ymd_match.group(1))
            month = int(ymd_match.group(2))
            day = int(ymd_match.group(3))
            if 1 <= month <= 12 and 1 <= day <= 31:
                return f"{year}-{month:02d}-{day:02d}", "day"

        # MM/DD/YYYY or DD/MM/YYYY — ambiguous; assume MM/DD/YYYY (US)
        # when first component <= 12
        mdy_match = _DATE_MDY_RE.match(s)
        if mdy_match:
            a = int(mdy_match.group(1))
            b = int(mdy_match.group(2))
            year = int(mdy_match.group(3))
            if a <= 12 and 1 <= b <= 31:
                # Treat as MM/DD/YYYY
                return f"{year}-{a:02d}-{b:02d}", "day"
            elif b <= 12 and 1 <= a <= 31:
                # Treat as DD/MM/YYYY
                return f"{year}-{b:02d}-{a:02d}", "day"

        # Plain year: "2025"
        year_match = re.match(r"^(\d{4})$", s)
        if year_match:
            return f"{s}-01-01", "year"

        # Could not parse
        return None, "unknown"

    # ── Step 5: Qualifier Extraction ─────────────────────────────

    def _extract_qualifier(self, claim: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract context qualifiers from the claim text and attribute.

        Searches for financial reporting qualifiers like "non-GAAP",
        "adjusted", "pro forma", "as reported", "excluding special items"
        in the claim text, attribute name, and quote.

        Stores the first (most specific) match in claim["context_qualifier"].
        If a qualifier is already set, it is not overwritten.

        Args:
            claim: Claim dict.

        Returns:
            Updated claim dict with 'context_qualifier' set if detected.
        """
        # Don't overwrite an existing qualifier
        if claim.get("context_qualifier"):
            return claim

        # Combine text fields to search
        search_text = " ".join(
            str(claim.get(field, ""))
            for field in ("claim_text", "attribute", "quote", "period_context")
            if claim.get(field)
        )

        if not search_text:
            return claim

        for pattern, qualifier_name in _QUALIFIER_PATTERNS:
            if pattern.search(search_text):
                claim["context_qualifier"] = qualifier_name
                break

        return claim

    # ── Step 6: Deduplication ────────────────────────────────────

    def deduplicate(
        self, claims: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Remove duplicate claims, keeping the first occurrence.

        Generates a dedup key for each claim based on:
          - Normalized attribute (lowercased, stripped)
          - Claim type
          - Rounded normalized value (for numerics, rounded to 4 decimal places)

        Args:
            claims: List of claim dicts.

        Returns:
            Tuple of (deduplicated_claims, number_of_duplicates_removed).
        """
        if not claims:
            return [], 0

        seen: Dict[str, bool] = {}
        unique: List[Dict[str, Any]] = []
        dup_count = 0

        for claim in claims:
            key = self._dedup_key(claim)
            if key in seen:
                dup_count += 1
                logger.debug("Duplicate claim removed: %s", key)
            else:
                seen[key] = True
                unique.append(claim)

        return unique, dup_count

    def _dedup_key(self, claim: Dict[str, Any]) -> str:
        """
        Generate a deduplication key for a claim.

        The key is a string combining the normalized attribute, claim type,
        and a rounded/normalized value representation.

        Args:
            claim: A single claim dict.

        Returns:
            A string key suitable for dedup comparison.
        """
        attribute = str(claim.get("attribute", "")).lower().strip()
        # Normalize attribute: remove common prefixes and whitespace variations
        attribute = re.sub(r"\s+", " ", attribute)

        claim_type = str(claim.get("claim_type", "")).lower().strip()

        value = claim.get("value")
        value_key = self._normalize_value_for_dedup(value)

        return f"{attribute}|{claim_type}|{value_key}"

    def _normalize_value_for_dedup(self, value: Any) -> str:
        """
        Normalize a claim value to a stable string for dedup comparison.

        Numerics are rounded to 4 decimal places. Strings are lowercased
        and stripped. Lists are sorted and joined.

        Args:
            value: The claim value (any type).

        Returns:
            A normalized string representation.
        """
        if value is None:
            return "none"

        # Try numeric
        numeric = self._safe_float(value)
        if numeric is not None:
            return str(round(numeric, 4))

        if isinstance(value, list):
            return "|".join(sorted(str(v).lower().strip() for v in value))

        if isinstance(value, bool):
            return str(value).lower()

        return str(value).lower().strip()

    # ── Helpers ──────────────────────────────────────────────────

    @staticmethod
    def _safe_float(value: Any) -> Optional[float]:
        """
        Safely convert a value to float.

        Handles strings with commas, whitespace, and common formatting.
        Returns None if conversion fails.

        Args:
            value: Any value to attempt float conversion on.

        Returns:
            Float value or None.
        """
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, bool):
            return None
        if not isinstance(value, str):
            return None

        s = value.strip().replace(",", "").replace(" ", "")
        if not s:
            return None

        # Handle parenthetical negatives: "(123.45)" -> -123.45
        paren_match = re.match(r"^\((.+)\)$", s)
        if paren_match:
            s = "-" + paren_match.group(1)

        # Strip percentage sign (value only, unit tracked separately)
        s = s.rstrip("%").strip()

        try:
            return float(s)
        except ValueError:
            return None

    @staticmethod
    def _expand_year(year_str: str) -> int:
        """
        Expand a 2-digit year to a 4-digit year.

        Uses a pivot of 2050: years 00-50 map to 2000-2050,
        years 51-99 map to 1951-1999.

        Args:
            year_str: Year string, either 2 or 4 digits.

        Returns:
            Four-digit year as integer.
        """
        year = int(year_str)
        if year < 100:
            return 2000 + year if year <= 50 else 1900 + year
        return year

    @staticmethod
    def _looks_like_date(value: Any) -> bool:
        """
        Quick heuristic check if a value looks like it might be a date.

        Used to decide whether to run date normalization on non-date-typed claims.

        Args:
            value: The value to check.

        Returns:
            True if the value looks like it could be a date string.
        """
        if not isinstance(value, str):
            return False
        s = value.strip()
        if not s:
            return False
        # Check for common date indicators
        if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            return True
        if re.match(r"^(FY|Q[1-4]|H[12])\s*\d{2,4}$", s, re.IGNORECASE):
            return True
        if any(month in s.lower() for month in _MONTH_MAP):
            return True
        if re.match(r"^\d{1,2}[/\-]\d{1,2}[/\-]\d{4}$", s):
            return True
        return False


# ── Singleton ────────────────────────────────────────────────────

claim_normalizer = ClaimNormalizer()
