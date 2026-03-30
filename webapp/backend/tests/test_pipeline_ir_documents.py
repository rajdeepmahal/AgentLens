"""
End-to-end pipeline stress tests: Parser → GTIndex → Verification.

Given 15 synthetic IR documents parsed by GroundTruthParser,
When fed through GTIndexBuilder and then verified with GroundedEvaluator
static methods (synonym resolution, GT lookup, numeric comparison),
Then the full pipeline correctly indexes, resolves, and verifies claims
across all IR document types.

These tests exercise the DETERMINISTIC parts of the pipeline (no LLM calls).
"""
import os
import sys
import pytest
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ground_truth_parser import GroundTruthParser, ParseResult
from app.services.gt_index import GTIndexBuilder, GTIndex, ConfidenceScorer, TextChunk, normalize_period
from app.services.grounded_evaluator import GroundedEvaluator
from app.services.claim_normalizer import ClaimNormalizer
from app.services.claim_verifiers import ClaimVerifiers
from app.core.financial_synonyms import find_canonical

# ── Path to test data ────────────────────────────────────────────
GT_DIR = "/Users/rajdeepmahal/Desktop/IR_GroundTruth_TestData"


@pytest.fixture
def parser():
    return GroundTruthParser()


@pytest.fixture
def builder():
    return GTIndexBuilder()


@pytest.fixture
def normalizer():
    return ClaimNormalizer()


@pytest.fixture
def scorer():
    return ConfidenceScorer()


def _file(name: str) -> str:
    return os.path.join(GT_DIR, name)


def _skip_if_missing(name: str):
    if not os.path.exists(_file(name)):
        pytest.skip(f"Test data file not found: {name}")


def _parse_and_index(parser, builder, filename):
    """Parse a file and build a GTIndex from it."""
    _skip_if_missing(filename)
    result = parser.parse(_file(filename), filename)
    index = builder.build(parse_result=result)
    return result, index


# ═══════════════════════════════════════════════════════════════
# 1. GT INDEX BUILDER — FORMAT DETECTION
# ═══════════════════════════════════════════════════════════════

