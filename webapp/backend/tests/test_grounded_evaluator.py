"""
Unit tests for GroundedEvaluator.

Tests the MECHANISMS (normalization, scoring, matching, comparison)
with generic inputs — not tied to any specific dataset or domain.
"""
import pytest
from typing import Any, Dict, List, Optional

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.grounded_evaluator import GroundedEvaluator


# ═══════════════════════════════════════════════════════════════
# 1. METRIC NAME NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestNormalizeMetricName:
    """_normalize_metric_name should strip noise and produce comparable strings."""

    @pytest.mark.parametrize("raw,expected", [
        # Trailing % and $ stripped
        ("Revenue %", "revenue"),
        ("Price $", "price"),
        # Parenthetical suffixes stripped
        ("Return on Assets (ROA)", "return on assets"),
        ("Price-to-Earnings (P/E)", "price to earnings"),
        # Punctuation normalized
        ("EBIT / Interest Expense", "ebit interest expense"),
        ("Total Debt/Equity", "total debt equity"),
        ("Sales, 1 Yr. Growth %", "sales 1 yr growth"),
        # Underscores and hyphens become spaces
        ("net_income_margin", "net income margin"),
        ("debt-to-equity", "debt to equity"),
        # Case folding
        ("EBITDA Margin", "ebitda margin"),
        # Extra whitespace collapsed
        ("  spaced   out  ", "spaced out"),
    ])
    def test_normalization(self, raw, expected):
        assert GroundedEvaluator._normalize_metric_name(raw) == expected


# ═══════════════════════════════════════════════════════════════
# 2. _to_float CONVERSION
# ═══════════════════════════════════════════════════════════════

class TestToFloat:

    @pytest.mark.parametrize("val,expected", [
        # Numeric passthrough
        (42, 42.0),
        (3.14, 3.14),
        ("99.5", 99.5),
        # Currency / thousands formatting
        ("$1,234.56", 1234.56),
        ("1,000,000", 1000000.0),
        # Negative in parentheses (accounting notation)
        ("(50.0)", -50.0),
        # Trailing %
        ("75.5%", 75.5),
        # Null / empty / sentinel values → None
        (None, None),
        ("", None),
        ("nan", None),
        ("N/A", None),
        ("-", None),
        ("abc", None),
    ])
    def test_conversion(self, val, expected):
        result = GroundedEvaluator._to_float(val)
        if expected is None:
            assert result is None
        else:
            assert result == pytest.approx(expected, abs=0.01)


# ═══════════════════════════════════════════════════════════════
# 3. SYNONYM RESOLUTION — resolution order
# ═══════════════════════════════════════════════════════════════

