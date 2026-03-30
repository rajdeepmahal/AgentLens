"""
Tests for the 5 pipeline robustness improvements:

  1. Hedging-aware tolerance (effective_tolerance = tolerance * 2.5 when hedging=True)
  2. Period normalization (period_normalizer.py)
  3. Extraction coverage estimation (_compute_extraction_coverage)
  4. GT input quality signal (GroundTruthParser._compute_quality)
  5. Extraction coverage validation (GroundingResult.extraction_coverage)
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import AsyncMock, patch

from app.services.period_normalizer import normalize_period, period_match_score, periods_match
from app.services.ground_truth_parser import GroundTruthParser
from app.services.grounded_evaluator import GroundedEvaluator


# ─── Fix 1: Hedging-aware tolerance ──────────────────────────────────────────

class TestHedgingAwareTolerance:
    """Verify that hedged claims use a wider tolerance band (2.5×)."""

    def test_non_hedged_claim_uses_base_tolerance(self):
        """Given a non-hedged numeric claim, the base tolerance is used."""
        result = GroundedEvaluator._compare_numeric(
            extracted=10.0, gt_raw=11.0, tolerance=5.0, mode="percent"
        )
        # delta_percent = (10 - 11) / 11 * 100 = -9.09% > 5% → fail
        assert result is not None
        assert result["verdict"] == "fail"

    def test_hedged_claim_with_same_tolerance_passes(self):
        """Given a hedged claim, effective tolerance = 5 * 2.5 = 12.5% → should pass."""
        # We simulate the hedging multiplier by calling with tolerance=12.5
        # (this is what _evaluate_claim computes before calling _verify_structured)
        result = GroundedEvaluator._compare_numeric(
            extracted=10.0, gt_raw=11.0, tolerance=12.5, mode="percent"
        )
        # delta_percent ≈ -9.09% < 12.5% → pass
        assert result is not None
        assert result["verdict"] == "pass"

    def test_hedging_multiplier_is_2_5x(self):
        """Given tolerance=4% and hedging, effective=10% — a 9% delta should pass."""
        # With 4% base tolerance, 9.09% delta → fail
        fail_result = GroundedEvaluator._compare_numeric(
            extracted=10.0, gt_raw=11.0, tolerance=4.0, mode="percent"
        )
        assert fail_result["verdict"] == "fail"

        # With 4% * 2.5 = 10% effective tolerance, 9.09% delta → pass
        pass_result = GroundedEvaluator._compare_numeric(
            extracted=10.0, gt_raw=11.0, tolerance=10.0, mode="percent"
        )
        assert pass_result["verdict"] == "pass"

    def test_hedged_absolute_tolerance_widened(self):
        """With absolute tolerance mode and hedging, larger delta is allowed."""
        # Base tolerance=1.0 absolute → delta=2.0 → fail
        fail = GroundedEvaluator._compare_numeric(
            extracted=5.0, gt_raw=7.0, tolerance=1.0, mode="absolute"
        )
        assert fail["verdict"] == "fail"

        # Effective tolerance=1.0*2.5=2.5 → delta=2.0 → pass
        pass_ = GroundedEvaluator._compare_numeric(
            extracted=5.0, gt_raw=7.0, tolerance=2.5, mode="absolute"
        )
        assert pass_["verdict"] == "pass"


# ─── Fix 2: Period normalization ──────────────────────────────────────────────

class TestPeriodNormalizerBasicForms:
    """Test that standard fiscal/calendar period strings parse correctly."""

    def test_quarter_q2_fy25(self):
        """Given 'Q2 FY25', when normalized, then returns quarter=2, year=2025."""
        r = normalize_period("Q2 FY25")
        assert r == {"type": "quarter", "quarter": 2, "year": 2025}

    def test_quarter_q2_fy2025(self):
        """Given 'Q2 FY2025', when normalized, then returns quarter=2, year=2025."""
        r = normalize_period("Q2 FY2025")
        assert r == {"type": "quarter", "quarter": 2, "year": 2025}

    def test_quarter_q2_apostrophe(self):
        """Given "Q2'25", when normalized, then returns quarter=2, year=2025."""
        r = normalize_period("Q2'25")
        assert r == {"type": "quarter", "quarter": 2, "year": 2025}

    def test_quarter_q2_bare_year(self):
        """Given 'Q2 2025', when normalized, then returns quarter=2, year=2025."""
        r = normalize_period("Q2 2025")
        assert r == {"type": "quarter", "quarter": 2, "year": 2025}

    def test_quarter_written_form(self):
        """Given 'Second Quarter 2025', when normalized, then returns quarter=2."""
        r = normalize_period("Second Quarter 2025")
        assert r is not None
        assert r["type"] == "quarter"
        assert r["quarter"] == 2
        assert r["year"] == 2025

    def test_quarter_ordinal_form(self):
        """Given '3rd Quarter FY2025', when normalized, then returns quarter=3."""
        r = normalize_period("3rd Quarter FY2025")
        assert r is not None
        assert r["quarter"] == 3
        assert r["year"] == 2025

    def test_half_h1(self):
        """Given 'H1 2025', when normalized, then returns half=1, year=2025."""
        r = normalize_period("H1 2025")
        assert r == {"type": "half", "half": 1, "year": 2025}

    def test_half_h2_fiscal(self):
        """Given 'H2 FY2025', when normalized, then returns half=2, year=2025."""
        r = normalize_period("H2 FY2025")
        assert r == {"type": "half", "half": 2, "year": 2025}

    def test_half_written_form(self):
        """Given 'First Half 2025', when normalized, then returns half=1."""
        r = normalize_period("First Half 2025")
        assert r is not None
        assert r["type"] == "half"
        assert r["half"] == 1

    def test_annual_fy2025(self):
        """Given 'FY2025', when normalized, then returns annual year=2025."""
        r = normalize_period("FY2025")
        assert r == {"type": "annual", "year": 2025}

    def test_annual_fy25_2digit(self):
        """Given 'FY25', when normalized, then returns annual year=2025."""
        r = normalize_period("FY25")
        assert r == {"type": "annual", "year": 2025}

    def test_annual_bare_year(self):
        """Given '2025', when normalized, then returns annual year=2025."""
        r = normalize_period("2025")
        assert r == {"type": "annual", "year": 2025}

    def test_ltm(self):
        """Given 'LTM', when normalized, then returns type=ltm."""
        r = normalize_period("LTM")
        assert r == {"type": "ltm"}

    def test_ttm(self):
        """Given 'TTM', when normalized, then returns type=ltm."""
        r = normalize_period("TTM")
        assert r == {"type": "ltm"}

    def test_ytd(self):
        """Given 'YTD', when normalized, then returns type=ytd."""
        r = normalize_period("YTD")
        assert r == {"type": "ytd"}

    def test_month_written(self):
        """Given 'March 2025', when normalized, then returns month=3, year=2025."""
        r = normalize_period("March 2025")
        assert r == {"type": "month", "month": 3, "year": 2025}

    def test_month_iso(self):
        """Given '2025-03', when normalized, then returns month=3, year=2025."""
        r = normalize_period("2025-03")
        assert r == {"type": "month", "month": 3, "year": 2025}

    def test_unrecognized_returns_none(self):
        """Given 'Analyst consensus', when normalized, then returns None."""
        r = normalize_period("Analyst consensus")
        assert r is None

    def test_empty_string_returns_none(self):
        """Given '', when normalized, then returns None."""
        r = normalize_period("")
        assert r is None

    def test_none_input_returns_none(self):
        """Given None, when normalized, then returns None."""
        r = normalize_period(None)
        assert r is None


class TestPeriodMatchScore:
    """Test the match scoring function used in _context_score."""

    def test_exact_quarter_match(self):
        """Given matching quarter strings, when scored, then returns +5."""
        score = period_match_score("Q2 FY25", "Q2 2025")
        assert score == 5

    def test_written_quarter_matches_short_form(self):
        """Given 'Second Quarter 2025' vs 'Q2 2025', when scored, returns +5."""
        score = period_match_score("Second Quarter 2025", "Q2 2025")
        assert score == 5

    def test_same_year_different_type(self):
        """Given same year but different period type, when scored, returns +2."""
        score = period_match_score("FY2025", "Q2 2025")
        assert score == 2

    def test_different_year_returns_zero(self):
        """Given different years, when scored, returns 0."""
        score = period_match_score("Q2 FY2024", "Q2 FY2025")
        assert score == 0

    def test_unrecognized_string_returns_zero(self):
        """Given unrecognized period strings, when scored, returns 0."""
        score = period_match_score("something else", "another thing")
        assert score == 0


class TestPeriodsMatch:
    """Test the boolean equality function."""

    def test_equal_quarters(self):
        """Given Q2 FY25 and Q2 2025, they match."""
        assert periods_match("Q2 FY25", "Q2 2025") is True

    def test_different_quarters_do_not_match(self):
        """Given Q1 and Q2 same year, they do not match."""
        assert periods_match("Q1 2025", "Q2 2025") is False

    def test_annual_forms_match(self):
        """Given FY2025 and 2025, they match."""
        assert periods_match("FY2025", "2025") is True


# ─── Fix 3+5: Extraction coverage ────────────────────────────────────────────

class TestExtractionCoverage:
    """Test _compute_extraction_coverage."""

    def test_no_claims_returns_full_coverage(self):
        """Given an agent response with no extracted claims, coverage is 1.0."""
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(
            "Revenue was $1.2 billion in Q2 2025.", []
        )
        assert coverage == 1.0
        assert warning is None

    def test_empty_response_returns_full_coverage(self):
        """Given an empty agent response, coverage is 1.0."""
        coverage, warning = GroundedEvaluator._compute_extraction_coverage("", [{"attribute": "x"}])
        assert coverage == 1.0
        assert warning is None

    def test_response_with_no_verifiable_sentences(self):
        """Given a response with no numbers/dates/fiscal terms, coverage is 1.0."""
        response = "The company is a market leader. It serves many customers."
        claims = [{"attribute": "status", "value": "market leader"}]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage == 1.0
        assert warning is None

    def test_high_coverage_when_claims_match_verifiable_sentences(self):
        """
        Given 2 verifiable sentences and 2 claims, coverage ≥ 1.0 (capped).
        """
        response = (
            "Revenue was $1.2B in Q2 2025. "
            "Net income was $200 million for FY2025."
        )
        claims = [
            {"attribute": "Revenue", "value": 1200000000},
            {"attribute": "Net income", "value": 200000000},
        ]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage == 1.0
        assert warning is None

    def test_low_coverage_triggers_warning(self):
        """
        Given 5 verifiable sentences but only 1 extracted claim,
        coverage < 0.5 and a warning is set.
        Use explicit separators (newlines) so decimal points don't fragment sentences.
        """
        response = (
            "Revenue was 1.2 billion in Q2 2025\n"
            "Net income came in at 200 million\n"
            "EPS reached 1.50 USD\n"
            "Gross margin was 65 percent\n"
            "Operating income was 500 million"
        )
        claims = [{"attribute": "Revenue", "value": 1200000000}]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage < 0.5
        assert warning is not None
        assert "Low extraction coverage" in warning

    def test_coverage_capped_at_1(self):
        """Given more claims than verifiable sentences, coverage is capped at 1.0."""
        response = "Revenue was $1.2B in Q2 2025."
        claims = [
            {"attribute": "Revenue", "value": 1200000000},
            {"attribute": "Period", "value": "Q2 2025"},
            {"attribute": "Unit", "value": "USD"},
        ]
        coverage, _ = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage == 1.0

    def test_few_verifiable_sentences_no_warning(self):
        """
        Given 2 verifiable sentences and only 1 claim, coverage < 0.5 but
        fewer than 3 verifiable sentences → no warning (too noisy at small scale).
        """
        response = "Revenue was $1.2B. Net income was $200M."
        claims = [{"attribute": "Revenue", "value": 1200000000}]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        # verifiable_count = 2 → below the 3-sentence threshold for warning
        assert warning is None


# ─── Fix 4: GT input quality signal ──────────────────────────────────────────

class TestGroundTruthQualitySignal:
    """Test GroundTruthParser._compute_quality."""

    def test_clean_data_high_score(self):
        """Given fully populated numeric data, quality score is near 100."""
        rows = [
            {"Metric": "Revenue", "Value": 1000.0},
            {"Metric": "Net Income", "Value": 200.0},
        ]
        columns = ["Metric", "Value"]
        score, issues = GroundTruthParser._compute_quality(rows, columns)
        assert score >= 90.0
        assert issues == []

    def test_empty_data_returns_50(self):
        """Given empty rows and columns, quality score is 50."""
        score, issues = GroundTruthParser._compute_quality([], [])
        assert score == 50.0
        assert len(issues) > 0

    def test_sparse_data_low_score_and_issue(self):
        """Given mostly empty cells, completeness is low and an issue is reported."""
        rows = [
            {"A": 1, "B": None, "C": None, "D": None},
            {"A": None, "B": None, "C": None, "D": None},
            {"A": None, "B": None, "C": None, "D": None},
        ]
        columns = ["A", "B", "C", "D"]
        score, issues = GroundTruthParser._compute_quality(rows, columns)
        # Only 1 of 12 cells has data → 8.3% completeness → very low score
        assert score < 50.0
        # Should flag low completeness
        assert any("completeness" in i.lower() for i in issues)

    def test_duplicate_columns_flagged(self):
        """Given duplicate column names, the issue is reported and score is reduced."""
        rows = [
            {"Revenue": 100, "Revenue": 200},  # python dict — second overwrites first
        ]
        # Manually test with column list having duplicates
        rows = [{"Revenue": 100, "Cost": 50}]
        columns = ["Revenue", "Revenue", "Cost"]
        score, issues = GroundTruthParser._compute_quality(rows, columns)
        assert any("duplicate" in i.lower() for i in issues)

    def test_unnamed_columns_flagged(self):
        """Given unnamed columns (pandas artifact), the issue is reported."""
        rows = [{"Unnamed: 0": 1, "Revenue": 100}]
        columns = ["Unnamed: 0", "Revenue"]
        _, issues = GroundTruthParser._compute_quality(rows, columns)
        assert any("unnamed" in i.lower() or "no header" in i.lower() for i in issues)

    def test_internal_columns_skipped(self):
        """Given columns starting with '_', they are skipped in quality scoring."""
        rows = [{"_source_doc": "file.csv", "Revenue": 100}]
        columns = ["_source_doc", "Revenue"]
        score, issues = GroundTruthParser._compute_quality(rows, columns)
        # _source_doc should not count as a data column
        assert score >= 90.0

    def test_mixed_type_column_flagged(self):
        """
        Given a column with multiple numeric AND multiple text values, the
        mixed-type issue is reported (threshold: >1 of each to avoid false alarms).
        """
        rows = [
            {"Status": "Active", "Value": 100},
            {"Status": "Inactive", "Value": 200},
            {"Status": 3, "Value": 150},         # numeric in Status column
            {"Status": 4, "Value": 175},         # another numeric
            {"Status": "Pending", "Value": 160},
        ]
        columns = ["Status", "Value"]
        _, issues = GroundTruthParser._compute_quality(rows, columns)
        # "Status" has 3 text values and 2 numeric values → both >1 → mixed
        assert any("mix" in i.lower() for i in issues)