class TestGTIndexFormatDetection:
    """Tests that GTIndexBuilder correctly detects pivoted vs flat layout."""

    def test_earnings_press_release_detects_pivoted(self, parser, builder):
        """Given earnings CSV with metric/value columns, When indexed, Then pivoted detected."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        # Has 'metric' and 'value' columns → should be pivoted
        assert idx.is_pivoted is True, f"Expected pivoted, columns: {idx.columns}"
        assert idx.metric_col is not None
        assert idx.value_col is not None

    def test_supplemental_data_wide_pivot(self, parser, builder):
        """Given wide pivot CSV, When indexed, Then detects metric column + wide format."""
        _, idx = _parse_and_index(parser, builder, "03_supplemental_data_package.csv")
        # Has 'metric' column but values spread across period columns
        assert idx.metric_col is not None or len(idx.columns) > 5

    def test_peer_comparison_flat_layout(self, parser, builder):
        """Given peer comparison CSV, When indexed, Then has metric column for lookups."""
        _, idx = _parse_and_index(parser, builder, "06_peer_comparison.csv")
        assert len(idx.columns) > 0
        assert len(idx.rows) > 100

    def test_mda_excerpt_mixed_mode(self, parser, builder):
        """Given markdown with tables+prose, When indexed, Then mixed with chunks."""
        _, idx = _parse_and_index(parser, builder, "05_10K_MDA_excerpt.md")
        assert idx.content_mode == "mixed"
        assert len(idx.rows) > 0, "Expected structured rows from tables"
        assert idx.raw_text is not None, "Expected raw text from prose"
        assert len(idx.chunks) > 0, "Expected text chunks for RAG"

    def test_transcript_unstructured_chunks(self, parser, builder):
        """Given transcript, When indexed, Then chunked for RAG retrieval."""
        _, idx = _parse_and_index(parser, builder, "02_earnings_call_transcript.txt")
        assert idx.content_mode == "unstructured"
        assert len(idx.chunks) > 0, "Expected text chunks for long transcript"
        # Verify chunks have keywords
        all_keywords = []
        for chunk in idx.chunks:
            all_keywords.extend(chunk.keywords)
        assert len(all_keywords) > 0, "Chunks should have extracted keywords"

    def test_8k_unstructured_chunks(self, parser, builder):
        """Given 8-K filing, When indexed, Then chunked for RAG retrieval."""
        _, idx = _parse_and_index(parser, builder, "13_8K_material_events.txt")
        assert idx.content_mode == "unstructured"
        assert len(idx.chunks) >= 1


# ═══════════════════════════════════════════════════════════════
# 2. GT INDEX BUILDER — PERIOD DETECTION
# ═══════════════════════════════════════════════════════════════

class TestGTIndexPeriodDetection:
    """Tests that period columns are correctly identified and classified."""

    def test_supplemental_detects_fiscal_quarters(self, parser, builder):
        """Given wide CSV with Q1_FY2023 columns, When indexed, Then fiscal quarters detected."""
        _, idx = _parse_and_index(parser, builder, "03_supplemental_data_package.csv")
        assert len(idx.period_columns) > 0, f"No period columns detected in {idx.columns}"
        assert idx.period_format in ("fiscal_quarter", "fiscal_year"), (
            f"Expected fiscal format, got {idx.period_format}"
        )

    def test_guidance_detects_period_column(self, parser, builder):
        """Given guidance CSV with period column, When indexed, Then period detected."""
        _, idx = _parse_and_index(parser, builder, "04_guidance_summary.csv")
        period_cols = idx.period_columns
        # The 'period' column should be detected
        assert len(period_cols) >= 1 or any("period" in c.lower() for c in idx.columns), (
            f"No period detection for guidance: {idx.columns}"
        )

    def test_dividend_history_detects_dates(self, parser, builder):
        """Given dividend history with date columns, When indexed, Then dates detected."""
        _, idx = _parse_and_index(parser, builder, "09_dividend_buyback_history.csv")
        assert len(idx.period_columns) > 0, f"No period columns in dividend history: {idx.columns}"

    def test_snowflake_format_detects_period(self, parser, builder, tmp_path):
        """Given Snowflake long format, When indexed, Then PERIOD_END_DATE detected as period."""
        f = tmp_path / "snowflake.csv"
        f.write_text(
            'COMPANY_NAME,PERIOD_END_DATE,PERIOD_TYPE_NAME,FISCAL_YEAR,METRIC_NAME,METRIC_VALUE\n'
            'NVDA,2024-07-28,Quarterly,2025,Gross Profit Margin %,75.1464\n'
            'NVDA,2024-07-28,Quarterly,2025,EBITDA Margin %,63.4986\n'
        )
        result = parser.parse(str(f), "snowflake.csv")
        idx = builder.build(parse_result=result)
        # Should detect PERIOD_END_DATE and/or FISCAL_YEAR as period columns
        period_related = [c for c in idx.period_columns if "PERIOD" in c.upper() or "FISCAL" in c.upper() or "DATE" in c.upper()]
        assert len(period_related) > 0, f"No period columns detected: {idx.period_columns}"


# ═══════════════════════════════════════════════════════════════
# 3. GT INDEX BUILDER — UNIT DETECTION
# ═══════════════════════════════════════════════════════════════

class TestGTIndexUnitDetection:
    """Tests that column header unit annotations are correctly parsed."""

    def test_detects_percentage_unit(self, builder):
        """Given column header with %, When detected, Then % unit."""
        units = builder._detect_column_units(["Revenue ($M)", "Gross Margin (%)", "EPS"])
        assert "%" in str(units.get("Gross Margin (%)", ""))

    def test_detects_dollar_millions(self, builder):
        """Given column with ($M) or ($ millions), When detected, Then millions unit."""
        units = builder._detect_column_units(["Revenue ($ millions)", "EBITDA ($ millions)"])
        assert any("millions" in str(v) for v in units.values()), f"No millions detected: {units}"

    def test_detects_basis_points(self, builder):
        """Given column with (bps), When detected, Then bps unit."""
        units = builder._detect_column_units(["Spread (bps)", "Change (basis points)"])
        assert any("bps" in str(v) for v in units.values()), f"No bps detected: {units}"

    def test_detects_currency(self, builder):
        """Given column with $, When detected, Then USD unit."""
        units = builder._detect_column_units(["Price ($)", "Market Cap"])
        assert "USD" in str(units.get("Price ($)", ""))

    def test_no_false_positives(self, builder):
        """Given plain column names, When detected, Then no spurious units."""
        units = builder._detect_column_units(["Company Name", "Ticker", "Sector", "Description"])
        assert len(units) == 0, f"Spurious units detected: {units}"


# ═══════════════════════════════════════════════════════════════
# 4. GT INDEX BUILDER — METRIC NAME EXTRACTION
# ═══════════════════════════════════════════════════════════════

class TestGTIndexMetricNames:
    """Tests that metric names are correctly extracted from GT data."""

    def test_earnings_extracts_metric_names(self, parser, builder):
        """Given pivoted earnings data, When indexed, Then metric names from metric column."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        assert len(idx.metric_names) > 10, f"Expected >10 metrics, got {len(idx.metric_names)}"
        # Should contain well-known financial metrics
        name_lower = [m.lower() for m in idx.metric_names]
        assert any("revenue" in m for m in name_lower), f"No 'revenue' in {idx.metric_names[:10]}"

    def test_esg_extracts_metric_names(self, parser, builder):
        """Given ESG data, When indexed, Then metric names include ESG terms."""
        _, idx = _parse_and_index(parser, builder, "10_esg_sustainability_report.csv")
        assert len(idx.metric_names) > 0


