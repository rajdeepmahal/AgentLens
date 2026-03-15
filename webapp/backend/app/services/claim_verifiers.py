"""
Claim Verifiers — Extended verification types beyond the base comparators.

Handles: negative/absence, comparative, range/threshold, trend, ordinal,
cross-reference, derived/calculated, GAAP/non-GAAP, and unit-aware claims.

Each verifier returns Optional[Dict[str, Any]] with keys:
  - verdict: "pass" | "fail" | "unmatched"
  - matched_gt_value: the GT value(s) used
  - match_method: how the match was made
  - (additional keys vary by verifier)

Returns None when the verifier does not apply to the claim.
"""
import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.grounded_evaluator import GroundedEvaluator

logger = logging.getLogger(__name__)

# ── Formula registry for derived claims (GT-025) ────────────────────────

DERIVED_FORMULAS: Dict[str, Dict[str, Any]] = {
    "gross_margin": {
        "formula": "(revenue - cogs) / revenue * 100",
        "inputs": ["revenue", "cogs"],
        "unit": "%",
    },
    "net_margin": {
        "formula": "net_income / revenue * 100",
        "inputs": ["net_income", "revenue"],
        "unit": "%",
    },
    "operating_margin": {
        "formula": "operating_income / revenue * 100",
        "inputs": ["operating_income", "revenue"],
        "unit": "%",
    },
    "ebitda": {
        "formula": "ebit + depreciation + amortization",
        "inputs": ["ebit", "depreciation", "amortization"],
        "unit": "currency",
    },
    "free_cash_flow": {
        "formula": "operating_cash_flow - capex",
        "inputs": ["operating_cash_flow", "capex"],
        "unit": "currency",
    },
    "debt_to_equity": {
        "formula": "total_debt / total_equity",
        "inputs": ["total_debt", "total_equity"],
        "unit": "x",
    },
    "current_ratio": {
        "formula": "current_assets / current_liabilities",
        "inputs": ["current_assets", "current_liabilities"],
        "unit": "x",
    },
    "roe": {
        "formula": "net_income / total_equity * 100",
        "inputs": ["net_income", "total_equity"],
        "unit": "%",
    },
    "roa": {
        "formula": "net_income / total_assets * 100",
        "inputs": ["net_income", "total_assets"],
        "unit": "%",
    },
    "eps": {
        "formula": "net_income / shares_outstanding",
        "inputs": ["net_income", "shares_outstanding"],
        "unit": "currency",
    },
    "working_capital": {
        "formula": "current_assets - current_liabilities",
        "inputs": ["current_assets", "current_liabilities"],
        "unit": "currency",
    },
    "net_debt": {
        "formula": "total_debt - cash",
        "inputs": ["total_debt", "cash"],
        "unit": "currency",
    },
    "asset_turnover": {
        "formula": "revenue / total_assets",
        "inputs": ["revenue", "total_assets"],
        "unit": "x",
    },
    "interest_coverage": {
        "formula": "ebit / interest_expense",
        "inputs": ["ebit", "interest_expense"],
        "unit": "x",
    },
    "dividend_payout": {
        "formula": "dividends / net_income * 100",
        "inputs": ["dividends", "net_income"],
        "unit": "%",
    },
}

# ── Confusion pairs that must NOT be cross-matched ──────────────────────

# NOTE: Dict[str, str] only supports ONE confusion partner per key.
# For metrics confused with multiple partners, we use a Dict[str, List[str]].
_CONFUSION_PAIRS_RAW: Dict[str, List[str]] = {
    "gross_margin": ["gross_profit"],
    "gross_profit": ["gross_margin"],
    "ebit": ["ebitda"],
    "ebitda": ["ebit", "adjusted_ebitda"],
    "adjusted_ebitda": ["ebitda"],
    "revenue": ["gross_profit", "net_revenue"],
    "gross_profit_rev": ["revenue"],
    "operating_cash_flow": ["free_cash_flow"],
    "free_cash_flow": ["operating_cash_flow"],
    "net_debt": ["total_debt"],
    "total_debt": ["net_debt"],
    "basic_eps": ["diluted_eps"],
    "diluted_eps": ["basic_eps"],
    "eps": ["diluted_eps"],
    "roe": ["roa"],
    "roa": ["roe"],
    "roic": ["roe"],
    "gaap_eps": ["non_gaap_eps"],
    "non_gaap_eps": ["gaap_eps"],
    "net_revenue": ["total_revenue"],
    "total_revenue": ["net_revenue"],
    "operating_income": ["adjusted_operating_income"],
    "adjusted_operating_income": ["operating_income"],
    "net_income": ["adjusted_net_income"],
    "adjusted_net_income": ["net_income"],
    "operating_margin": ["ebitda_margin"],
    "ebitda_margin": ["operating_margin"],
}

# Backwards-compatible single-partner dict (uses first confusion partner)
CONFUSION_PAIRS: Dict[str, str] = {
    k: v[0] for k, v in _CONFUSION_PAIRS_RAW.items()
}


def is_confused_metric(name_a: str, name_b: str) -> bool:
    """Check if two metric names form a confusion pair (multi-partner aware).

    Uses normalized names with both space and underscore variants
    for robust matching.
    """
    a_norm = _normalize_name(name_a)
    b_norm = _normalize_name(name_b)

    # Build a normalized lookup: convert keys and values to space-separated form
    for key, partners in _CONFUSION_PAIRS_RAW.items():
        key_norm = key.replace("_", " ").strip()
        partner_norms = [p.replace("_", " ").strip() for p in partners]

        if a_norm == key_norm and b_norm in partner_norms:
            return True
        if b_norm == key_norm and a_norm in partner_norms:
            return True

    return False

# ── Unit scale patterns for header parsing (GT-031) ─────────────────────

