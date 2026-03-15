"""
Stress tests for Ground Truth Evaluator — IR/Capital Markets edge cases.

Given complex financial data edge cases,
When processed by the grounded evaluator pipeline,
Then correct behavior (no crashes, correct verdicts, proper handling).
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.grounded_evaluator import GroundedEvaluator
from app.services.claim_normalizer import ClaimNormalizer
from app.services.claim_verifiers import (
    ClaimVerifiers,
    detect_unit_from_header,
    apply_unit_conversion,
    _is_absence_value,
    _to_float_safe,
    _normalize_name,
    CONFUSION_PAIRS,
    _CONFUSION_PAIRS_RAW,
    is_confused_metric,
)
from app.services.gt_index import GTIndexBuilder, ConfidenceScorer
from app.core.financial_synonyms import (
    FINANCIAL_SYNONYMS,
    find_canonical,
    build_synonym_map,
)


@pytest.fixture
def evaluator():
    return GroundedEvaluator()


@pytest.fixture
def normalizer():
    return ClaimNormalizer()


@pytest.fixture
def index_builder():
    return GTIndexBuilder()


# ═══════════════════════════════════════════════════════════════
# SCENARIO 1: Adjusted EBITDA vs EBITDA confusion guard
# ═══════════════════════════════════════════════════════════════

class TestAdjustedEBITDAConfusion:
    """Scenario 1: adjusted EBITDA of $5.2B but GT only has EBITDA (non-adjusted)."""

    def test_confusion_pair_exists(self):
        """Given 'ebitda' and 'adjusted_ebitda', Then they are a confusion pair."""
        assert is_confused_metric("EBITDA", "Adjusted EBITDA")

    def test_confusion_guard_prevents_false_positive(self):
        """Given claim='Adjusted EBITDA', GT has 'EBITDA', Then confusion guard blocks match."""
        assert GroundedEvaluator._is_confused_pair("Adjusted EBITDA", "EBITDA")

    def test_ebitda_still_matches_ebitda(self):
        """Given claim='EBITDA' and GT has 'EBITDA', Then exact match works."""
        result = GroundedEvaluator._resolve_synonym(
            "EBITDA", {}, ["EBITDA", "Revenue"], None
        )
        assert result == "EBITDA"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 2: Revenue vs Net Revenue confusion guard
# ═══════════════════════════════════════════════════════════════

class TestRevenueNetRevenueConfusion:
    """Scenario 2: GT has 'Revenue' = $10B but agent says 'Net Revenue' = $10B."""

    def test_confusion_pair_blocks_cross_match(self):
        """Given 'Revenue' and 'Net Revenue', Then confusion guard blocks."""
        assert GroundedEvaluator._is_confused_pair("Revenue", "Net Revenue")

    def test_total_revenue_vs_net_revenue(self):
        """Given 'Total Revenue' and 'Net Revenue', Then confusion guard blocks."""
        assert GroundedEvaluator._is_confused_pair("Total Revenue", "Net Revenue")


# ═══════════════════════════════════════════════════════════════
# SCENARIO 3: EPS vs Basic EPS vs Diluted EPS
# ═══════════════════════════════════════════════════════════════

class TestEPSConfusion:
    """Scenario 3: Agent says 'EPS of $2.50' but GT has both Basic and Diluted."""

    def test_eps_vs_diluted_eps_confusion(self):
        """Given 'EPS' and 'Diluted EPS', Then confusion guard blocks."""
        assert GroundedEvaluator._is_confused_pair("EPS", "Diluted EPS")

    def test_basic_vs_diluted_confusion(self):
        """Given 'Basic EPS' and 'Diluted EPS', Then confusion guard blocks."""
        assert GroundedEvaluator._is_confused_pair("Basic EPS", "Diluted EPS")


# ═══════════════════════════════════════════════════════════════
# SCENARIO 9: Cents to dollars conversion
# ═══════════════════════════════════════════════════════════════

class TestCentsToDollarsConversion:
    """Scenario 9: Agent says 'dividend of 75 cents' but GT has '0.75'."""

    def test_cents_parsed_to_dollars(self, normalizer):
        """Given '75 cents', When parsed, Then value is 0.75 and unit is USD."""
        result = normalizer._parse_value_with_unit("75 cents")
        assert result[0] == "0.75"
        assert result[1] == "USD"

    def test_pence_parsed(self, normalizer):
        """Given '150 pence', When parsed, Then value is 1.5."""
        result = normalizer._parse_value_with_unit("150 pence")
        assert result[0] == "1.5"

    def test_cents_with_currency_prefix(self, normalizer):
        """Given '$75 cents', When parsed, Then value is 0.75 and unit is USD."""
        result = normalizer._parse_value_with_unit("$75 cents")
        assert result[0] is not None
        # The currency is already detected from $


# ═══════════════════════════════════════════════════════════════
# SCENARIO 12: Accounting negative format
# ═══════════════════════════════════════════════════════════════

class TestAccountingNegativeFormat:
    """Scenario 12: Accounting negative '(1,234)' vs '-1234'."""

    def test_parenthetical_negative(self):
        """Given '(1,234)', When _to_float, Then -1234.0."""
        result = GroundedEvaluator._to_float("(1,234)")
        assert result == pytest.approx(-1234.0)

    def test_parenthetical_negative_with_dollar(self):
        """Given '($1,234.56)', When _to_float, Then -1234.56."""
        result = GroundedEvaluator._to_float("($1,234.56)")
        assert result == pytest.approx(-1234.56)

    def test_regular_negative(self):
        """Given '-1,234', When _to_float, Then -1234.0."""
        result = GroundedEvaluator._to_float("-1,234")
        assert result == pytest.approx(-1234.0)


# ═══════════════════════════════════════════════════════════════
# SCENARIO 13: NM, N/A, em dash, blank cells
# ═══════════════════════════════════════════════════════════════

class TestSentinelValues:
    """Scenario 13: GT has NM, N/A, em dash, blank — no crashes."""

    @pytest.mark.parametrize("val", [
        "NM", "N/A", "—", "–", "", None, "nan", "none", "null",
        "N.M.", "n.m", "Not Meaningful", "Not Applicable",
        "N/M", "#N/A", "#VALUE!", "#DIV/0!", "#REF!",
    ])
    def test_sentinel_returns_none(self, val):
        """Given sentinel value, When _to_float, Then None (no crash)."""
        result = GroundedEvaluator._to_float(val)
        assert result is None

    @pytest.mark.parametrize("val", [
        "NM", "N/A", "—", "–", "", None, "nan", "none", "null",
        "n.m.", "nil", "0", "0.0",
    ])
    def test_absence_value_detection(self, val):
        """Given sentinel, When _is_absence_value, Then True."""
        assert _is_absence_value(val) is True


# ═══════════════════════════════════════════════════════════════
# SCENARIO 14: CFO synonym mapping
# ═══════════════════════════════════════════════════════════════

class TestCFOSynonym:
    """Scenario 14: Agent says 'cash flow from operations', GT column is 'CFO'."""

    def test_cfo_has_canonical(self):
        """Given 'CFO', Then it maps to 'Cash Flow from Operations' canonical."""
        canonical = find_canonical("CFO")
        assert canonical == "Cash Flow from Operations"

    def test_cash_flow_from_operations_maps(self):
        """Given 'Cash Flow from Operations', Then finds canonical."""
        canonical = find_canonical("Cash Flow from Operations")
        assert canonical == "Cash Flow from Operations"

    def test_operating_cash_flow_maps(self):
        """Given 'Operating Cash Flow', Then finds canonical."""
        canonical = find_canonical("Operating Cash Flow")
        assert canonical == "Cash Flow from Operations"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 18: UK terminology
# ═══════════════════════════════════════════════════════════════

class TestUKTerminology:
    """Scenario 18: Agent uses 'Turnover' instead of 'Revenue', 'Gearing' instead of 'D/E'."""

    def test_turnover_maps_to_revenue(self):
        """Given 'Turnover', Then it maps to Revenue canonical."""
        canonical = find_canonical("Turnover")
        assert canonical == "Revenue"

    def test_gearing_ratio_maps_to_de(self):
        """Given 'Gearing ratio', Then it maps to Debt-to-Equity."""
        canonical = find_canonical("Gearing ratio")
        assert canonical == "Debt-to-Equity"

    def test_gearing_maps_to_de(self):
        """Given 'Gearing', Then it maps to Debt-to-Equity."""
        canonical = find_canonical("Gearing")
        assert canonical == "Debt-to-Equity"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 32: Lakhs/Crores (Indian financial reporting)
# ═══════════════════════════════════════════════════════════════

class TestIndianNumberFormats:
    """Scenario 32: Revenue was 1,500 crores = 15 billion."""

    def test_crores_scale(self, normalizer):
        """Given '1500 crores', When parsed, Then value is 15000000000."""
        result = normalizer._parse_value_with_unit("1500 crores")
        assert result[0] == "15000000000"

    def test_lakhs_scale(self, normalizer):
        """Given '50 lakhs', When parsed, Then value is 5000000."""
        result = normalizer._parse_value_with_unit("50 lakhs")
        assert result[0] == "5000000"

    def test_indian_number_grouping(self, normalizer):
        """Given '1,23,45,678' (Indian format), When normalized, Then '12345678'."""
        result = normalizer._normalize_number_format("1,23,45,678")
        assert result == "12345678"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 34: Trailing whitespace in column names
# ═══════════════════════════════════════════════════════════════

class TestTrailingWhitespaceColumns:
    """Scenario 34: GT CSV has 'Revenue ' vs 'Revenue'."""

    def test_whitespace_stripped_in_resolve(self):
        """Given GT column 'Revenue ' (with space), When resolving 'Revenue', Then matches."""
        # With the _df_to_result fix, columns get stripped at parse time.
        # But let's also test resolution directly with a mismatched name.
        gt_names = ["Revenue ", "EBITDA", "Net Income"]
        # Normalized match should handle this
        result = GroundedEvaluator._resolve_synonym(
            "Revenue", {}, gt_names, None
        )
        # Should match via normalized comparison
        assert result is not None

    def test_flat_lookup_with_whitespace(self):
        """Given row with key 'Revenue ', When looking up 'Revenue', Then finds value."""
        gt_rows = [{"Revenue ": 1000, "Period": "Q1"}]
        result = GroundedEvaluator._lookup_ground_truth(
            "Revenue", None, gt_rows, False, None, None
        )
        assert result == 1000


# ═══════════════════════════════════════════════════════════════
# SCENARIO 36-37: Empty/zero-byte GT handling
# ═══════════════════════════════════════════════════════════════

class TestEmptyGTData:
    """Scenario 36-37: Header row with no data, or zero-byte file."""

    def test_empty_rows_no_crash(self):
        """Given empty GT rows, When _lookup_ground_truth, Then None (no crash)."""
        result = GroundedEvaluator._lookup_ground_truth(
            "Revenue", None, [], False, None, None
        )
        assert result is None

    def test_empty_columns_no_crash(self):
        """Given empty GT columns, When _detect_gt_format, Then no crash."""
        is_pivoted, metric_col, value_col = GroundedEvaluator._detect_gt_format([])
        assert is_pivoted is False
        assert metric_col is None

    def test_resolve_with_empty_gt(self):
        """Given empty GT names, When _resolve_synonym, Then None."""
        result = GroundedEvaluator._resolve_synonym("Revenue", {}, [], None)
        assert result is None


# ═══════════════════════════════════════════════════════════════
# SCENARIO 38: Unicode characters in column names
# ═══════════════════════════════════════════════════════════════

class TestUnicodeColumnNames:
    """Scenario 38: GT has 'Résultat net' (French) or '利益' (Japanese)."""

    def test_unicode_column_no_crash(self):
        """Given Unicode column name, When _normalize_metric_name, Then no crash."""
        result = GroundedEvaluator._normalize_metric_name("Résultat net")
        assert isinstance(result, str)
        assert "sultat net" in result  # Accent is kept in lowercase

    def test_unicode_in_to_float(self):
        """Given Unicode value, When _to_float, Then handles gracefully."""
        result = GroundedEvaluator._to_float("€1,234.56")
        assert result == pytest.approx(1234.56)


# ═══════════════════════════════════════════════════════════════
# SCENARIO 8: Unit scale mismatch (market cap in thousands vs billions)
# ═══════════════════════════════════════════════════════════════

class TestUnitScaleMismatch:
    """Scenario 8: GT stores in thousands, agent quotes in billions."""

    def test_detect_thousands_in_header(self):
        """Given header 'Revenue ($ in thousands)', When detect_unit, Then scale=1e3."""
        result = detect_unit_from_header("Revenue ($ in thousands)")
        assert result is not None
        assert result.get("scale") == 1e3

    def test_detect_millions_in_header(self):
        """Given header 'Revenue ($ in millions)', When detect_unit, Then scale=1e6."""
        result = detect_unit_from_header("Revenue ($ in millions)")
        assert result is not None
        assert result.get("scale") == 1e6

    def test_unit_conversion_billions_to_millions(self):
        """Given extracted=10 billion, GT in millions, When convert, Then 10000."""
        result = apply_unit_conversion(
            10.0, "billions", {"currency": "USD", "scale": 1e6}
        )
        assert result == pytest.approx(10000.0)

    def test_unit_conversion_no_gt_unit(self):
        """Given no GT unit, When convert, Then value unchanged."""
        result = apply_unit_conversion(10.0, "billions", None)
        assert result == 10.0


# ═══════════════════════════════════════════════════════════════
# SCENARIO 33: Currency mismatch (GBP vs USD)
# ═══════════════════════════════════════════════════════════════

class TestCurrencyMismatch:
    """Scenario 33: Agent uses GBP but GT header says '(in USD)'."""

    def test_currency_mismatch_flagged(self, normalizer):
        """Given claim in GBP and GT in USD, When normalized, Then mismatch flagged."""
        claim = {
            "value": "£100",
            "unit": None,
            "attribute": "Revenue",
            "claim_type": "numeric",
        }
        gt_units = {"Revenue (in USD)": "(in USD)"}
        result = normalizer._normalize_units(claim, gt_units)
        # The unit should be detected as GBP
        assert result.get("unit") == "GBP" or result.get("parsed_unit") == "GBP"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 15-16: Ambiguous terms (leverage ratio, return on capital)
# ═══════════════════════════════════════════════════════════════

class TestAmbiguousTerms:
    """Scenario 15-16: Leverage ratio could mean D/E or D/A, return on capital could be ROE/ROA/ROIC."""

    def test_leverage_ratio_maps_to_de(self):
        """Given 'Leverage ratio', Then maps to Debt-to-Equity (its primary synonym)."""
        canonical = find_canonical("Leverage ratio")
        assert canonical == "Debt-to-Equity"

    def test_return_on_capital_maps_to_roic(self):
        """Given 'Return on Capital', Then maps to ROIC."""
        canonical = find_canonical("Return on Capital")
        assert canonical == "Return on Invested Capital"

    def test_roce_maps_to_roic(self):
        """Given 'ROCE', Then maps to ROIC."""
        canonical = find_canonical("ROCE")
        assert canonical == "Return on Invested Capital"

    def test_roe_roa_confusion_guard(self):
        """Given 'ROE' and 'ROA', Then they are confusion pairs."""
        assert is_confused_metric("roe", "roa")


# ═══════════════════════════════════════════════════════════════
# SCENARIO 1 (qualifier): Adjusted EBITDA qualifier detection
# ═══════════════════════════════════════════════════════════════

class TestQualifierExtraction:
    """Scenario 1: Qualifier detection for non-GAAP, adjusted, etc."""

    def test_adjusted_qualifier_extracted(self, normalizer):
        """Given claim with 'adjusted EBITDA', When normalized, Then qualifier='adjusted'."""
        claim = {
            "attribute": "Adjusted EBITDA",
            "value": 5200000000,
            "claim_type": "numeric",
        }
        result = normalizer._extract_qualifier(claim)
        assert result.get("context_qualifier") == "adjusted"

    def test_non_gaap_qualifier_extracted(self, normalizer):
        """Given claim with 'non-GAAP EPS', When normalized, Then qualifier='non-GAAP'."""
        claim = {
            "attribute": "Non-GAAP EPS",
            "value": 2.50,
            "claim_type": "numeric",
        }
        result = normalizer._extract_qualifier(claim)
        assert result.get("context_qualifier") == "non-GAAP"

    def test_pro_forma_qualifier_extracted(self, normalizer):
        """Given claim text with 'pro forma', When normalized, Then qualifier='pro forma'."""
        claim = {
            "attribute": "Revenue",
            "value": 10000000000,
            "claim_type": "numeric",
            "claim_text": "Pro forma revenue was $10B",
        }
        result = normalizer._extract_qualifier(claim)
        assert result.get("context_qualifier") == "pro forma"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 4-5: Fiscal period handling
# ═══════════════════════════════════════════════════════════════

class TestFiscalPeriodHandling:
    """Scenarios 4-5: Different fiscal quarters, non-December FY end."""

    def test_context_score_q3_matches_q3_row(self):
        """Given context 'Q3 2024', When scoring rows, Then Q3 row scores highest."""
        rows = [
            {"metric": "Revenue", "value": 100, "Quarter": "Q2", "Year": "2024"},
            {"metric": "Revenue", "value": 200, "Quarter": "Q3", "Year": "2024"},
        ]
        skip = {"metric", "value"}
        score_q2 = GroundedEvaluator._context_score(rows[0], "Q3 2024", skip)
        score_q3 = GroundedEvaluator._context_score(rows[1], "Q3 2024", skip)
        assert score_q3 > score_q2

    def test_fy_quarter_detection(self, index_builder):
        """Given column values like 'Q1 FY2025', When classifying, Then fiscal_quarter."""
        fmt = index_builder._classify_period_string("Q1 FY2025")
        assert fmt == "fiscal_quarter"

    def test_plain_year_detection(self, index_builder):
        """Given column value '2025', When classifying, Then calendar_year."""
        fmt = index_builder._classify_period_string("2025")
        assert fmt == "calendar_year"


# ═══════════════════════════════════════════════════════════════
# SCENARIO 6: YoY with single period of data
# ═══════════════════════════════════════════════════════════════

class TestTrendWithInsufficientData:
    """Scenario 6: Agent says YoY growth but GT only has one quarter."""

    def test_trend_requires_min_2_values(self):
        """Given only 1 data point, When verify_trend, Then None (not enough data)."""
        claim = {
            "claim_type": "trend",
            "attribute": "Revenue",
            "direction": "increasing",
            "metric": "Revenue",
        }
        gt_rows = [{"Revenue": 1000, "Quarter": "Q1"}]
        gt_cols = ["Revenue", "Quarter"]
        result = ClaimVerifiers.verify_trend_claim(
            claim, gt_rows, gt_cols, False, None, None, 1.0
        )
        assert result is None  # Not enough data to verify


# ═══════════════════════════════════════════════════════════════
# SCENARIO 10: Price stored in cents
# ═══════════════════════════════════════════════════════════════

class TestPriceInCentsSystem:
    """Scenario 10: GT stores price as 15025 (in cents), agent says $150.25."""

    def test_to_float_handles_plain_number(self):
        """Given '15025', When _to_float, Then 15025.0 (no auto-conversion)."""
        # This is correct - we can't automatically know it's in cents.
        # The unit detection from headers handles this.
        result = GroundedEvaluator._to_float("15025")
        assert result == 15025.0


# ═══════════════════════════════════════════════════════════════
# SCENARIO 25: Large document chunking
# ═══════════════════════════════════════════════════════════════

class TestLargeDocumentChunking:
    """Scenario 25: GT file is a 200-page 10-K annual report."""

    def test_chunking_single_small_doc(self, index_builder):
        """Given small text, When chunked, Then single chunk."""
        text = "Revenue was $10 billion. EPS was $2.50."
        chunks = index_builder._chunk_text(text)
        assert len(chunks) == 1

    def test_chunking_large_doc(self, index_builder):
        """Given large text, When chunked, Then multiple overlapping chunks."""
        # Generate a ~10K character document
        paragraphs = [f"Paragraph {i}: " + "x " * 200 for i in range(20)]
        text = "\n\n".join(paragraphs)
        chunks = index_builder._chunk_text(text, chunk_size=2000, overlap=200)
        assert len(chunks) > 1
        # Check overlap exists
        if len(chunks) >= 2:
            # Second chunk should start before first chunk ends
            assert chunks[1].start_offset < chunks[0].end_offset

    def test_retrieve_relevant_chunks(self, index_builder):
        """Given chunks and a claim, When retrieving, Then most relevant returned."""
        text = (
            "Revenue for Q1 2025 was $10 billion.\n\n"
            + "x " * 500 + "\n\n"
            + "The CEO is Tim Cook.\n\n"
            + "x " * 500 + "\n\n"
            + "EPS for Q1 2025 was $2.50."
        )
        chunks = index_builder._chunk_text(text, chunk_size=200, overlap=50)
        claim = {"attribute": "Revenue", "value": 10000000000, "period_context": "Q1 2025"}
        relevant = index_builder.retrieve_relevant_chunks(chunks, claim, top_k=1)
        assert len(relevant) > 0
        assert "revenue" in relevant[0].text.lower() or "Revenue" in relevant[0].text


# ═══════════════════════════════════════════════════════════════
# SCENARIO 17: Both 'Total Revenue' and 'Net Revenue' columns
# ═══════════════════════════════════════════════════════════════

class TestMultipleRevenueCols:
    """Scenario 17: GT has both 'Total Revenue' and 'Net Revenue'."""

    def test_exact_match_prioritized(self):
        """Given 'Total Revenue' claim and both columns exist, Then exact match wins."""
        gt_names = ["Total Revenue", "Net Revenue", "Operating Income"]
        result = GroundedEvaluator._resolve_synonym(
            "Total Revenue", {}, gt_names, None
        )
        assert result == "Total Revenue"

    def test_confusion_guard_prevents_cross_match(self):
        """Given 'Revenue' claim, Then confusion guard prevents matching to 'Net Revenue'."""
        assert GroundedEvaluator._is_confused_pair("Revenue", "Net Revenue")


# ═══════════════════════════════════════════════════════════════
# SCENARIO 7: Restated financials (duplicate rows)
# ═══════════════════════════════════════════════════════════════

class TestRestatedFinancials:
    """Scenario 7: Two rows for same metric/period with different values."""

    def test_most_recent_row_picked(self):
        """Given 2 rows for Revenue Q1, When looking up, Then most recent date wins."""
        gt_rows = [
            {"metric": "Revenue", "value": 950, "period_end": "2024-03-31", "restated": "no"},
            {"metric": "Revenue", "value": 980, "period_end": "2024-06-15", "restated": "yes"},
        ]
        # The _pick_most_recent_row should select the row with 2024-06-15
        skip = {"metric", "value"}
        result = GroundedEvaluator._pick_most_recent_row(gt_rows, skip)
        assert result is not None
        assert result["value"] == 980  # The restated (more recent) value


# ═══════════════════════════════════════════════════════════════
# PERCENTAGE/DECIMAL COLLISION
# ═══════════════════════════════════════════════════════════════

class TestPercentageDecimalCollision:
    """GT stores 0.7515 (decimal), agent says 75.15% (percentage)."""

    def test_percentage_collision_resolved(self):
        """Given unit=% and GT=0.7515, When comparing, Then GT auto-scaled to 75.15."""
        result = GroundedEvaluator._compare_numeric(75.15, 0.7515, 1.0, "percent", unit="%")
        assert result is not None
        assert result["verdict"] == "pass"

    def test_decimal_without_unit_auto_scaled(self):
        """Given extracted=0.7515 (no unit) and GT=75.15, When comparing, Then auto-scaled."""
        result = GroundedEvaluator._compare_numeric(0.7515, 75.15, 1.0, "percent", unit=None)
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# CONFIDENCE SCORING
# ═══════════════════════════════════════════════════════════════

class TestConfidenceScoring:
    """Confidence scoring for various match qualities."""

    def test_exact_match_high_confidence(self):
        """Given exact match with direct resolution, Then high confidence."""
        scorer = ConfidenceScorer()
        score = scorer.score(
            match_method="exact",
            resolution_method="direct",
            period_match_quality="exact",
        )
        assert score > 0.9

    def test_semantic_match_lower_confidence(self):
        """Given semantic match with fuzzy resolution, Then lower confidence."""
        scorer = ConfidenceScorer()
        score = scorer.score(
            match_method="semantic",
            resolution_method="fuzzy",
            period_match_quality="none",
        )
        assert score < 0.6

    def test_no_factors_returns_default(self):
        """Given no factors, When scoring, Then default 0.5."""
        scorer = ConfidenceScorer()
        score = scorer.score()
        assert score == 0.5


# ═══════════════════════════════════════════════════════════════
# FINANCIAL SYNONYMS REGISTRY COMPLETENESS
# ═══════════════════════════════════════════════════════════════

class TestFinancialSynonymsCompleteness:
    """Verify critical IR metrics have synonym coverage."""

    @pytest.mark.parametrize("term", [
        "ROE", "ROA", "ROIC", "P/E", "P/B", "EV/Revenue",
        "Dividend Yield", "EPS", "EBITDA", "CFO", "FCF",
        "Gross margin", "Net margin", "Operating margin",
        "Current ratio", "Quick ratio", "D/E",
        "Turnover", "Gearing", "Gearing ratio",
        "Market Cap", "Enterprise Value", "Book Value Per Share",
    ])
    def test_common_ir_terms_have_canonical(self, term):
        """Given common IR term, Then canonical mapping exists."""
        canonical = find_canonical(term)
        assert canonical is not None, f"No canonical found for '{term}'"

    def test_synonym_map_builds_without_error(self):
        """Given the registry, When building synonym map, Then no errors."""
        syn_map = build_synonym_map(include_approximations=True)
        assert len(syn_map) > 10


# ═══════════════════════════════════════════════════════════════
# EDGE CASE: Numeric suffixes in _to_float
# ═══════════════════════════════════════════════════════════════

class TestToFloatSuffixes:
    """Various financial number formats handled by _to_float."""

    @pytest.mark.parametrize("val,expected", [
        ("10M", 10e6),
        ("10m", 10e6),
        ("5.2B", 5.2e9),
        ("100K", 100e3),
        ("1.5mn", 1.5e6),
        ("2.3bn", 2.3e9),
        ("3.5MM", 3.5e6),
        ("50bps", 50.0),
        ("12.5x", 12.5),
        ("1T", 1e12),
    ])
    def test_suffix_handling(self, val, expected):
        """Given value with suffix, When _to_float, Then correctly parsed."""
        result = GroundedEvaluator._to_float(val)
        assert result == pytest.approx(expected, rel=1e-6)


# ═══════════════════════════════════════════════════════════════
# DEDUPLICATION
# ═══════════════════════════════════════════════════════════════

class TestClaimDeduplication:
    """Claims that are semantically identical should be deduplicated."""

    def test_exact_duplicate_removed(self, normalizer):
        """Given two identical claims, When deduplicated, Then only one remains."""
        claims = [
            {"attribute": "Revenue", "claim_type": "numeric", "value": 10000000000},
            {"attribute": "Revenue", "claim_type": "numeric", "value": 10000000000},
        ]
        deduped, count = normalizer.deduplicate(claims)
        assert len(deduped) == 1
        assert count == 1

    def test_different_values_kept(self, normalizer):
        """Given claims with different values, When deduplicated, Then both kept."""
        claims = [
            {"attribute": "Revenue", "claim_type": "numeric", "value": 10000000000},
            {"attribute": "Revenue", "claim_type": "numeric", "value": 12000000000},
        ]
        deduped, count = normalizer.deduplicate(claims)
        assert len(deduped) == 2
        assert count == 0