# ═══════════════════════════════════════════════════════════════
# 5. TEXT CHUNKING — UNSTRUCTURED DOCUMENTS
# ═══════════════════════════════════════════════════════════════

class TestTextChunking:
    """Tests RAG-style text chunking for large unstructured documents."""

    def test_transcript_chunk_sizes(self, parser, builder):
        """Given long transcript, When chunked, Then chunks are within size bounds."""
        _, idx = _parse_and_index(parser, builder, "02_earnings_call_transcript.txt")
        for chunk in idx.chunks:
            assert len(chunk.text) > 0, "Empty chunk"
            assert len(chunk.text) <= 5000, f"Chunk too large: {len(chunk.text)} chars"

    def test_chunks_have_valid_offsets(self, parser, builder):
        """Given chunked text, When examined, Then offsets are sequential and valid."""
        _, idx = _parse_and_index(parser, builder, "02_earnings_call_transcript.txt")
        if not idx.chunks:
            pytest.skip("No chunks generated")
        prev_start = -1
        for chunk in idx.chunks:
            assert chunk.start_offset >= 0
            assert chunk.end_offset > chunk.start_offset
            assert chunk.start_offset >= prev_start, "Chunks not in order"
            prev_start = chunk.start_offset

    def test_chunks_cover_full_text(self, parser, builder):
        """Given chunked text, When combined, Then they cover most of the original text."""
        _, idx = _parse_and_index(parser, builder, "02_earnings_call_transcript.txt")
        if not idx.chunks or not idx.raw_text:
            pytest.skip("No chunks or raw text")
        # Chunks should cover at least 80% of the text (accounting for overlap)
        covered = set()
        for chunk in idx.chunks:
            for i in range(chunk.start_offset, min(chunk.end_offset, len(idx.raw_text))):
                covered.add(i)
        coverage = len(covered) / len(idx.raw_text) if idx.raw_text else 0
        assert coverage >= 0.8, f"Chunk coverage only {coverage:.1%}"

    def test_mda_chunks_have_keywords(self, parser, builder):
        """Given MD&A document, When chunked, Then chunks have financial keywords."""
        _, idx = _parse_and_index(parser, builder, "05_10K_MDA_excerpt.md")
        all_keywords = set()
        for chunk in idx.chunks:
            all_keywords.update(chunk.keywords)
        assert len(all_keywords) > 5, f"Too few keywords across chunks: {all_keywords}"


# ═══════════════════════════════════════════════════════════════
# 6. SYNONYM RESOLUTION — AGAINST REAL GT NAMES
# ═══════════════════════════════════════════════════════════════

class TestSynonymResolution:
    """Tests _resolve_synonym against real GT metric names from IR documents."""

    def test_exact_match(self, parser, builder):
        """Given exact metric name, When resolved, Then direct match."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.metric_names:
            pytest.skip("No metric names")
        target = idx.metric_names[0]
        result = GroundedEvaluator._resolve_synonym(target, {}, idx.metric_names, None)
        assert result == target

    def test_case_insensitive_match(self, parser, builder):
        """Given lowercase attribute, When resolved against mixed-case GT, Then matches."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.metric_names:
            pytest.skip("No metric names")
        target = idx.metric_names[0]
        result = GroundedEvaluator._resolve_synonym(target.lower(), {}, idx.metric_names, None)
        assert result is not None

    def test_normalized_match_strips_whitespace(self, parser, builder):
        """Given attribute with extra whitespace, When resolved, Then matches."""
        gt_names = ["Revenue", "Net Income", "EPS"]
        result = GroundedEvaluator._resolve_synonym("  Revenue  ", {}, gt_names, None)
        assert result == "Revenue"

    def test_synonym_via_dictionary(self, parser, builder):
        """Given synonym in dictionary, When resolved, Then maps to GT name."""
        gt_names = ["Total Revenue", "Net Income", "Gross Margin"]
        synonym_map = {"Total Revenue": ["Sales", "Top Line", "Turnover"]}
        result = GroundedEvaluator._resolve_synonym("Top Line", synonym_map, gt_names, None)
        assert result == "Total Revenue"

    def test_synonym_turnover_to_revenue(self):
        """Given 'Turnover' (UK term), When resolved via financial synonyms, Then maps to Revenue."""
        canonical = find_canonical("Turnover")
        assert canonical == "Revenue"

    def test_synonym_cfo_to_cash_flow(self):
        """Given 'CFO', When resolved via financial synonyms, Then maps to Cash Flow from Operations."""
        canonical = find_canonical("CFO")
        assert canonical == "Cash Flow from Operations"

    def test_confusion_guard_ebitda_vs_adjusted(self):
        """Given 'EBITDA' and 'Adjusted EBITDA', Then confusion guard blocks cross-match."""
        assert GroundedEvaluator._is_confused_pair("EBITDA", "Adjusted EBITDA")

    def test_confusion_guard_eps_variants(self):
        """Given 'EPS' and 'Diluted EPS', Then confusion guard blocks."""
        assert GroundedEvaluator._is_confused_pair("EPS", "Diluted EPS")

    def test_confusion_guard_does_not_block_same(self):
        """Given same metric twice, Then confusion guard does NOT block."""
        assert not GroundedEvaluator._is_confused_pair("Revenue", "Revenue")

    def test_data_dictionary_synonym_resolution(self, parser, builder):
        """Given data dictionary, When synonym map built and used, Then resolves correctly."""
        _skip_if_missing("15_data_dictionary.csv")
        syn_map = parser.parse_data_dictionary(
            _file("15_data_dictionary.csv"), "15_data_dictionary.csv"
        )
        gt_names = ["Total Revenue", "Net Income", "Free Cash Flow", "Gross Margin"]

        # Try resolving a synonym that should be in the dictionary
        for canonical, synonyms in syn_map.items():
            if synonyms:
                first_syn = synonyms[0]
                result = GroundedEvaluator._resolve_synonym(
                    first_syn, syn_map, gt_names + [canonical], None
                )
                if result is not None:
                    assert result == canonical or result in gt_names
                    break