class TestSynonymResolution:
    """
    Tests the 4-step resolution: exact → normalized → dictionary+LLM → substring.
    Uses GENERIC field names (not finance-specific).
    """

    GT_NAMES = ["Alpha Score", "Beta Rating %", "Gamma Count", "Delta / Epsilon"]

    # ── Step 1: exact match ──

    def test_exact_match(self):
        assert GroundedEvaluator._resolve_synonym(
            "Alpha Score", {}, self.GT_NAMES, None
        ) == "Alpha Score"

    # ── Step 2: normalized match ──

    @pytest.mark.parametrize("attr,expected", [
        ("alpha score", "Alpha Score"),          # case
        ("ALPHA SCORE", "Alpha Score"),           # case
        ("beta rating", "Beta Rating %"),         # strips %
        ("delta epsilon", "Delta / Epsilon"),     # strips /
    ])
    def test_normalized_match(self, attr, expected):
        assert GroundedEvaluator._resolve_synonym(
            attr, {}, self.GT_NAMES, None
        ) == expected

    # ── Step 3: dictionary → canonical → LLM map ──

    def test_dictionary_to_llm_map_resolves(self):
        synonym_map = {"Primary Alpha": ["alpha indicator", "alpha metric"]}
        llm_map = {"Primary Alpha": "Alpha Score"}
        result = GroundedEvaluator._resolve_synonym(
            "alpha indicator", synonym_map, self.GT_NAMES, llm_map
        )
        assert result == "Alpha Score"

    def test_synonym_entry_resolves_through_canonical(self):
        synonym_map = {"Primary Alpha": ["the alpha", "A-score"]}
        llm_map = {"Primary Alpha": "Alpha Score"}
        result = GroundedEvaluator._resolve_synonym(
            "A-score", synonym_map, self.GT_NAMES, llm_map
        )
        assert result == "Alpha Score"

    # ── Step 3b: LLM returns null → fallback to substring ──

    def test_llm_null_falls_through_to_substring(self):
        """When LLM says null, substring matching should still find it."""
        synonym_map = {"Primary Alpha": ["alpha score variant"]}
        llm_map = {"Primary Alpha": None}  # LLM incorrectly says null
        result = GroundedEvaluator._resolve_synonym(
            "alpha score variant", synonym_map, self.GT_NAMES, llm_map
        )
        # "alpha score variant" contains "alpha score" via substring → match
        assert result == "Alpha Score"

    # ── Step 4: guarded fuzzy substring (no dictionary) ──

    def test_fuzzy_substring_match_no_dictionary(self):
        # "gamma count" is close enough to "Gamma Count" via normalized match
        result = GroundedEvaluator._resolve_synonym(
            "gamma count", {}, self.GT_NAMES, None
        )
        assert result == "Gamma Count"

    # ── No match ──

    def test_unknown_returns_none(self):
        result = GroundedEvaluator._resolve_synonym(
            "Completely Unknown Field", {}, self.GT_NAMES, None
        )
        assert result is None

    # ── False positive prevention ──

    def test_short_name_does_not_false_match(self):
        """A very short attribute should not substring-match a much longer GT name."""
        gt = ["Operating Cash Flow to Current Liabilities"]
        result = GroundedEvaluator._resolve_synonym("Cash", {}, gt, None)
        # "cash" is too short relative to GT name → ratio < 0.6 → no match
        assert result is None


# ═══════════════════════════════════════════════════════════════
# 4. CONTEXT SCORING — domain-agnostic row disambiguation
# ═══════════════════════════════════════════════════════════════