_UNIT_PATTERNS: List[Tuple[re.Pattern[str], Dict[str, Any]]] = [
    # "($ in millions)" or "(in millions)" or "($ millions)"
    (re.compile(r'\(\s*(?:\$\s*)?(?:in\s+)?millions?\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e6}),
    # "($ in billions)" or "(in billions)"
    (re.compile(r'\(\s*(?:\$\s*)?(?:in\s+)?billions?\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e9}),
    # "($ in thousands)" or "(in thousands)" or "(000s)"
    (re.compile(r'\(\s*(?:\$\s*)?(?:in\s+)?thousands?\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e3}),
    (re.compile(r'\(000s?\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e3}),
    # "(in USD)" or "(USD)"
    (re.compile(r'\(\s*(?:in\s+)?USD\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1}),
    # "(%)" or "(percent)"
    (re.compile(r'\(\s*%\s*\)', re.IGNORECASE),
     {"unit": "%"}),
    (re.compile(r'\(\s*percent(?:age)?\s*\)', re.IGNORECASE),
     {"unit": "%"}),
    # "(bps)" or "(basis points)"
    (re.compile(r'\(\s*(?:bps|basis\s+points?)\s*\)', re.IGNORECASE),
     {"unit": "bps"}),
    # "(x)" or "(times)"
    (re.compile(r'\(\s*(?:x|times)\s*\)', re.IGNORECASE),
     {"unit": "x"}),
    # "($M)" or "($B)" or "($K)"
    (re.compile(r'\(\s*\$\s*M\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e6}),
    (re.compile(r'\(\s*\$\s*B\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e9}),
    (re.compile(r'\(\s*\$\s*K\s*\)', re.IGNORECASE),
     {"currency": "USD", "scale": 1e3}),
]

# ── Scale keyword map for unit conversion ───────────────────────────────

_SCALE_KEYWORDS: Dict[str, float] = {
    "trillion": 1e12,
    "trillions": 1e12,
    "billion": 1e9,
    "billions": 1e9,
    "million": 1e6,
    "millions": 1e6,
    "thousand": 1e3,
    "thousands": 1e3,
    "bn": 1e9,
    "mn": 1e6,
    "mm": 1e6,
    "b": 1e9,
    "m": 1e6,
    "k": 1e3,
}

# ── Non-GAAP / qualifier keywords (GT-030) ──────────────────────────────

_NON_GAAP_KEYWORDS: List[str] = [
    "non-gaap", "non gaap", "nongaap",
    "adjusted", "adj",
    "excluding", "excl",
    "pro forma", "proforma",
    "core", "underlying",
    "normalized",
]

_GAAP_KEYWORDS: List[str] = [
    "gaap", "reported", "as reported", "statutory",
]

# ── Absence / zero-equivalent values (GT-026) ───────────────────────────

_ABSENCE_VALUES = {
    None, "", "0", "0.0", "0.00", "-", "n/a", "na", "nan",
    "none", "null", "—", "–", "nil", "nm", "n.m.", "n.m",
    "not meaningful", "not applicable", "n/m",
    "#n/a", "#value!", "#div/0!", "#ref!",
}


def _is_absence_value(val: Any) -> bool:
    """Check whether a value represents absence / zero / empty."""
    if val is None:
        return True
    s = str(val).strip().lower()
    if s in _ABSENCE_VALUES:
        return True
    # Check numeric zero
    try:
        return float(s) == 0.0
    except (ValueError, TypeError):
        return False


def _to_float_safe(val: Any) -> Optional[float]:
    """Safely convert a value to float using the evaluator's parser."""
    return GroundedEvaluator._to_float(val)


def _normalize_name(name: str) -> str:
    """Normalize a metric name using the evaluator's normalizer."""
    return GroundedEvaluator._normalize_metric_name(name)


def _resolve_field_from_gt(
    field_name: str,
    gt_rows: List[Dict[str, Any]],
    gt_columns: List[str],
    synonym_map: Dict[str, List[str]],
    is_pivoted: bool,
    metric_col: Optional[str],
    value_col: Optional[str],
    period_context: Optional[str] = None,
) -> Optional[Tuple[str, Any]]:
    """
    Resolve a field name to its GT value.

    Returns (resolved_field_name, gt_value) or None if not found.
    """
    if not gt_rows:
        return None

    # Build a list of GT names to match against
    if is_pivoted and metric_col:
        gt_names = list({
            str(row.get(metric_col, "")).strip()
            for row in gt_rows if row.get(metric_col)
        })
    else:
        gt_names = gt_columns

    # Try direct resolution
    resolved = GroundedEvaluator._resolve_synonym(
        field_name, synonym_map, gt_names, None,
    )
    if not resolved:
        # Try normalized name
        norm = _normalize_name(field_name)
        for gt in gt_names:
            if _normalize_name(gt) == norm:
                resolved = gt
                break

    if not resolved:
        return None

    # Look up the value
    gt_value = GroundedEvaluator._lookup_ground_truth(
        resolved, period_context, gt_rows, is_pivoted, metric_col, value_col,
    )
    if gt_value is None:
        return None

    return (resolved, gt_value)


def _lookup_entity_value(
    entity: str,
    metric: str,
    gt_rows: List[Dict[str, Any]],
    gt_columns: List[str],
    is_pivoted: bool,
    metric_col: Optional[str],
    value_col: Optional[str],
) -> Optional[float]:
    """
    Look up a numeric value for a specific entity + metric combination.

    For flat GT: looks for a column matching the metric, rows filtered by entity.
    For pivoted GT: looks for rows where metric_col matches metric, filtered by entity.
    """
    if not gt_rows:
        return None

    entity_lower = entity.strip().lower()
    metric_norm = _normalize_name(metric)

    if is_pivoted and metric_col and value_col:
        for row in gt_rows:
            row_metric = str(row.get(metric_col, "")).strip()
            if _normalize_name(row_metric) != metric_norm:
                continue
            # Check if any other column in this row matches the entity
            for col, val in row.items():
                if col in (metric_col, value_col):
                    continue
                if str(val).strip().lower() == entity_lower:
                    raw = row.get(value_col)
                    return _to_float_safe(raw)
    else:
        # Flat layout: find metric column and entity row
        target_col = None
        for col in gt_columns:
            if _normalize_name(col) == metric_norm:
                target_col = col
                break
        if not target_col:
            return None

        for row in gt_rows:
            # Check if any column value matches the entity
            for col, val in row.items():
                if col == target_col:
                    continue
                if str(val).strip().lower() == entity_lower:
                    raw = row.get(target_col)
                    return _to_float_safe(raw)

    return None


def _compare_with_tolerance(
    actual: float,
    expected: float,
    tolerance: float,
    tolerance_mode: str,
) -> bool:
    """Compare two floats within tolerance."""
    delta = actual - expected
    if tolerance_mode == "percent":
        if expected == 0:
            return actual == 0
        delta_pct = abs(delta / expected) * 100
        return delta_pct <= tolerance
    else:
        return abs(delta) <= tolerance


# ══════════════════════════════════════════════════════════════════════════
# Unit-aware utilities (GT-031)
# ══════════════════════════════════════════════════════════════════════════


def detect_unit_from_header(column_name: str) -> Optional[Dict[str, Any]]:
    """
    Parse unit indicators from GT column headers.

    Examples:
      "Revenue ($ in millions)" → {"currency": "USD", "scale": 1e6}
      "Margin (%)"              → {"unit": "%"}
      "Debt (000s)"             → {"currency": "USD", "scale": 1e3}
      "EV/EBITDA (x)"           → {"unit": "x"}

    Returns None if no unit indicator is detected.
    """
    if not column_name or not isinstance(column_name, str):
        return None

    for pattern, unit_info in _UNIT_PATTERNS:
        if pattern.search(column_name):
            return dict(unit_info)  # Return a copy

    return None


def apply_unit_conversion(
    extracted_value: float,
    extracted_unit: Optional[str],
    gt_unit: Optional[Dict[str, Any]],
) -> float:
    """
    Convert extracted value to match GT unit scale.

    If agent says "$10 billion" and GT is in millions, converts 10 → 10000.
    If agent says "15%" and GT unit is "bps", converts 15 → 1500.

    Returns the converted value (or original if no conversion needed).
    """
    if gt_unit is None:
        return extracted_value

    gt_scale = gt_unit.get("scale")
    gt_unit_type = gt_unit.get("unit")

    # Handle scale conversion (billions → millions, etc.)
    if gt_scale and gt_scale != 1:
        extracted_scale = 1.0

        if extracted_unit:
            unit_lower = extracted_unit.strip().lower()
            # Detect extracted scale from unit string
            for keyword, scale in _SCALE_KEYWORDS.items():
                if keyword in unit_lower:
                    extracted_scale = scale
                    break
            # Handle "$" with no scale → assume absolute
            if extracted_scale == 1.0 and "$" in extracted_unit:
                extracted_scale = 1.0

        # Convert: extracted is in extracted_scale, GT is in gt_scale
        # e.g., extracted = 10 (billions, scale=1e9), GT in millions (scale=1e6)
        #   → 10 * 1e9 / 1e6 = 10000
        if extracted_scale != gt_scale:
            return extracted_value * extracted_scale / gt_scale

    # Handle % ↔ bps conversion
    if gt_unit_type == "bps" and extracted_unit == "%":
        return extracted_value * 100  # 1% = 100 bps
    if gt_unit_type == "%" and extracted_unit and "bps" in extracted_unit.lower():
        return extracted_value / 100  # 100 bps = 1%

    return extracted_value


# ══════════════════════════════════════════════════════════════════════════
# ClaimVerifiers class
# ══════════════════════════════════════════════════════════════════════════


class ClaimVerifiers:
    """Extended claim verification methods."""

    # ── GT-026: Negative / Absence Claims ────────────────────────────────

    @staticmethod
    def verify_negative_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        resolved_field: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify negative / absence claims (e.g., "no debt", "zero revenue").

        Only applies to claims with polarity: "negative".

        Logic:
          - If field exists with zero/null/empty value → PASS (GT confirms absence)
          - If field exists with a non-zero/non-null value → FAIL (GT contradicts)
          - If field doesn't exist in GT → UNMATCHED
        """
        polarity = claim.get("polarity")
        if polarity != "negative":
            return None

        if not gt_rows:
            return {"verdict": "unmatched", "matched_gt_value": None, "match_method": "absence"}

        attribute = claim.get("attribute", "")
        if not attribute and not resolved_field:
            return {"verdict": "unmatched", "matched_gt_value": None, "match_method": "absence"}

        field_to_check = resolved_field or attribute

        # For structured GT: look for the field and check its value
        found_value = None
        field_found = False

        for row in gt_rows:
            # Check direct column match (flat layout)
            for col in gt_columns:
                if _normalize_name(col) == _normalize_name(field_to_check):
                    field_found = True
                    val = row.get(col)
                    if val is not None:
                        found_value = val
                        break

            # Also check if the field matches a pivoted metric name
            for col, val in row.items():
                val_str = str(val).strip() if val is not None else ""
                if _normalize_name(val_str) == _normalize_name(field_to_check):
                    field_found = True
                    # In pivoted data, the actual value is in a different column
                    # We need the value column, but we don't have it here.
                    # Mark as found, the value will be checked below.

            if field_found and found_value is not None:
                break

        if not field_found:
            return {"verdict": "unmatched", "matched_gt_value": None, "match_method": "absence"}

        if _is_absence_value(found_value):
            return {
                "verdict": "pass",
                "matched_gt_value": found_value,
                "match_method": "absence",
            }

        # Field exists and has a real value — contradicts the absence claim
        return {
            "verdict": "fail",
            "matched_gt_value": found_value,
            "match_method": "absence",
        }

    # ── GT-027: Comparative / Relative Claims ────────────────────────────

    @staticmethod
    def verify_comparative_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        synonym_map: Dict[str, List[str]],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify comparative / relative claims.

        Handles claims like:
          - "Revenue grew 15% year-over-year"
          - "Company A outperformed Company B"
          - "Margins expanded by 200 bps"

        The claim must have claim_type: "comparative" with fields:
          - base_entity / base_period: the reference point
          - comparison_entity / comparison_period: what is being compared
          - relationship: "greater" | "less" | "equal" | "growth" | "decline"
          - claimed_change: the numeric change claimed (optional)
          - metric: the metric being compared
        """
        claim_type = claim.get("claim_type")
        if claim_type != "comparative":
            return None

        if not gt_rows:
            return None

        metric = claim.get("metric") or claim.get("attribute", "")
        relationship = claim.get("relationship", "").lower()
        claimed_change = claim.get("claimed_change")
        base_entity = claim.get("base_entity") or claim.get("base_period")
        comp_entity = claim.get("comparison_entity") or claim.get("comparison_period")

        if not metric or not relationship:
            return None

        # Look up values for both entities/periods
        base_value: Optional[float] = None
        comp_value: Optional[float] = None

        if base_entity and comp_entity:
            base_value = _lookup_entity_value(
                base_entity, metric, gt_rows, gt_columns,
                is_pivoted, metric_col, value_col,
            )
            comp_value = _lookup_entity_value(
                comp_entity, metric, gt_rows, gt_columns,
                is_pivoted, metric_col, value_col,
            )
        else:
            # Try period-based lookup
            base_period = claim.get("base_period")
            comp_period = claim.get("comparison_period")
            if base_period and comp_period:
                result_base = _resolve_field_from_gt(
                    metric, gt_rows, gt_columns, synonym_map,
                    is_pivoted, metric_col, value_col,
                    period_context=base_period,
                )
                result_comp = _resolve_field_from_gt(
                    metric, gt_rows, gt_columns, synonym_map,
                    is_pivoted, metric_col, value_col,
                    period_context=comp_period,
                )
                if result_base:
                    base_value = _to_float_safe(result_base[1])
                if result_comp:
                    comp_value = _to_float_safe(result_comp[1])

        if base_value is None or comp_value is None:
            return None

        # Determine actual relationship
        actual_relationship = ""
        if comp_value > base_value:
            actual_relationship = "greater"
        elif comp_value < base_value:
            actual_relationship = "less"
        else:
            actual_relationship = "equal"

        # For growth/decline: compute percentage change
        if relationship in ("growth", "decline", "increase", "decrease"):
            if base_value == 0:
                return {
                    "verdict": "unmatched",
                    "matched_gt_value": {"base": base_value, "comparison": comp_value},
                    "match_method": "comparative",
                    "detail": "Base value is zero; cannot compute percentage change.",
                }

            actual_change_pct = ((comp_value - base_value) / abs(base_value)) * 100

            # Verify direction
            if relationship in ("growth", "increase") and actual_change_pct <= 0:
                return {
                    "verdict": "fail",
                    "matched_gt_value": {"base": base_value, "comparison": comp_value},
                    "match_method": "comparative",
                    "actual_change_pct": round(actual_change_pct, 4),
                    "detail": f"Claimed {relationship} but actual change is {actual_change_pct:.2f}%.",
                }
            if relationship in ("decline", "decrease") and actual_change_pct >= 0:
                return {
                    "verdict": "fail",
                    "matched_gt_value": {"base": base_value, "comparison": comp_value},
                    "match_method": "comparative",
                    "actual_change_pct": round(actual_change_pct, 4),
                    "detail": f"Claimed {relationship} but actual change is {actual_change_pct:.2f}%.",
                }

            # If a specific change magnitude was claimed, verify it
            if claimed_change is not None:
                claimed_float = _to_float_safe(claimed_change)
                if claimed_float is not None:
                    if _compare_with_tolerance(
                        abs(actual_change_pct), abs(claimed_float),
                        tolerance, tolerance_mode,
                    ):
                        return {
                            "verdict": "pass",
                            "matched_gt_value": {"base": base_value, "comparison": comp_value},
                            "match_method": "comparative",
                            "actual_change_pct": round(actual_change_pct, 4),
                        }
                    else:
                        return {
                            "verdict": "fail",
                            "matched_gt_value": {"base": base_value, "comparison": comp_value},
                            "match_method": "comparative",
                            "actual_change_pct": round(actual_change_pct, 4),
                            "claimed_change_pct": claimed_float,
                        }

            # Direction is correct, no magnitude claimed
            return {
                "verdict": "pass",
                "matched_gt_value": {"base": base_value, "comparison": comp_value},
                "match_method": "comparative",
                "actual_change_pct": round(actual_change_pct, 4),
            }

        # For simple comparisons: greater/less/equal
        relationship_map = {
            "greater": "greater",
            "higher": "greater",
            "more": "greater",
            "above": "greater",
            "exceeded": "greater",
            "outperformed": "greater",
            "less": "less",
            "lower": "less",
            "below": "less",
            "under": "less",
            "underperformed": "less",
            "equal": "equal",
            "same": "equal",
            "flat": "equal",
            "unchanged": "equal",
        }

        normalized_rel = relationship_map.get(relationship, relationship)
        verdict = "pass" if actual_relationship == normalized_rel else "fail"

        return {
            "verdict": verdict,
            "matched_gt_value": {"base": base_value, "comparison": comp_value},
            "match_method": "comparative",
            "actual_relationship": actual_relationship,
            "claimed_relationship": normalized_rel,
        }

    # ── GT-028: Range / Threshold Claims ─────────────────────────────────

    @staticmethod
    def verify_range_claim(
        claim: Dict[str, Any],
        gt_value: Any,
        tolerance: float,
        tolerance_mode: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Verify range or threshold claims.

        Handles claims like:
          - "Revenue was between $10B and $12B"
          - "Margin exceeded 30%"
          - "Growth was at least 5%"

        The claim must have claim_type: "range" with fields:
          - lower_bound: numeric lower bound (optional for "above X" claims)
          - upper_bound: numeric upper bound (optional for "below X" claims)
          - bound_type: "inclusive" | "exclusive" | "open" (default: "inclusive")
        """
        claim_type = claim.get("claim_type")
        if claim_type != "range":
            return None

        gt_float = _to_float_safe(gt_value)
        if gt_float is None:
            return None

        lower = claim.get("lower_bound")
        upper = claim.get("upper_bound")
        bound_type = claim.get("bound_type", "inclusive").lower()

        lower_float = _to_float_safe(lower) if lower is not None else None
        upper_float = _to_float_safe(upper) if upper is not None else None

        if lower_float is None and upper_float is None:
            return None

        # Apply tolerance to bounds (relax the bounds slightly)
        def _apply_bound_tolerance(bound: float, direction: str) -> float:
            """Extend a bound by tolerance (widen the acceptable range)."""
            if tolerance_mode == "percent":
                adjustment = abs(bound) * tolerance / 100 if bound != 0 else tolerance
            else:
                adjustment = tolerance

            if direction == "lower":
                return bound - adjustment  # Lower bound gets more permissive downward
            else:
                return bound + adjustment  # Upper bound gets more permissive upward

        passes_lower = True
        passes_upper = True

        if lower_float is not None:
            effective_lower = _apply_bound_tolerance(lower_float, "lower")
            if bound_type == "exclusive":
                passes_lower = gt_float > effective_lower
            else:  # inclusive or open
                passes_lower = gt_float >= effective_lower

        if upper_float is not None:
            effective_upper = _apply_bound_tolerance(upper_float, "upper")
            if bound_type == "exclusive":
                passes_upper = gt_float < effective_upper
            else:  # inclusive or open
                passes_upper = gt_float <= effective_upper

        verdict = "pass" if (passes_lower and passes_upper) else "fail"

        result: Dict[str, Any] = {
            "verdict": verdict,
            "matched_gt_value": gt_float,
            "match_method": "range",
        }
        if lower_float is not None:
            result["lower_bound"] = lower_float
        if upper_float is not None:
            result["upper_bound"] = upper_float
        result["bound_type"] = bound_type

        return result

    # ── GT-029: Temporal / Trend Claims ──────────────────────────────────

    @staticmethod
    def verify_trend_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
        tolerance: float,
    ) -> Optional[Dict[str, Any]]:
        """
        Verify temporal / trend claims.

        Handles claims like:
          - "Revenue has increased for 5 consecutive quarters"
          - "Margins have been declining since 2022"
          - "EPS has remained stable"

        The claim must have claim_type: "trend" with fields:
          - metric: the metric being tracked
          - direction: "increasing" | "decreasing" | "stable"
          - duration: number of periods (optional)
          - start_period: beginning of the trend (optional)
          - end_period: end of the trend (optional)

        "Stable" means < 2% change between consecutive periods.
        """
        claim_type = claim.get("claim_type")
        if claim_type != "trend":
            return None

        if not gt_rows:
            return None

        metric = claim.get("metric") or claim.get("attribute", "")
        direction = claim.get("direction", "").lower()
        start_period = claim.get("start_period")
        end_period = claim.get("end_period")

        if not metric or not direction:
            return None

        metric_norm = _normalize_name(metric)

        # Collect values across periods
        period_values: List[Tuple[str, float]] = []

        if is_pivoted and metric_col and value_col:
            for row in gt_rows:
                row_metric = str(row.get(metric_col, "")).strip()
                if _normalize_name(row_metric) != metric_norm:
                    continue
                val = _to_float_safe(row.get(value_col))
                if val is None:
                    continue
                # Find a period identifier from other columns
                period_label = ""
                for col, cell in row.items():
                    if col in (metric_col, value_col):
                        continue
                    cell_str = str(cell).strip()
                    if cell_str and cell_str.lower() not in ("nan", "none", ""):
                        period_label = cell_str
                        break
                period_values.append((period_label, val))
        else:
            # Flat layout: metric is a column, each row is a period
            target_col = None
            for col in gt_columns:
                if _normalize_name(col) == metric_norm:
                    target_col = col
                    break
            if not target_col:
                return None

            for row in gt_rows:
                val = _to_float_safe(row.get(target_col))
                if val is None:
                    continue
                # Use the first non-metric column as period label
                period_label = ""
                for col, cell in row.items():
                    if col == target_col:
                        continue
                    cell_str = str(cell).strip()
                    if cell_str and cell_str.lower() not in ("nan", "none", ""):
                        period_label = cell_str
                        break
                period_values.append((period_label, val))

        if len(period_values) < 2:
            return None

        # Sort by period label (alphabetical/chronological for ISO dates, quarters, etc.)
        period_values.sort(key=lambda x: x[0])

        # Filter by start/end period if specified
        if start_period:
            start_norm = start_period.lower().strip()
            filtered = [
                (p, v) for p, v in period_values
                if p.lower().strip() >= start_norm
            ]
            if filtered:
                period_values = filtered

        if end_period:
            end_norm = end_period.lower().strip()
            filtered = [
                (p, v) for p, v in period_values
                if p.lower().strip() <= end_norm
            ]
            if filtered:
                period_values = filtered

        if len(period_values) < 2:
            return None

        values = [v for _, v in period_values]

        # Verify direction for each consecutive pair
        stable_threshold = 2.0  # 2% change threshold for "stable"
        violations = 0
        total_pairs = len(values) - 1

        for i in range(total_pairs):
            prev_val = values[i]
            curr_val = values[i + 1]

            if prev_val == 0:
                # Cannot compute percentage change from zero
                if direction == "stable" and curr_val == 0:
                    continue
                elif direction in ("increasing", "rising", "growing") and curr_val > 0:
                    continue
                elif direction in ("decreasing", "declining", "falling") and curr_val < 0:
                    continue
                else:
                    violations += 1
                    continue

            pct_change = ((curr_val - prev_val) / abs(prev_val)) * 100

            if direction in ("increasing", "rising", "growing"):
                if pct_change <= 0:
                    violations += 1
            elif direction in ("decreasing", "declining", "falling"):
                if pct_change >= 0:
                    violations += 1
            elif direction == "stable":
                if abs(pct_change) > stable_threshold:
                    violations += 1

        # Allow minor violations (1 out of many periods)
        violation_threshold = 0 if total_pairs <= 3 else 1
        verdict = "pass" if violations <= violation_threshold else "fail"

        return {
            "verdict": verdict,
            "matched_gt_value": {
                "periods": [p for p, _ in period_values],
                "values": values,
            },
            "match_method": "trend",
            "direction": direction,
            "periods_checked": total_pairs,
            "violations": violations,
        }

    # ── GT-030: GAAP vs Non-GAAP Awareness ───────────────────────────────

    @staticmethod
    def verify_qualified_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        resolved_field: Optional[str],
        is_pivoted: bool,
        metric_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Handle GAAP vs non-GAAP / adjusted qualifier matching.

        Rules:
          - If claim has context_qualifier "non-GAAP" or "adjusted":
            → Look for GT fields with non-GAAP/adjusted keywords
            → If only GAAP fields exist, return unmatched (NOT fail)
          - If claim has no qualifier but GT has both GAAP and non-GAAP:
            → Prefer the non-qualified (GAAP) version

        Returns the matched field info or None if qualifier logic doesn't apply.
        """
        qualifier = claim.get("context_qualifier", "")
        if not qualifier:
            qualifier = ""
        qualifier_lower = qualifier.lower().strip()

        attribute = claim.get("attribute", "")
        if not attribute:
            return None

        # Determine if the claim has a non-GAAP qualifier
        is_non_gaap_claim = any(
            kw in qualifier_lower for kw in _NON_GAAP_KEYWORDS
        ) if qualifier_lower else False

        # Also check if the attribute itself contains a qualifier
        attr_lower = attribute.lower()
        if not is_non_gaap_claim:
            is_non_gaap_claim = any(kw in attr_lower for kw in _NON_GAAP_KEYWORDS)

        is_gaap_claim = any(
            kw in qualifier_lower for kw in _GAAP_KEYWORDS
        ) if qualifier_lower else False

        # If no qualifier at all, this verifier doesn't apply
        if not is_non_gaap_claim and not is_gaap_claim and not qualifier_lower:
            return None

        # Get list of GT field names
        if is_pivoted and metric_col:
            gt_fields = list({
                str(row.get(metric_col, "")).strip()
                for row in gt_rows if row.get(metric_col)
            })
        else:
            gt_fields = gt_columns

        if not gt_fields:
            return None

        # Categorize GT fields
        non_gaap_fields: List[str] = []
        gaap_fields: List[str] = []
        attr_norm = _normalize_name(attribute)
        # Remove qualifier keywords from the attribute for base matching
        base_attr = attr_norm
        for kw in _NON_GAAP_KEYWORDS + _GAAP_KEYWORDS:
            base_attr = base_attr.replace(kw, "").strip()
        base_attr = re.sub(r'\s+', ' ', base_attr).strip()

        for field in gt_fields:
            field_lower = field.lower()
            field_norm = _normalize_name(field)

            # Check if this field is related to the claimed attribute
            base_field = field_norm
            for kw in _NON_GAAP_KEYWORDS + _GAAP_KEYWORDS:
                base_field = base_field.replace(kw, "").strip()
            base_field = re.sub(r'\s+', ' ', base_field).strip()

            if not base_field or not base_attr:
                continue

            # Check similarity (substring or exact match of the base names)
            if base_attr not in base_field and base_field not in base_attr:
                shorter = min(len(base_attr), len(base_field))
                longer = max(len(base_attr), len(base_field))
                if shorter == 0 or shorter / longer < 0.6:
                    continue

            # Categorize
            has_non_gaap = any(kw in field_lower for kw in _NON_GAAP_KEYWORDS)
            has_gaap = any(kw in field_lower for kw in _GAAP_KEYWORDS)

            if has_non_gaap:
                non_gaap_fields.append(field)
            elif has_gaap:
                gaap_fields.append(field)
            else:
                # No qualifier in field name → treat as GAAP (default)
                gaap_fields.append(field)

        # Apply matching rules
        if is_non_gaap_claim:
            if non_gaap_fields:
                return {
                    "verdict": "matched",
                    "matched_field": non_gaap_fields[0],
                    "match_method": "qualified",
                    "qualifier": "non-GAAP",
                }
            else:
                # Only GAAP fields exist → unmatched (NOT fail)
                return {
                    "verdict": "unmatched",
                    "matched_gt_value": None,
                    "match_method": "qualified",
                    "detail": "Claim has non-GAAP qualifier but only GAAP fields found in GT.",
                }

        if is_gaap_claim:
            if gaap_fields:
                return {
                    "verdict": "matched",
                    "matched_field": gaap_fields[0],
                    "match_method": "qualified",
                    "qualifier": "GAAP",
                }
            else:
                return {
                    "verdict": "unmatched",
                    "matched_gt_value": None,
                    "match_method": "qualified",
                    "detail": "Claim has GAAP qualifier but only non-GAAP fields found in GT.",
                }

        # Has a qualifier but it's not GAAP or non-GAAP → let other verifiers handle
        return None

    # ── GT-032: Ordinal / Ranking Claims ─────────────────────────────────

    @staticmethod
    def verify_ordinal_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify ordinal / ranking claims.

        Handles claims like:
          - "Apple is the #1 company by market cap"
          - "This was the third-largest acquisition"
          - "Among the top 5 performers"

        The claim must have claim_type: "ordinal" with fields:
          - entity: the entity being ranked
          - rank: the claimed rank (integer, or "top N" as a range)
          - ranking_metric: the metric used for ranking
          - scope: the scope of comparison (optional)
        """
        claim_type = claim.get("claim_type")
        if claim_type != "ordinal":
            return None

        if not gt_rows:
            return None

        entity = claim.get("entity", "").strip()
        claimed_rank = claim.get("rank")
        ranking_metric = claim.get("ranking_metric", "")
        top_n = claim.get("top_n")  # For "top N" claims

        if not entity or not ranking_metric:
            return None

        metric_norm = _normalize_name(ranking_metric)

        # Collect (entity_name, value) pairs
        entity_values: List[Tuple[str, float]] = []

        if is_pivoted and metric_col and value_col:
            for row in gt_rows:
                row_metric = str(row.get(metric_col, "")).strip()
                if _normalize_name(row_metric) != metric_norm:
                    continue
                val = _to_float_safe(row.get(value_col))
                if val is None:
                    continue
                # Entity identifier from other columns
                entity_name = ""
                for col, cell in row.items():
                    if col in (metric_col, value_col):
                        continue
                    cell_str = str(cell).strip()
                    if cell_str and cell_str.lower() not in ("nan", "none", ""):
                        entity_name = cell_str
                        break
                if entity_name:
                    entity_values.append((entity_name, val))
        else:
            # Flat layout: find the metric column, use another column as entity
            target_col = None
            for col in gt_columns:
                if _normalize_name(col) == metric_norm:
                    target_col = col
                    break
            if not target_col:
                return None

            # Use the first non-metric column as entity identifier
            entity_col = None
            for col in gt_columns:
                if col != target_col:
                    entity_col = col
                    break

            if not entity_col:
                return None

            for row in gt_rows:
                e_name = str(row.get(entity_col, "")).strip()
                val = _to_float_safe(row.get(target_col))
                if e_name and val is not None:
                    entity_values.append((e_name, val))

        if len(entity_values) < 2:
            return None

        # Sort descending by value (highest = rank 1)
        entity_values.sort(key=lambda x: x[1], reverse=True)

        # Find the entity's actual rank (1-based)
        entity_lower = entity.lower()
        actual_rank: Optional[int] = None

        for idx, (e_name, _) in enumerate(entity_values):
            if e_name.lower() == entity_lower or entity_lower in e_name.lower():
                actual_rank = idx + 1
                break

        if actual_rank is None:
            return {"verdict": "unmatched", "matched_gt_value": None, "match_method": "ordinal"}

        # Handle ties: entities with the same value share the same rank
        actual_value = entity_values[actual_rank - 1][1]
        tied_rank = 1
        for idx, (_, val) in enumerate(entity_values):
            if val > actual_value:
                tied_rank = idx + 2  # 1-based, so the next position after all higher values
            elif val == actual_value:
                tied_rank = min(tied_rank, idx + 1)
                break

        # Check "top N" claims
        if top_n is not None:
            top_n_int = int(top_n) if isinstance(top_n, (int, float, str)) else None
            if top_n_int and tied_rank <= top_n_int:
                return {
                    "verdict": "pass",
                    "matched_gt_value": actual_value,
                    "match_method": "ordinal",
                    "actual_rank": tied_rank,
                    "total_entities": len(entity_values),
                }
            elif top_n_int:
                return {
                    "verdict": "fail",
                    "matched_gt_value": actual_value,
                    "match_method": "ordinal",
                    "actual_rank": tied_rank,
                    "claimed_top_n": top_n_int,
                    "total_entities": len(entity_values),
                }

        # Check exact rank claim
        if claimed_rank is not None:
            claimed_rank_int = None
            try:
                claimed_rank_int = int(claimed_rank)
            except (ValueError, TypeError):
                pass

            if claimed_rank_int is not None:
                verdict = "pass" if tied_rank == claimed_rank_int else "fail"
                return {
                    "verdict": verdict,
                    "matched_gt_value": actual_value,
                    "match_method": "ordinal",
                    "actual_rank": tied_rank,
                    "claimed_rank": claimed_rank_int,
                    "total_entities": len(entity_values),
                }

        return None

    # ── GT-033: Multi-Entity / Cross-Reference Claims ────────────────────

    @staticmethod
    def verify_cross_reference_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify multi-entity / cross-reference claims.

        Handles claims like:
          - "Apple's revenue was 3x Samsung's"
          - "US division accounts for 60% of total revenue"
          - "Product A outsold Product B by $5M"

        The claim must have claim_type: "cross_reference" with fields:
          - entity_a: first entity
          - entity_b: second entity
          - metric: the metric being compared
          - relationship: "ratio" | "difference" | "percentage"
          - claimed_value: the claimed numeric relationship
        """
        claim_type = claim.get("claim_type")
        if claim_type != "cross_reference":
            return None

        if not gt_rows:
            return None

        entity_a = claim.get("entity_a", "").strip()
        entity_b = claim.get("entity_b", "").strip()
        metric = claim.get("metric") or claim.get("attribute", "")
        relationship = claim.get("relationship", "").lower()
        claimed_value = claim.get("claimed_value")

        if not entity_a or not entity_b or not metric:
            return None

        # Look up both entity values
        val_a = _lookup_entity_value(
            entity_a, metric, gt_rows, gt_columns,
            is_pivoted, metric_col, value_col,
        )
        val_b = _lookup_entity_value(
            entity_b, metric, gt_rows, gt_columns,
            is_pivoted, metric_col, value_col,
        )

        if val_a is None or val_b is None:
            return None

        claimed_float = _to_float_safe(claimed_value) if claimed_value is not None else None

        if relationship == "ratio":
            if val_b == 0:
                return {
                    "verdict": "unmatched",
                    "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
                    "match_method": "cross_reference",
                    "detail": "Denominator entity value is zero.",
                }
            actual_ratio = val_a / val_b
            if claimed_float is not None:
                if _compare_with_tolerance(actual_ratio, claimed_float, tolerance, tolerance_mode):
                    verdict = "pass"
                else:
                    verdict = "fail"
            else:
                verdict = "pass"  # No specific value claimed, just the comparison

            return {
                "verdict": verdict,
                "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
                "match_method": "cross_reference",
                "actual_ratio": round(actual_ratio, 4),
            }

        elif relationship == "difference":
            actual_diff = val_a - val_b
            if claimed_float is not None:
                if _compare_with_tolerance(actual_diff, claimed_float, tolerance, tolerance_mode):
                    verdict = "pass"
                else:
                    verdict = "fail"
            else:
                verdict = "pass"

            return {
                "verdict": verdict,
                "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
                "match_method": "cross_reference",
                "actual_difference": round(actual_diff, 4),
            }

        elif relationship == "percentage":
            # "A is X% of B"
            if val_b == 0:
                return {
                    "verdict": "unmatched",
                    "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
                    "match_method": "cross_reference",
                    "detail": "Total value is zero; cannot compute percentage.",
                }
            actual_pct = (val_a / val_b) * 100
            if claimed_float is not None:
                if _compare_with_tolerance(actual_pct, claimed_float, tolerance, tolerance_mode):
                    verdict = "pass"
                else:
                    verdict = "fail"
            else:
                verdict = "pass"

            return {
                "verdict": verdict,
                "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
                "match_method": "cross_reference",
                "actual_percentage": round(actual_pct, 4),
            }

        # Unknown relationship type — still report the values
        return {
            "verdict": "unmatched",
            "matched_gt_value": {"entity_a": val_a, "entity_b": val_b},
            "match_method": "cross_reference",
            "detail": f"Unknown relationship type: {relationship}",
        }

    # ── GT-025: Derived / Calculated Claims ──────────────────────────────

    @staticmethod
    def verify_derived_claim(
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        synonym_map: Dict[str, List[str]],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify derived / calculated claims using the formula registry.

        When a claim is unmatched, check if its attribute matches any formula
        in DERIVED_FORMULAS. If all input fields can be resolved from GT,
        compute the derived value and compare to the claimed value.

        Returns verdict with match_method: "derived" and formula_used field.
        """
        attribute = claim.get("attribute", "")
        extracted_value = claim.get("value")

        if not attribute or extracted_value is None:
            return None

        extracted_float = _to_float_safe(extracted_value)
        if extracted_float is None:
            return None

        attr_norm = _normalize_name(attribute)

        # Check if the attribute matches any formula name or known aliases
        matched_formula_key: Optional[str] = None

        for formula_key in DERIVED_FORMULAS:
            formula_norm = _normalize_name(formula_key)
            if attr_norm == formula_norm:
                matched_formula_key = formula_key
                break
            # Also check with common prefixes/suffixes removed
            if formula_norm in attr_norm or attr_norm in formula_norm:
                shorter = min(len(formula_norm), len(attr_norm))
                longer = max(len(formula_norm), len(attr_norm))
                if shorter > 0 and shorter / longer >= 0.6:
                    matched_formula_key = formula_key
                    break

        if not matched_formula_key:
            return None

        formula_info = DERIVED_FORMULAS[matched_formula_key]
        required_inputs = formula_info["inputs"]

        # Try to resolve all input fields from GT
        input_values: Dict[str, float] = {}
        period_context = claim.get("period_context")

        for input_name in required_inputs:
            result = _resolve_field_from_gt(
                input_name, gt_rows, gt_columns, synonym_map,
                is_pivoted, metric_col, value_col,
                period_context=period_context,
            )
            if result is None:
                # Also try common aliases
                aliases = synonym_map.get(input_name, [])
                found = False
                for alias in aliases:
                    result = _resolve_field_from_gt(
                        alias, gt_rows, gt_columns, synonym_map,
                        is_pivoted, metric_col, value_col,
                        period_context=period_context,
                    )
                    if result is not None:
                        val = _to_float_safe(result[1])
                        if val is not None:
                            input_values[input_name] = val
                            found = True
                            break
                if not found:
                    return None  # Cannot compute — missing input
            else:
                val = _to_float_safe(result[1])
                if val is None:
                    return None  # Input exists but not numeric
                input_values[input_name] = val

        # Compute the derived value
        computed_value: Optional[float] = None
        try:
            computed_value = ClaimVerifiers._compute_formula(
                matched_formula_key, input_values,
            )
        except (ZeroDivisionError, ValueError, OverflowError) as exc:
            logger.warning(
                "Derived formula %s computation failed: %s", matched_formula_key, exc
            )
            return None

        if computed_value is None:
            return None

        # Handle unit: if formula unit is %, the claim might say "45" for 45%
        unit = claim.get("unit")
        claim_value_for_compare = extracted_float

        # If the formula produces %, and the extracted value looks like a decimal
        # (e.g., 0.45 for 45%), adjust
        if formula_info["unit"] == "%" and 0 < extracted_float < 1 and computed_value > 1:
            claim_value_for_compare = extracted_float * 100

        # Compare
        if _compare_with_tolerance(
            claim_value_for_compare, computed_value, tolerance, tolerance_mode,
        ):
            verdict = "pass"
        else:
            verdict = "fail"

        delta = claim_value_for_compare - computed_value
        delta_percent = None
        if computed_value != 0:
            delta_percent = (delta / abs(computed_value)) * 100

        return {
            "verdict": verdict,
            "matched_gt_value": round(computed_value, 6),
            "match_method": "derived",
            "formula_used": matched_formula_key,
            "formula_expression": formula_info["formula"],
            "input_values": input_values,
            "delta": round(delta, 6),
            "delta_percent": round(delta_percent, 4) if delta_percent is not None else None,
        }

    @staticmethod
    def _compute_formula(
        formula_key: str,
        inputs: Dict[str, float],
    ) -> Optional[float]:
        """
        Compute a derived value from the formula registry.

        Each formula is hard-coded for safety (no eval).
        """
        if formula_key == "gross_margin":
            revenue = inputs.get("revenue", 0)
            cogs = inputs.get("cogs", 0)
            if revenue == 0:
                return None
            return (revenue - cogs) / revenue * 100

        elif formula_key == "net_margin":
            net_income = inputs.get("net_income", 0)
            revenue = inputs.get("revenue", 0)
            if revenue == 0:
                return None
            return net_income / revenue * 100

        elif formula_key == "operating_margin":
            operating_income = inputs.get("operating_income", 0)
            revenue = inputs.get("revenue", 0)
            if revenue == 0:
                return None
            return operating_income / revenue * 100

        elif formula_key == "ebitda":
            ebit = inputs.get("ebit", 0)
            depreciation = inputs.get("depreciation", 0)
            amortization = inputs.get("amortization", 0)
            return ebit + depreciation + amortization

        elif formula_key == "free_cash_flow":
            ocf = inputs.get("operating_cash_flow", 0)
            capex = inputs.get("capex", 0)
            return ocf - capex

        elif formula_key == "debt_to_equity":
            total_debt = inputs.get("total_debt", 0)
            total_equity = inputs.get("total_equity", 0)
            if total_equity == 0:
                return None
            return total_debt / total_equity

        elif formula_key == "current_ratio":
            current_assets = inputs.get("current_assets", 0)
            current_liabilities = inputs.get("current_liabilities", 0)
            if current_liabilities == 0:
                return None
            return current_assets / current_liabilities

        elif formula_key == "roe":
            net_income = inputs.get("net_income", 0)
            total_equity = inputs.get("total_equity", 0)
            if total_equity == 0:
                return None
            return net_income / total_equity * 100

        elif formula_key == "roa":
            net_income = inputs.get("net_income", 0)
            total_assets = inputs.get("total_assets", 0)
            if total_assets == 0:
                return None
            return net_income / total_assets * 100

        elif formula_key == "eps":
            net_income = inputs.get("net_income", 0)
            shares = inputs.get("shares_outstanding", 0)
            if shares == 0:
                return None
            return net_income / shares

        elif formula_key == "working_capital":
            current_assets = inputs.get("current_assets", 0)
            current_liabilities = inputs.get("current_liabilities", 0)
            return current_assets - current_liabilities

        elif formula_key == "net_debt":
            total_debt = inputs.get("total_debt", 0)
            cash = inputs.get("cash", 0)
            return total_debt - cash

        elif formula_key == "asset_turnover":
            revenue = inputs.get("revenue", 0)
            total_assets = inputs.get("total_assets", 0)
            if total_assets == 0:
                return None
            return revenue / total_assets

        elif formula_key == "interest_coverage":
            ebit = inputs.get("ebit", 0)
            interest_expense = inputs.get("interest_expense", 0)
            if interest_expense == 0:
                return None
            return ebit / interest_expense

        elif formula_key == "dividend_payout":
            dividends = inputs.get("dividends", 0)
            net_income = inputs.get("net_income", 0)
            if net_income == 0:
                return None
            return dividends / net_income * 100

        return None


# ── Singleton ────────────────────────────────────────────────────────────

claim_verifiers = ClaimVerifiers()