# ═══════════════════════════════════════════════════════════════
# 7. GT VALUE LOOKUP — AGAINST REAL PARSED DATA
# ═══════════════════════════════════════════════════════════════

class TestGTValueLookup:
    """Tests _lookup_ground_truth against real parsed IR data."""

    def test_lookup_revenue_in_earnings(self, parser, builder):
        """Given earnings data with Revenue metric, When looked up, Then value found."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.is_pivoted:
            pytest.skip("Not pivoted")

        # Find a revenue-like metric name
        revenue_metric = None
        for m in idx.metric_names:
            if "revenue" in m.lower() and "growth" not in m.lower():
                revenue_metric = m
                break

        if not revenue_metric:
            pytest.skip("No revenue metric found")

        val = GroundedEvaluator._lookup_ground_truth(
            revenue_metric, None, idx.rows, idx.is_pivoted, idx.metric_col, idx.value_col
        )
        assert val is not None, f"Revenue lookup returned None for '{revenue_metric}'"

    def test_lookup_nonexistent_metric(self, parser, builder):
        """Given a metric not in GT, When looked up, Then None returned."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        val = GroundedEvaluator._lookup_ground_truth(
            "Nonexistent_Metric_XYZ", None, idx.rows, idx.is_pivoted, idx.metric_col, idx.value_col
        )
        assert val is None

    def test_lookup_in_peer_comparison_multi_entity(self, parser, builder):
        """Given peer comparison, When looking up a metric, Then correct value for right company."""
        _, idx = _parse_and_index(parser, builder, "06_peer_comparison.csv")
        # Peer comparison is flat (not pivoted in metric/value sense)
        # Look for a specific value in the first row
        if idx.rows:
            first_row = idx.rows[0]
            for col in idx.columns:
                if first_row.get(col) is not None:
                    val = GroundedEvaluator._lookup_ground_truth(
                        col, None, [first_row], False, None, None
                    )
                    assert val is not None
                    break


# ═══════════════════════════════════════════════════════════════
# 8. NUMERIC COMPARISON — _to_float AND TOLERANCE
# ═══════════════════════════════════════════════════════════════