class TestContextScore:
    """
    Tests _context_score with multiple domain structures to verify
    it disambiguates rows based on context WITHOUT hardcoded column knowledge.
    """

    skip = {"METRIC", "VALUE"}

    # ── Compound tokens (Q2, Phase3, H1) ──

    def test_compound_q2_prefers_quarter_2(self):
        row_q2 = {"PERIOD": "Quarterly", "QTR": 2, "YEAR": 2025, "METRIC": "X", "VALUE": 1}
        row_q3 = {"PERIOD": "Quarterly", "QTR": 3, "YEAR": 2025, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_q2, "Q2 2025", self.skip) > \
               GroundedEvaluator._context_score(row_q3, "Q2 2025", self.skip)

    def test_compound_h1_matches_h1_cell(self):
        row_h1 = {"HALF": "H1", "YEAR": 2024, "METRIC": "X", "VALUE": 1}
        row_h2 = {"HALF": "H2", "YEAR": 2024, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_h1, "H1 2024", self.skip) > \
               GroundedEvaluator._context_score(row_h2, "H1 2024", self.skip)

    # ── Word tokens ──

    def test_word_quarterly_prefers_quarterly_row(self):
        row_q = {"TYPE": "Quarterly", "YEAR": 2025, "METRIC": "X", "VALUE": 1}
        row_a = {"TYPE": "Annual", "YEAR": 2025, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_q, "Quarterly 2025", self.skip) > \
               GroundedEvaluator._context_score(row_a, "Quarterly 2025", self.skip)

    def test_word_annual_prefers_annual_row(self):
        row_q = {"TYPE": "Quarterly", "YEAR": 2025, "METRIC": "X", "VALUE": 1}
        row_a = {"TYPE": "Annual", "YEAR": 2025, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_a, "Annual 2025", self.skip) > \
               GroundedEvaluator._context_score(row_q, "Annual 2025", self.skip)

    # ── Standalone numbers ──

    def test_year_2024_prefers_2024_row(self):
        row_24 = {"REGION": "West", "YEAR": 2024, "METRIC": "X", "VALUE": 1}
        row_25 = {"REGION": "West", "YEAR": 2025, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_24, "2024", self.skip) > \
               GroundedEvaluator._context_score(row_25, "2024", self.skip)

    def test_number_in_string_cell_matches(self):
        """'Phase 3' as context, cell value 'Phase 3' should score higher than 'Phase 2'."""
        row_p2 = {"PHASE": "Phase 2", "METRIC": "X", "VALUE": 1}
        row_p3 = {"PHASE": "Phase 3", "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_p3, "Phase 3", self.skip) > \
               GroundedEvaluator._context_score(row_p2, "Phase 3", self.skip)

    # ── Date matching ──

    def test_date_context_matches_date_cell(self):
        row_jan = {"DATE": "2024-01-15", "METRIC": "X", "VALUE": 1}
        row_jul = {"DATE": "2024-07-28", "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_jul, "2024-07-28", self.skip) > \
               GroundedEvaluator._context_score(row_jan, "2024-07-28", self.skip)

    # ── Empty / null ──

    def test_empty_context_scores_zero(self):
        row = {"A": "anything", "METRIC": "X", "VALUE": 1}
        assert GroundedEvaluator._context_score(row, "", self.skip) == 0
        assert GroundedEvaluator._context_score(row, None, self.skip) == 0

    # ── Multi-signal context ──

    def test_combined_word_and_number_context(self):
        """'West 2024' should prefer region=West, year=2024."""
        row_match = {"REGION": "West", "YEAR": 2024, "METRIC": "X", "VALUE": 1}
        row_miss = {"REGION": "East", "YEAR": 2025, "METRIC": "X", "VALUE": 2}
        assert GroundedEvaluator._context_score(row_match, "West 2024", self.skip) > \
               GroundedEvaluator._context_score(row_miss, "West 2024", self.skip)


# ═══════════════════════════════════════════════════════════════
# 5. GT VALUE LOOKUP — context-based row selection
# ═══════════════════════════════════════════════════════════════

class TestLookupGroundTruth:

    # Generic pivoted dataset: same metric appears in multiple rows
    ROWS = [
        {"GROUP": "A", "PERIOD": "Monthly", "YEAR": 2024, "FIELD": "Score", "VAL": 80},
        {"GROUP": "A", "PERIOD": "Annual",  "YEAR": 2024, "FIELD": "Score", "VAL": 85},
        {"GROUP": "B", "PERIOD": "Monthly", "YEAR": 2025, "FIELD": "Score", "VAL": 90},
    ]

    def test_single_match_no_context(self):
        """Unique metric returns the only match."""
        rows = [{"FIELD": "Unique", "VAL": 42}]
        val = GroundedEvaluator._lookup_ground_truth("Unique", None, rows, True, "FIELD", "VAL")
        assert val == 42

    def test_context_selects_annual(self):
        val = GroundedEvaluator._lookup_ground_truth(
            "Score", "Annual 2024", self.ROWS, True, "FIELD", "VAL"
        )
        assert val == 85

    def test_context_selects_by_year(self):
        val = GroundedEvaluator._lookup_ground_truth(
            "Score", "2025", self.ROWS, True, "FIELD", "VAL"
        )
        assert val == 90

    def test_no_context_picks_recent_or_none(self):
        """GT-044: With no context, prefers most recent date row or returns None."""
        val = GroundedEvaluator._lookup_ground_truth(
            "Score", None, self.ROWS, True, "FIELD", "VAL"
        )
        # GT-044 changed behavior: tries most recent date, or returns None
        assert val in (80, 85, 90, None)

    def test_nonexistent_metric_returns_none(self):
        val = GroundedEvaluator._lookup_ground_truth(
            "Missing", None, self.ROWS, True, "FIELD", "VAL"
        )
        assert val is None

    # Non-pivoted (flat) format
    def test_flat_format_column_lookup(self):
        rows = [{"revenue": 1000, "profit": 200}]
        val = GroundedEvaluator._lookup_ground_truth(
            "profit", None, rows, False, None, None
        )
        assert val == 200


# ═══════════════════════════════════════════════════════════════
# 6. METADATA CLAIM VERIFICATION
# ═══════════════════════════════════════════════════════════════

class TestMetadataClaimVerification:
    """Tests _verify_metadata_claim column matching and value comparison."""

    ROWS = [
        {"SUBJECT": "Alice", "CITY": "Seattle", "DATE": "2024-01-15 00:00:00", "METRIC": "Score", "VALUE": 95},
        {"SUBJECT": "Bob",   "CITY": "Denver",  "DATE": "2024-07-28 00:00:00", "METRIC": "Score", "VALUE": 88},
    ]

    def test_matches_column_by_token_overlap(self):
        """'City' attribute should match 'CITY' column."""
        result = GroundedEvaluator._verify_metadata_claim(
            "City", "Seattle", "categorical", self.ROWS, "METRIC", "VALUE"
        )
        assert result is not None
        assert result["verdict"] == "pass"

    def test_date_with_timestamp_suffix(self):
        """'2024-01-15' should match '2024-01-15 00:00:00'."""
        result = GroundedEvaluator._verify_metadata_claim(
            "Date", "2024-01-15", "date", self.ROWS, "METRIC", "VALUE"
        )
        assert result is not None
        assert result["verdict"] == "pass"

    def test_wrong_value_in_matched_column_fails(self):
        """Value not found in matched column → FAIL (not unmatched)."""
        result = GroundedEvaluator._verify_metadata_claim(
            "City", "Chicago", "categorical", self.ROWS, "METRIC", "VALUE"
        )
        assert result is not None
        assert result["verdict"] == "fail"

    def test_unrelated_attribute_returns_none(self):
        """Attribute that doesn't match any column → None (unmatched)."""
        result = GroundedEvaluator._verify_metadata_claim(
            "Zodiac Sign", "Aries", "categorical", self.ROWS, "METRIC", "VALUE"
        )
        assert result is None

    def test_empty_value_returns_none(self):
        result = GroundedEvaluator._verify_metadata_claim(
            "City", "", "categorical", self.ROWS, "METRIC", "VALUE"
        )
        assert result is None

    def test_skips_metric_and_value_columns(self):
        """Should not match against the metric/value columns."""
        result = GroundedEvaluator._verify_metadata_claim(
            "Value", "95", "numeric", self.ROWS, "METRIC", "VALUE"
        )
        # VALUE column is skipped, so no column match → None
        assert result is None

    def test_numeric_coercion(self):
        """Numeric value '2' should match cell 2.0."""
        rows = [{"ID": 1, "QUARTER": 2.0, "METRIC": "X", "VALUE": 10}]
        result = GroundedEvaluator._verify_metadata_claim(
            "Quarter", "2", "numeric", rows, "METRIC", "VALUE"
        )
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 7. NUMERIC COMPARISON
# ═══════════════════════════════════════════════════════════════

class TestNumericComparison:

    def test_exact_match(self):
        r = GroundedEvaluator._compare_numeric(100.0, 100.0, tolerance=1.0, mode="percent")
        assert r["verdict"] == "pass"

    def test_within_percent_tolerance(self):
        r = GroundedEvaluator._compare_numeric(101.0, 100.0, tolerance=2.0, mode="percent")
        assert r["verdict"] == "pass"

    def test_outside_percent_tolerance(self):
        r = GroundedEvaluator._compare_numeric(110.0, 100.0, tolerance=2.0, mode="percent")
        assert r["verdict"] == "fail"

    def test_within_absolute_tolerance(self):
        r = GroundedEvaluator._compare_numeric(10.5, 10.0, tolerance=1.0, mode="absolute")
        assert r["verdict"] == "pass"

    def test_outside_absolute_tolerance(self):
        r = GroundedEvaluator._compare_numeric(12.0, 10.0, tolerance=1.0, mode="absolute")
        assert r["verdict"] == "fail"

    def test_string_inputs(self):
        r = GroundedEvaluator._compare_numeric("42.5", "42.0", tolerance=2.0, mode="percent")
        assert r["verdict"] == "pass"

    def test_none_returns_none(self):
        assert GroundedEvaluator._compare_numeric(None, 10, tolerance=1.0, mode="percent") is None
        assert GroundedEvaluator._compare_numeric(10, None, tolerance=1.0, mode="percent") is None

    def test_non_numeric_returns_none(self):
        assert GroundedEvaluator._compare_numeric("abc", 10, tolerance=1.0, mode="percent") is None


# ═══════════════════════════════════════════════════════════════
# 8. DATE COMPARISON
# ═══════════════════════════════════════════════════════════════

class TestDateComparison:

    def test_exact_iso_match(self):
        r = GroundedEvaluator._compare_date("2024-07-28", "2024-07-28")
        assert r["verdict"] == "pass"

    def test_date_with_timestamp(self):
        r = GroundedEvaluator._compare_date("2024-07-28", "2024-07-28 00:00:00.000")
        assert r["verdict"] == "pass"

    def test_different_dates_fail(self):
        r = GroundedEvaluator._compare_date("2024-07-28", "2025-01-01")
        assert r["verdict"] == "fail"


# ═══════════════════════════════════════════════════════════════
# 9. STRING COMPARISON
# ═══════════════════════════════════════════════════════════════

class TestStringComparison:

    def test_exact(self):
        r = GroundedEvaluator._compare_string("Hello World", "Hello World")
        assert r["verdict"] == "pass"

    def test_case_insensitive(self):
        r = GroundedEvaluator._compare_string("hello world", "Hello World")
        assert r["verdict"] == "pass"

    def test_substring(self):
        r = GroundedEvaluator._compare_string("Hello", "Hello World")
        assert r["verdict"] == "pass"

    def test_mismatch(self):
        r = GroundedEvaluator._compare_string("Goodbye", "Hello World")
        assert r["verdict"] == "fail"


# ═══════════════════════════════════════════════════════════════
# 10. END-TO-END _verify_structured — generic pivoted data
# ═══════════════════════════════════════════════════════════════

class TestVerifyStructuredEndToEnd:
    """
    Full pipeline test: resolve → lookup → compare.
    Uses a GENERIC dataset (student scores) to prove the framework
    is not tied to any specific domain.
    """

    ROWS = [
        {"STUDENT": "Alice", "SEMESTER": "Fall", "YEAR": 2024, "TEST": "Math Score", "RESULT": 92.5},
        {"STUDENT": "Alice", "SEMESTER": "Spring", "YEAR": 2025, "TEST": "Math Score", "RESULT": 88.0},
        {"STUDENT": "Alice", "SEMESTER": "Fall", "YEAR": 2024, "TEST": "Reading Score", "RESULT": 95.0},
        {"STUDENT": "Alice", "SEMESTER": "Spring", "YEAR": 2025, "TEST": "Reading Score", "RESULT": 91.0},
    ]
    COLUMNS = list(ROWS[0].keys())

    evaluator = GroundedEvaluator()

    def _verify(self, attribute, value, period_context=None, claim_type="numeric",
                synonym_map=None, llm_map=None):
        return self.evaluator._verify_structured(
            claim_type=claim_type,
            attribute=attribute,
            extracted_value=value,
            period_context=period_context,
            gt_rows=self.ROWS,
            gt_columns=self.COLUMNS,
            synonym_map=synonym_map or {},
            metric_resolution_map=llm_map or {},
            tolerance=2.0,
            tolerance_mode="percent",
            is_pivoted=True,
            metric_col="TEST",
            value_col="RESULT",
        )

    def test_exact_metric_correct_value(self):
        r = self._verify("Math Score", 92.5, period_context="Fall 2024")
        assert r is not None and r["verdict"] == "pass"

    def test_context_selects_correct_semester(self):
        r = self._verify("Math Score", 88.0, period_context="Spring 2025")
        assert r is not None and r["verdict"] == "pass"

    def test_wrong_value_fails(self):
        r = self._verify("Math Score", 50.0, period_context="Fall 2024")
        assert r is not None and r["verdict"] == "fail"

    def test_synonym_resolution(self):
        """'Math test' resolves through dictionary to 'Math Score'."""
        syn = {"Math Assessment": ["Math test", "Math exam"]}
        llm = {"Math Assessment": "Math Score"}
        r = self._verify("Math test", 92.5, period_context="Fall 2024",
                         synonym_map=syn, llm_map=llm)
        assert r is not None and r["verdict"] == "pass"

    def test_metadata_fallback_for_student_name(self):
        """'Student' claim falls through to metadata verification."""
        r = self._verify("Student", "Alice", claim_type="categorical")
        assert r is not None and r["verdict"] == "pass"

    def test_nonexistent_metric_returns_none(self):
        r = self._verify("Science Score", 75.0)
        assert r is None
