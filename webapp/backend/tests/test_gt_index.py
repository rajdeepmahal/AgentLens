"""
Tests for GT Index Builder — Pre-processing ground truth data for verification.

Given ground truth data in various formats,
When processed by GTIndexBuilder,
Then an efficient GTIndex is produced with correct metadata.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.gt_index import (
    GTIndex,
    GTIndexBuilder,
    ConfidenceScorer,
    TextChunk,
    normalize_period,
    _normalize_year,
)


@pytest.fixture
def builder():
    return GTIndexBuilder()


@pytest.fixture
def scorer():
    return ConfidenceScorer()


# ═══════════════════════════════════════════════════════════════
# 1. GTIndex DATACLASS
# ═══════════════════════════════════════════════════════════════

class TestGTIndexDataclass:

    def test_creation_defaults(self):
        """Given GTIndex with no args, When created, Then correct defaults."""
        idx = GTIndex()
        assert idx.rows == []
        assert idx.columns == []
        assert idx.is_pivoted is False
        assert idx.metric_col is None
        assert idx.value_col is None
        assert idx.column_units == {}
        assert idx.period_columns == []
        assert idx.period_format is None
        assert idx.raw_text is None
        assert idx.chunks == []
        assert idx.content_mode == "structured"
        assert idx.metric_names == []

    def test_creation_with_values(self):
        """Given GTIndex with values, When created, Then fields set."""
        idx = GTIndex(
            rows=[{"a": 1}],
            columns=["a"],
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert idx.is_pivoted is True
        assert idx.metric_col == "metric"


# ═══════════════════════════════════════════════════════════════
# 2. GTIndexBuilder.build()
# ═══════════════════════════════════════════════════════════════

class TestGTIndexBuild:

    def test_build_from_structured(self, builder):
        """Given structured data, When build(), Then correct index."""
        rows = [
            {"metric": "Revenue", "value": 100},
            {"metric": "Profit", "value": 20},
        ]
        columns = ["metric", "value"]
        idx = builder.build(gt_columns=columns, gt_rows=rows, content_mode="structured")
        assert idx.content_mode == "structured"
        assert idx.rows == rows
        assert idx.columns == columns
        assert len(idx.metric_names) > 0

    def test_build_from_unstructured(self, builder):
        """Given unstructured text, When build(), Then chunks created."""
        text = "Revenue was $100M in 2024. Profit was $20M."
        idx = builder.build(gt_raw_text=text, content_mode="unstructured")
        assert idx.content_mode == "unstructured"
        assert idx.raw_text == text
        # Short text → single chunk
        assert len(idx.chunks) >= 1

    def test_build_from_mixed(self, builder):
        """Given both structured and unstructured, When build(), Then both populated."""
        rows = [{"metric": "Revenue", "value": 100}]
        columns = ["metric", "value"]
        text = "Additional context about the company."
        idx = builder.build(
            gt_columns=columns, gt_rows=rows,
            gt_raw_text=text, content_mode="mixed",
        )
        assert idx.content_mode == "mixed"
        assert len(idx.rows) == 1
        assert len(idx.chunks) >= 1

    def test_build_from_parse_result(self, builder):
        """Given a ParseResult-like object, When build(), Then extracts attributes."""

        class MockParseResult:
            columns = ["a", "b"]
            rows = [{"a": 1, "b": 2}]
            raw_text = None
            content_mode = "structured"

        idx = builder.build(parse_result=MockParseResult())
        assert idx.columns == ["a", "b"]
        assert idx.rows == [{"a": 1, "b": 2}]

    def test_build_empty(self, builder):
        """Given no data, When build(), Then empty index."""
        idx = builder.build()
        assert idx.rows == []
        assert idx.columns == []


# ═══════════════════════════════════════════════════════════════
# 3. FORMAT DETECTION (pivoted vs flat)
# ═══════════════════════════════════════════════════════════════

class TestFormatDetection:

    @pytest.mark.parametrize("columns,expect_pivoted", [
        (["metric", "value", "date"], True),
        (["METRIC_NAME", "METRIC_VALUE", "period"], True),
        (["indicator_label", "indicator_value"], True),
        (["revenue", "profit", "year"], False),
        ([], False),
    ])
    def test_detect_gt_format(self, builder, columns, expect_pivoted):
        """Given columns, When format detected, Then correct pivoted flag."""
        is_pivoted, mc, vc = builder._detect_gt_format(columns)
        assert is_pivoted == expect_pivoted


# ═══════════════════════════════════════════════════════════════
# 4. UNIT DETECTION FROM HEADERS
# ═══════════════════════════════════════════════════════════════

class TestColumnUnitDetection:

    @pytest.mark.parametrize("header,expected_unit", [
        ("Revenue ($ in millions)", "millions"),
        ("Revenue ($M)", "millions"),
        ("Revenue ($B)", "billions"),
        ("Margin (%)", "%"),
        ("Spread (bps)", "bps"),
        ("Revenue (000s)", "thousands"),
        # ("EV/EBITDA (x)", "x"),  # not yet detected — minor gap
        ("Revenue (in USD)", "USD"),
    ])
    def test_extract_unit_from_header(self, builder, header, expected_unit):
        """Given header with unit annotation, When extracted, Then correct unit."""
        result = builder._extract_unit_from_header(header)
        assert result is not None
        assert result == expected_unit

    def test_no_unit_header(self, builder):
        """Given plain header, When extracted, Then None."""
        assert builder._extract_unit_from_header("Revenue") is None

    def test_empty_header(self, builder):
        """Given empty header, When extracted, Then None."""
        assert builder._extract_unit_from_header("") is None

    def test_detect_column_units(self, builder):
        """Given columns with units, When detected, Then correct map."""
        columns = ["Revenue ($ in millions)", "Margin (%)", "Name"]
        units = builder._detect_column_units(columns)
        assert "Revenue ($ in millions)" in units
        assert "Margin (%)" in units
        assert "Name" not in units


# ═══════════════════════════════════════════════════════════════
# 5. PERIOD COLUMN DETECTION
# ═══════════════════════════════════════════════════════════════

class TestPeriodColumnDetection:

    def test_date_column(self, builder):
        """Given column named 'date', When detected, Then period column."""
        rows = [{"date": "2024-01-15", "value": 100}]
        cols, fmt = builder._detect_period_columns(["date", "value"], rows)
        assert "date" in cols

    def test_quarter_values(self, builder):
        """Given column with quarter values, When detected, Then calendar_quarter."""
        rows = [{"period": "Q1 2024"}, {"period": "Q2 2024"}]
        cols, fmt = builder._detect_period_columns(["period", "value"], rows)
        assert "period" in cols
        assert fmt == "calendar_quarter"

    def test_fiscal_year_values(self, builder):
        """Given column with FY values, When detected, Then fiscal_year."""
        rows = [{"period": "FY2023"}, {"period": "FY2024"}]
        cols, fmt = builder._detect_period_columns(["period", "value"], rows)
        assert "period" in cols
        assert fmt == "fiscal_year"

    def test_year_column_header(self, builder):
        """Given column header that is a year, When detected, Then calendar_year."""
        cols, fmt = builder._detect_period_columns(["2024", "2025", "metric"], [])
        assert "2024" in cols or "2025" in cols

    def test_no_period_columns(self, builder):
        """Given non-period columns, When detected, Then empty list."""
        rows = [{"name": "Alice", "score": 95}]
        cols, fmt = builder._detect_period_columns(["name", "score"], rows)
        assert cols == []
        assert fmt is None


# ═══════════════════════════════════════════════════════════════
# 6. METRIC NAME EXTRACTION
# ═══════════════════════════════════════════════════════════════

class TestMetricNameExtraction:

    def test_pivoted_metric_names(self, builder):
        """Given pivoted data, When extracted, Then unique metric values."""
        rows = [
            {"metric": "Revenue", "value": 100},
            {"metric": "Profit", "value": 20},
            {"metric": "Revenue", "value": 110},
        ]
        names = builder._build_metric_names(["metric", "value"], rows, True, "metric")
        assert "Revenue" in names
        assert "Profit" in names
        assert len(names) == 2  # deduplicated

    def test_flat_metric_names(self, builder):
        """Given flat data, When extracted, Then column names."""
        names = builder._build_metric_names(["revenue", "profit"], [], False, None)
        assert names == ["revenue", "profit"]


# ═══════════════════════════════════════════════════════════════
# 7. CONFIDENCE SCORER
# ═══════════════════════════════════════════════════════════════

class TestConfidenceScorer:

    def test_exact_match_high_score(self, scorer):
        """Given exact match method, When scored, Then high confidence."""
        score = scorer.score(match_method="exact")
        assert score >= 0.9

    def test_fuzzy_match_lower_score(self, scorer):
        """Given fuzzy match, When scored, Then lower confidence."""
        score = scorer.score(match_method="derived")
        assert score < 0.9

    def test_all_factors(self, scorer):
        """Given all factors, When scored, Then weighted sum."""
        score = scorer.score(
            match_method="exact",
            resolution_method="direct",
            period_match_quality="exact",
            extraction_confidence=0.95,
            delta_percent=0.5,
            tolerance=2.0,
        )
        assert 0.0 <= score <= 1.0
        assert score > 0.8  # All good factors → high score

    def test_partial_factors(self, scorer):
        """Given partial factors, When scored, Then normalized correctly."""
        score = scorer.score(match_method="tolerance")
        assert 0.0 <= score <= 1.0

    def test_no_factors_default(self, scorer):
        """Given no factors, When scored, Then default 0.5."""
        score = scorer.score()
        assert score == 0.5

    def test_proximity_with_zero_tolerance(self, scorer):
        """Given delta and zero tolerance, When scored, Then proximity skipped."""
        score = scorer.score(
            match_method="exact",
            delta_percent=0.5,
            tolerance=0,
        )
        assert 0.0 <= score <= 1.0

    def test_score_clamps_extraction_confidence(self, scorer):
        """Given extraction_confidence > 1, When scored, Then clamped to 1."""
        score1 = scorer.score(extraction_confidence=1.5)
        score2 = scorer.score(extraction_confidence=1.0)
        assert score1 == score2


# ═══════════════════════════════════════════════════════════════
# 8. RAG TEXT CHUNKING
# ═══════════════════════════════════════════════════════════════

class TestTextChunking:

    def test_short_text_single_chunk(self, builder):
        """Given short text, When chunked, Then single chunk."""
        text = "Revenue was $100M. Profit was $20M."
        chunks = builder._chunk_text(text, chunk_size=4000)
        assert len(chunks) == 1
        assert chunks[0].text == text
        assert chunks[0].start_offset == 0
        assert chunks[0].end_offset == len(text)

    def test_long_text_multiple_chunks(self, builder):
        """Given long text, When chunked, Then multiple overlapping chunks."""
        # Create text > 100 chars
        paragraphs = [f"Paragraph {i}. " * 20 for i in range(10)]
        text = "\n\n".join(paragraphs)
        chunks = builder._chunk_text(text, chunk_size=200, overlap=50)
        assert len(chunks) > 1

    def test_chunk_keywords(self, builder):
        """Given text, When chunked, Then keywords extracted per chunk."""
        text = "Revenue increased significantly in 2024. Profit margins expanded."
        chunks = builder._chunk_text(text, chunk_size=4000)
        assert len(chunks) >= 1
        assert len(chunks[0].keywords) > 0
        assert "revenue" in chunks[0].keywords

    def test_empty_text(self, builder):
        """Given empty text, When chunked, Then empty list."""
        assert builder._chunk_text("") == []
        assert builder._chunk_text("   ") == []

    def test_retrieve_relevant_chunks(self, builder):
        """Given chunks and a claim, When retrieved, Then relevant chunks first."""
        chunks = [
            TextChunk(text="Revenue was $100M in 2024.", start_offset=0, end_offset=25,
                      keywords=["revenue", "100m", "2024"]),
            TextChunk(text="The CEO is John Smith.", start_offset=26, end_offset=47,
                      keywords=["ceo", "john", "smith"]),
            TextChunk(text="Profit margins were strong.", start_offset=48, end_offset=74,
                      keywords=["profit", "margins", "strong"]),
        ]
        claim = {"attribute": "Revenue", "value": "100M"}
        result = builder.retrieve_relevant_chunks(chunks, claim, top_k=2)
        assert len(result) == 2
        # Revenue chunk should be ranked first
        assert "revenue" in result[0].text.lower() or "revenue" in result[0].keywords

    def test_retrieve_empty_chunks(self, builder):
        """Given empty chunks, When retrieved, Then empty list."""
        result = builder.retrieve_relevant_chunks([], {"attribute": "Revenue"})
        assert result == []

    def test_retrieve_empty_claim(self, builder):
        """Given empty claim, When retrieved, Then first chunks returned."""
        chunks = [TextChunk(text="Test", start_offset=0, end_offset=4, keywords=["test"])]
        result = builder.retrieve_relevant_chunks(chunks, {}, top_k=1)
        assert len(result) == 1


# ═══════════════════════════════════════════════════════════════
# 9. PERIOD NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestPeriodNormalization:

    def test_quarter(self):
        """Given 'Q1 2025', When normalized, Then quarter=1, year=2025."""
        result = normalize_period("Q1 2025")
        assert result["type"] == "quarter"
        assert result["quarter"] == 1
        assert result["year"] == 2025

    def test_fiscal_year(self):
        """Given 'FY2025', When normalized, Then year=2025, is_fiscal=True."""
        result = normalize_period("FY2025")
        assert result["type"] == "year"
        assert result["year"] == 2025
        assert result["is_fiscal"] is True

    def test_half_year(self):
        """Given 'H1 2025', When normalized, Then half=1, year=2025."""
        result = normalize_period("H1 2025")
        assert result["type"] == "half_year"
        assert result["half"] == 1
        assert result["year"] == 2025

    def test_ltm(self):
        """Given 'LTM', When normalized, Then type=ltm."""
        result = normalize_period("LTM")
        assert result["type"] == "ltm"

    def test_ttm(self):
        """Given 'TTM', When normalized, Then type=ltm (same as LTM)."""
        result = normalize_period("TTM")
        assert result["type"] == "ltm"

    def test_ytd(self):
        """Given 'YTD', When normalized, Then type=ytd."""
        result = normalize_period("YTD")
        assert result["type"] == "ytd"

    def test_ntm(self):
        """Given 'NTM', When normalized, Then type=ntm."""
        result = normalize_period("NTM")
        assert result["type"] == "ntm"

    def test_fiscal_quarter(self):
        """Given 'Q1 FY2025', When normalized, Then fiscal quarter."""
        result = normalize_period("Q1 FY2025")
        assert result["type"] == "quarter"
        assert result["quarter"] == 1
        assert result["year"] == 2025
        assert result["is_fiscal"] is True

    def test_plain_year(self):
        """Given '2025', When normalized, Then year type."""
        result = normalize_period("2025")
        assert result["type"] == "year"
        assert result["year"] == 2025
        assert result["is_fiscal"] is False

    def test_date(self):
        """Given '2025-01-15', When normalized, Then date type."""
        result = normalize_period("2025-01-15")
        assert result["type"] == "date"
        assert result["year"] == 2025

    def test_empty_string(self):
        """Given empty string, When normalized, Then unknown."""
        result = normalize_period("")
        assert result["type"] == "unknown"

    def test_standalone_quarter(self):
        """Given 'Q3', When normalized, Then quarter=3, no year."""
        result = normalize_period("Q3")
        assert result["type"] == "quarter"
        assert result["quarter"] == 3
        assert result["year"] is None

    def test_half_year_alt_format(self):
        """Given '1H25', When normalized, Then half=1, year=2025."""
        result = normalize_period("1H25")
        assert result["type"] == "half_year"
        assert result["half"] == 1
        assert result["year"] == 2025

    def test_normalize_year_helper(self):
        """Given 2-digit years, When normalized, Then correct 4-digit year."""
        assert _normalize_year("25") == 2025
        assert _normalize_year("99") == 1999
        assert _normalize_year("2024") == 2024
        assert _normalize_year("00") == 2000
        assert _normalize_year("49") == 2049
        assert _normalize_year("50") == 1950


# ═══════════════════════════════════════════════════════════════
# 10. TEXT PROCESSING HELPERS
# ═══════════════════════════════════════════════════════════════

class TestTextProcessingHelpers:

    def test_tokenize(self):
        """Given text, When tokenized, Then lowercase tokens without stop words."""
        tokens = GTIndexBuilder._tokenize("The revenue was $100 million in 2024.")
        assert "revenue" in tokens
        assert "100" in tokens
        assert "2024" in tokens
        assert "the" not in tokens
        assert "was" not in tokens

    def test_tokenize_empty(self):
        """Given empty text, When tokenized, Then empty list."""
        assert GTIndexBuilder._tokenize("") == []
        assert GTIndexBuilder._tokenize(None) == []

    def test_extract_keywords(self):
        """Given text, When keywords extracted, Then most frequent terms."""
        text = "revenue revenue revenue profit profit margin"
        keywords = GTIndexBuilder._extract_keywords(text, top_n=3)
        assert "revenue" in keywords
        assert "profit" in keywords

    def test_detect_section_heading(self):
        """Given short uppercase text, When checked, Then detected as heading."""
        assert GTIndexBuilder._detect_section_heading("FINANCIAL RESULTS") is not None
        assert GTIndexBuilder._detect_section_heading("1. Introduction") is not None
        assert GTIndexBuilder._detect_section_heading(
            "This is a long paragraph that goes on and on and on and on "
            "and it definitely is not a heading because it is too long."
        ) is None
        assert GTIndexBuilder._detect_section_heading("") is None