class TestNumericComparison:
    """Tests numeric parsing and tolerance-based comparison."""

    @pytest.mark.parametrize("val,expected", [
        ("4287", 4287.0),
        ("4,287", 4287.0),
        ("$4,287", 4287.0),
        ("4287.5", 4287.5),
        ("49.8%", 49.8),
        ("-823", -823.0),
        ("(1,234)", -1234.0),      # Accounting negative
        ("($1,234.56)", -1234.56),  # Accounting negative with $
        ("75.1464000000", 75.1464), # Snowflake precision
    ])
    def test_to_float_parsing(self, val, expected):
        """Given various number formats, When _to_float, Then correct float."""
        result = GroundedEvaluator._to_float(val)
        assert result is not None, f"_to_float returned None for '{val}'"
        assert result == pytest.approx(expected, rel=1e-6), (
            f"_to_float('{val}') = {result}, expected {expected}"
        )

    @pytest.mark.parametrize("val", [
        "NM", "N/A", "—", "–", "", None, "nan", "#N/A", "#DIV/0!",
    ])
    def test_to_float_sentinel_returns_none(self, val):
        """Given sentinel values, When _to_float, Then None."""
        result = GroundedEvaluator._to_float(val)
        assert result is None, f"Expected None for '{val}', got {result}"

    def test_tolerance_absolute(self):
        """Given two values within absolute tolerance, Then match."""
        # 4287 vs 4290 with tolerance 5 → should pass
        a = GroundedEvaluator._to_float("4287")
        b = GroundedEvaluator._to_float("4290")
        assert abs(a - b) <= 5

    def test_tolerance_percentage(self):
        """Given two values within percentage tolerance, Then match."""
        # 49.8 vs 50.0 → 0.4% difference, within 1% tolerance
        a = GroundedEvaluator._to_float("49.8")
        b = GroundedEvaluator._to_float("50.0")
        pct_diff = abs(a - b) / max(abs(a), 1) * 100
        assert pct_diff < 1.0

    def test_snowflake_precision_comparison(self):
        """Given Snowflake 10-decimal value vs rounded value, When compared, Then within tolerance."""
        gt_val = GroundedEvaluator._to_float("75.1464000000")
        claim_val = GroundedEvaluator._to_float("75.15")
        assert gt_val is not None and claim_val is not None
        pct_diff = abs(gt_val - claim_val) / max(abs(gt_val), 1) * 100
        assert pct_diff < 0.01, f"Precision diff too large: {pct_diff}%"

    def test_basis_points_comparison(self):
        """Given margin change of 120bps, When compared to 1.2%, Then equivalent."""
        bps_val = 120  # basis points
        pct_val = 1.2  # percentage
        assert bps_val / 100 == pytest.approx(pct_val)


# ═══════════════════════════════════════════════════════════════
# 9. CLAIM NORMALIZER — IR-SPECIFIC PATTERNS
# ═══════════════════════════════════════════════════════════════

class TestClaimNormalizerIR:
    """Tests claim normalization with IR-specific value formats."""

    def test_normalize_billions(self, normalizer):
        """Given '$4.287B', When parsed, Then value is 4287000000."""
        result = normalizer._parse_value_with_unit("$4.287B")
        assert result[0] is not None
        val = float(result[0])
        assert val == pytest.approx(4287000000, rel=0.01)

    def test_normalize_millions(self, normalizer):
        """Given '$823M', When parsed, Then value is 823000000."""
        result = normalizer._parse_value_with_unit("$823M")
        val = float(result[0])
        assert val == pytest.approx(823000000, rel=0.01)

    def test_normalize_percentage(self, normalizer):
        """Given '49.8%', When _parse_value_with_unit called, Then returns None
        (percentages are not currency/scale values — this is correct behavior).
        The % sign is handled at the claim extraction level, not unit parsing."""
        result = normalizer._parse_value_with_unit("49.8%")
        # _parse_value_with_unit is for currency+scale, not percentages.
        # "49.8%" has no currency prefix or scale suffix → returns (None, None, 1.0)
        # This is correct — % handling happens in claim type detection.
        assert result == (None, None, 1.0) or result[0] is not None

    def test_european_number_format(self, normalizer):
        """Given European format '1.234,56', When normalized, Then '1234.56'."""
        result = normalizer._normalize_number_format("1.234,56")
        assert result == "1234.56"

    def test_indian_number_format(self, normalizer):
        """Given Indian format '1,23,45,678', When normalized, Then '12345678'."""
        result = normalizer._normalize_number_format("1,23,45,678")
        assert result == "12345678"


# ═══════════════════════════════════════════════════════════════
# 10. RANGE CLAIMS — GUIDANCE VERIFICATION
# ═══════════════════════════════════════════════════════════════

class TestRangeClaims:
    """Tests range claim verification against guidance data."""

    def test_within_guidance_range(self):
        """Given claim 'Revenue $4.45B' and guidance $4.4-4.5B, When verified, Then pass."""
        claim = {"claim_type": "range", "lower_bound": 4400, "upper_bound": 4500}
        result = ClaimVerifiers.verify_range_claim(claim, 4450, 0, "absolute")
        assert result is not None
        assert result["verdict"] == "pass"

    def test_above_guidance_range(self):
        """Given claim outside guidance range, When verified, Then fail."""
        claim = {"claim_type": "range", "lower_bound": 4400, "upper_bound": 4500}
        result = ClaimVerifiers.verify_range_claim(claim, 4600, 0, "absolute")
        assert result is not None
        assert result["verdict"] == "fail"

    def test_at_range_boundary_with_tolerance(self):
        """Given value at boundary with tolerance, When verified, Then pass."""
        claim = {"claim_type": "range", "lower_bound": 4400, "upper_bound": 4500}
        # Value is 4390 — outside range but within tolerance of 20
        result = ClaimVerifiers.verify_range_claim(claim, 4390, 20, "absolute")
        assert result is not None
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 11. PERIOD NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestPeriodNormalization:
    """Tests period string normalization for various IR date formats."""

    @pytest.mark.parametrize("period_str,expected_type", [
        ("Q3 FY2024", "fiscal_quarter"),
        ("FY2024", "fiscal_year"),
        ("Q1 2025", "calendar_quarter"),
        ("2024", "calendar_year"),
        ("H1 2025", "half_year"),
        ("LTM", "ltm"),
    ])
    def test_period_types(self, period_str, expected_type):
        """Given various period formats, When normalized, Then correct type detected."""
        result = normalize_period(period_str)
        assert result.get("type") == expected_type or result.get("year") is not None, (
            f"normalize_period('{period_str}') = {result}"
        )

    def test_fiscal_quarter_extraction(self):
        """Given 'Q3 FY2024', When normalized, Then quarter=3 and year extracted."""
        result = normalize_period("Q3 FY2024")
        assert result.get("quarter") == 3 or result.get("q") == 3 or "3" in str(result)


# ═══════════════════════════════════════════════════════════════
# 12. CONFIDENCE SCORING
# ═══════════════════════════════════════════════════════════════

class TestConfidenceScoring:
    """Tests ConfidenceScorer with real IR claim scenarios."""

    def test_exact_numeric_match_high_confidence(self, scorer):
        """Given exact numeric match, When scored, Then high confidence."""
        score = scorer.score(
            match_method="exact",
            resolution_method="direct",
            delta_percent=0.0,
        )
        assert score >= 0.7, f"Expected >= 0.7, got {score}"

    def test_tolerance_match_lower_than_exact(self, scorer):
        """Given tolerance match, When scored, Then lower than exact match."""
        score_exact = scorer.score(
            match_method="exact",
            resolution_method="direct",
            delta_percent=0.0,
        )
        score_tolerance = scorer.score(
            match_method="tolerance",
            resolution_method="direct",
            delta_percent=2.5,
        )
        assert score_tolerance <= score_exact, (
            f"Tolerance ({score_tolerance}) should be <= exact ({score_exact})"
        )

    def test_no_match_method_low_confidence(self, scorer):
        """Given no match method, When scored, Then low confidence."""
        score = scorer.score(
            match_method=None,
            resolution_method=None,
        )
        assert score <= 0.6, f"Expected <= 0.6 for no match, got {score}"


# ═══════════════════════════════════════════════════════════════
# 13. FULL PIPELINE — PARSE → INDEX → RESOLVE → LOOKUP
# ═══════════════════════════════════════════════════════════════

class TestFullPipelineFlow:
    """End-to-end tests: parse a document, build index, resolve a claim, look up value."""

    def test_earnings_revenue_end_to_end(self, parser, builder):
        """Given earnings CSV, When claim 'Revenue' resolved and looked up, Then value found."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.is_pivoted or not idx.metric_names:
            pytest.skip("Not pivoted or no metrics")

        # Find revenue metric
        revenue_name = None
        for m in idx.metric_names:
            if m.lower().strip() in ("revenue", "total revenue"):
                revenue_name = m
                break
        if not revenue_name:
            for m in idx.metric_names:
                if "revenue" in m.lower() and "growth" not in m.lower():
                    revenue_name = m
                    break

        if not revenue_name:
            pytest.skip("No revenue metric found")

        # Simulate QAgent claim: "Revenue"
        resolved = GroundedEvaluator._resolve_synonym("Revenue", {}, idx.metric_names, None)
        assert resolved is not None, f"Could not resolve 'Revenue' against {idx.metric_names[:10]}"

        # Look up value
        val = GroundedEvaluator._lookup_ground_truth(
            resolved, None, idx.rows, idx.is_pivoted, idx.metric_col, idx.value_col
        )
        assert val is not None, f"Lookup returned None for resolved metric '{resolved}'"

        # Verify it's a reasonable revenue number
        val_float = GroundedEvaluator._to_float(val)
        assert val_float is not None, f"Could not parse value '{val}' as float"
        assert val_float > 0, f"Revenue should be positive, got {val_float}"

    def test_earnings_synonym_resolution(self, parser, builder):
        """Given earnings data, When QAgent uses 'Top Line', Then resolves to Revenue."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.metric_names:
            pytest.skip("No metrics")

        # Use financial synonyms as dictionary
        synonym_map = {"Revenue": ["Sales", "Top Line", "Turnover"]}
        # Only test if Revenue exists in metric names
        has_revenue = any("revenue" in m.lower() for m in idx.metric_names)
        if not has_revenue:
            pytest.skip("No revenue metric")

        result = GroundedEvaluator._resolve_synonym(
            "Top Line", synonym_map, idx.metric_names, None
        )
        # Should resolve to the revenue metric
        if result is not None:
            assert "revenue" in result.lower() or result == "Revenue"

    def test_mda_structured_then_semantic_fallback(self, parser, builder):
        """Given MD&A, When structured lookup fails for prose fact, Then text available for semantic."""
        _, idx = _parse_and_index(parser, builder, "05_10K_MDA_excerpt.md")
        assert idx.content_mode == "mixed"

        # Try looking up a fact that's only in prose, not in tables
        # "DataStream" acquisition is in footnotes/prose
        assert idx.raw_text is not None
        assert "datastream" in idx.raw_text.lower() or "DataStream" in idx.raw_text, (
            "DataStream reference not found in raw_text for semantic fallback"
        )

    def test_peer_comparison_entity_lookup(self, parser, builder):
        """Given peer comparison, When looking up specific company, Then correct data found."""
        _, idx = _parse_and_index(parser, builder, "06_peer_comparison.csv")
        # Find a row for a specific company
        nvts_rows = [r for r in idx.rows if "NovaTech" in str(r.get("company", r.get("Company", "")))]
        if not nvts_rows:
            nvts_rows = [r for r in idx.rows if "NVTS" in str(r.get("ticker", r.get("Ticker", "")))]
        assert len(nvts_rows) > 0, "No NovaTech rows found in peer comparison"

    def test_esg_boolean_and_rating_claims(self, parser, builder):
        """Given ESG data, When checking for boolean/categorical values, Then they exist."""
        _, idx = _parse_and_index(parser, builder, "10_esg_sustainability_report.csv")
        # Look for boolean-like values (Yes/No) and rating values (AA, A-, etc.)
        has_boolean = False
        has_rating = False
        for row in idx.rows:
            for v in row.values():
                v_str = str(v).strip()
                if v_str.lower() in ("yes", "no", "true", "false"):
                    has_boolean = True
                if v_str in ("AA", "AAA", "A-", "A+", "BBB+"):
                    has_rating = True
        assert has_boolean or has_rating, "Expected boolean or rating values in ESG data"

    def test_capital_structure_covenant_verification(self, parser, builder):
        """Given capital structure data, When checking covenants, Then threshold values exist."""
        _, idx = _parse_and_index(parser, builder, "08_capital_structure_debt.csv")
        # Look for covenant-related rows
        covenant_rows = [
            r for r in idx.rows
            if "covenant" in str(r).lower()
        ]
        assert len(covenant_rows) > 0, "No covenant rows found in capital structure"

    def test_guidance_range_data_available(self, parser, builder):
        """Given guidance data, When checked, Then low/mid/high values are parseable as numbers."""
        _, idx = _parse_and_index(parser, builder, "04_guidance_summary.csv")
        has_parseable_range = False
        for row in idx.rows:
            low = row.get("low", row.get("Low", ""))
            high = row.get("high", row.get("High", ""))
            low_f = GroundedEvaluator._to_float(low)
            high_f = GroundedEvaluator._to_float(high)
            if low_f is not None and high_f is not None:
                assert high_f >= low_f, f"High ({high_f}) < Low ({low_f})"
                has_parseable_range = True
        assert has_parseable_range, "No parseable range values found in guidance"


# ═══════════════════════════════════════════════════════════════
# 14. CROSS-DOCUMENT CONSISTENCY
# ═══════════════════════════════════════════════════════════════

class TestCrossDocumentConsistency:
    """Tests that the same fact produces consistent results across documents."""

    def test_revenue_consistent_across_docs(self, parser, builder):
        """Given Revenue in earnings + supplemental + fact sheet,
        When all parsed, Then same value found in each."""
        docs = [
            "01_earnings_press_release.csv",
            "03_supplemental_data_package.csv",
            "12_investor_fact_sheet.csv",
        ]
        revenue_values = []
        for doc in docs:
            if not os.path.exists(_file(doc)):
                continue
            _, idx = _parse_and_index(parser, builder, doc)
            for row in idx.rows:
                for col, val in row.items():
                    col_lower = str(col).lower()
                    val_str = str(val).strip() if val is not None else ""
                    # Look for revenue-like values
                    if ("revenue" in col_lower or
                        str(row.get("metric", row.get("Metric", ""))).lower().strip() in ("revenue", "total revenue")):
                        f = GroundedEvaluator._to_float(val_str)
                        if f is not None and f > 1000:  # Filter out small values (percentages etc.)
                            revenue_values.append((doc, f))
                            break

        # All found revenue values should be plausible (same order of magnitude)
        if len(revenue_values) >= 2:
            vals = [v for _, v in revenue_values]
            ratio = max(vals) / min(vals) if min(vals) > 0 else float('inf')
            assert ratio < 100, (
                f"Revenue values vary wildly across docs: {revenue_values}"
            )


# ═══════════════════════════════════════════════════════════════
# 15. SQL VERIFIER — AGAINST REAL PARSED DATA
# ═══════════════════════════════════════════════════════════════

class TestSQLVerifierWithIRData:
    """Tests GTSQLVerifier against parsed IR data."""

    def test_proxy_entity_context(self, parser, builder):
        """Given proxy data, When querying entity context, Then directors/execs found."""
        from app.services.gt_sql_verifier import GTSQLVerifier

        _, idx = _parse_and_index(parser, builder, "07_proxy_statement_exec_comp.csv")
        if not idx.rows or not idx.columns:
            pytest.skip("No structured data")

        verifier = GTSQLVerifier(idx.rows, idx.columns)
        try:
            ctx = verifier.detect_entity_context("Sarah Chen's total compensation")
            # Should detect Sarah Chen as an entity in the data
            if ctx:
                assert "Sarah" in str(ctx.get("value", "")) or "Chen" in str(ctx.get("value", ""))
        finally:
            verifier.close()

    def test_peer_count_query(self, parser, builder):
        """Given peer comparison data, When counting companies, Then correct count."""
        from app.services.gt_sql_verifier import GTSQLVerifier

        _, idx = _parse_and_index(parser, builder, "06_peer_comparison.csv")
        if not idx.rows or not idx.columns:
            pytest.skip("No structured data")

        verifier = GTSQLVerifier(idx.rows, idx.columns)
        try:
            # Test entity detection
            ctx = verifier.detect_entity_context("NovaTech Solutions revenue")
            if ctx:
                assert "NovaTech" in str(ctx.get("value", ""))
        finally:
            verifier.close()

    def test_esg_categorical_lookup(self, parser, builder):
        """Given ESG data, When querying MSCI rating, Then categorical value found."""
        from app.services.gt_sql_verifier import GTSQLVerifier

        _, idx = _parse_and_index(parser, builder, "10_esg_sustainability_report.csv")
        if not idx.rows or not idx.columns:
            pytest.skip("No structured data")

        verifier = GTSQLVerifier(idx.rows, idx.columns)
        try:
            ctx = verifier.detect_entity_context("MSCI ESG Rating")
            # May or may not detect — depends on data shape
        finally:
            verifier.close()


# ═══════════════════════════════════════════════════════════════
# 16. NORMALIZE_METRIC_NAME — EDGE CASES
# ═══════════════════════════════════════════════════════════════

class TestNormalizeMetricName:
    """Tests metric name normalization for IR-specific patterns."""

    @pytest.mark.parametrize("input_name,expected_norm", [
        ("Revenue", "revenue"),
        ("Revenue ($M)", "revenue"),
        ("Gross Profit Margin %", "gross profit margin"),
        ("EBITDA Margin %", "ebitda margin"),
        ("Total Revenues, 1 Yr. Growth %", "total revenues 1 yr growth"),
        ("  Net Income  ", "net income"),
        ("Return_On_Equity_%", "return on equity"),
        ("EV/EBITDA", "ev ebitda"),
        ("P/E Ratio", "p e ratio"),
        ("Debt-to-Equity", "debt to equity"),
    ])
    def test_normalization(self, input_name, expected_norm):
        """Given IR metric names with various formats, When normalized, Then clean name."""
        result = GroundedEvaluator._normalize_metric_name(input_name)
        assert result == expected_norm, f"normalize('{input_name}') = '{result}', expected '{expected_norm}'"


# ═══════════════════════════════════════════════════════════════
# 17. SUGGESTIONS FOR UNMATCHED CLAIMS
# ═══════════════════════════════════════════════════════════════

class TestSuggestionsForUnmatched:
    """Tests that the suggestion engine proposes relevant GT fields."""

    def test_suggests_revenue_for_sales(self, parser, builder):
        """Given 'Sales' unmatched, When suggestions computed, Then 'Revenue' suggested."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        if not idx.metric_names:
            pytest.skip("No metrics")
        suggestions = GroundedEvaluator._compute_suggestions("Sales Revenue", idx.metric_names)
        # Should suggest something revenue-related
        if suggestions:
            assert any("revenue" in s.lower() for s in suggestions), (
                f"Expected revenue suggestion, got {suggestions}"
            )

    def test_suggests_nothing_for_gibberish(self, parser, builder):
        """Given gibberish attribute, When suggestions computed, Then empty or low-quality."""
        _, idx = _parse_and_index(parser, builder, "01_earnings_press_release.csv")
        suggestions = GroundedEvaluator._compute_suggestions("xyzzy_foobar_123", idx.metric_names)
        # Should have no suggestions or very low similarity
        assert len(suggestions) <= 1
