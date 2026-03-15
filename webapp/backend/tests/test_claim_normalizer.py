"""
Tests for ClaimNormalizer — Pre-verification normalization pipeline.

Given extracted claims with varying formats,
When normalized by ClaimNormalizer,
Then values are in comparable formats for verification.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.claim_normalizer import ClaimNormalizer


@pytest.fixture
def normalizer():
    return ClaimNormalizer()


# ═══════════════════════════════════════════════════════════════
# 1. NUMBER FORMAT NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestNumberFormatNormalization:
    """Tests European, Indian, and standard number format normalization."""

    @pytest.mark.parametrize("input_val,expected", [
        # European format: dots as thousands, comma as decimal
        ("1.234,56", "1234.56"),
        ("1.234.567,89", "1234567.89"),
        # Standard format (pass-through)
        ("1234.56", "1234.56"),
        ("1,234.56", "1,234.56"),  # Standard commas kept for downstream
        # Indian format
        ("1,23,456", "123456"),
        ("12,34,567", "1234567"),
        # Currency prefix preserved in result
        ("$1.234,56", "$1234.56"),
        # Empty / non-numeric
        ("", ""),
        ("abc", "abc"),
    ])
    def test_number_format(self, normalizer, input_val, expected):
        """Given a number string, When normalized, Then standard format."""
        result = normalizer._normalize_number_format(input_val)
        assert result == expected

    def test_non_string_passthrough(self, normalizer):
        """Given non-string value, When _normalize_number_format, Then returned as-is."""
        assert normalizer._normalize_number_format(42) == 42


# ═══════════════════════════════════════════════════════════════
# 2. UNIT NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestUnitNormalization:
    """Tests unit parsing from value strings and GT headers."""

    def test_dollar_billion(self, normalizer):
        """Given '$10 billion', When unit normalized, Then value=10B, unit=USD."""
        claim = {"value": "$10 billion", "unit": None, "attribute": "Revenue"}
        result = normalizer._normalize_units(claim)
        assert result["value"] == "10000000000"
        assert result.get("unit") == "USD" or result.get("parsed_unit") == "USD"

    def test_euro_million(self, normalizer):
        """Given '€1.5mn', When unit normalized, Then value=1.5M."""
        claim = {"value": "€1.5mn", "unit": None, "attribute": "Revenue"}
        result = normalizer._normalize_units(claim)
        assert result["value"] == "1500000"

    def test_basis_points(self, normalizer):
        """Given '150 bps', When unit normalized, Then unit=bps with percentage_equivalent."""
        claim = {"value": "150 bps", "unit": None, "attribute": "Spread"}
        result = normalizer._normalize_units(claim)
        assert result.get("unit") == "bps"
        assert result.get("percentage_equivalent") == pytest.approx(1.5)

    def test_multiplier_suffix(self, normalizer):
        """Given '5.2x', When unit normalized, Then value=5.2, unit=x."""
        claim = {"value": "5.2x", "unit": None, "attribute": "Ratio"}
        result = normalizer._normalize_units(claim)
        assert result["value"] == "5.2"
        assert result.get("unit") == "x"

    def test_gt_header_unit_detection(self, normalizer):
        """Given GT header '(in millions)', When normalized, Then gt_unit_scale set."""
        claim = {"value": "100", "unit": None, "attribute": "Revenue"}
        gt_units = {"Revenue": "(in millions)"}
        result = normalizer._normalize_units(claim, gt_units)
        assert result.get("gt_unit_hint") == "(in millions)"
        assert result.get("gt_unit_scale") == 1e6

    def test_no_unit_passthrough(self, normalizer):
        """Given plain number, When unit normalized, Then no change."""
        claim = {"value": "42", "unit": None, "attribute": "Score"}
        result = normalizer._normalize_units(claim)
        assert result["value"] == "42"


# ═══════════════════════════════════════════════════════════════
# 3. PERCENTAGE / DECIMAL NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestPercentageNormalization:
    """Tests percentage vs decimal detection."""

    def test_decimal_with_percent_unit_corrected(self, normalizer):
        """Given value 0.75 with unit %, When normalized, Then value=75.0."""
        claim = {"value": 0.75, "unit": "%", "claim_type": "numeric", "attribute": "Margin"}
        result = normalizer._normalize_percentage(claim)
        assert result["value"] == pytest.approx(75.0)
        assert result.get("_pct_auto_corrected") is True

    def test_percentage_value_no_unit(self, normalizer):
        """Given value 75.15 without unit, When normalized, Then stays as-is."""
        claim = {"value": 75.15, "unit": None, "claim_type": "numeric", "attribute": "Margin"}
        result = normalizer._normalize_percentage(claim)
        assert result["value"] == 75.15

    def test_small_value_no_unit_flagged(self, normalizer):
        """Given value 0.75 without unit, When normalized, Then _possible_percentage flag set."""
        claim = {"value": 0.75, "unit": None, "claim_type": "numeric", "attribute": "Ratio"}
        result = normalizer._normalize_percentage(claim)
        assert result.get("_possible_percentage") is True

    def test_non_numeric_skipped(self, normalizer):
        """Given non-numeric claim_type, When normalized, Then unchanged."""
        claim = {"value": "high", "unit": None, "claim_type": "categorical", "attribute": "Rating"}
        result = normalizer._normalize_percentage(claim)
        assert result["value"] == "high"


# ═══════════════════════════════════════════════════════════════
# 4. DATE NORMALIZATION
# ═══════════════════════════════════════════════════════════════

class TestDateNormalization:
    """Tests date parsing into ISO 8601 format."""

    @pytest.mark.parametrize("input_val,expected_date,expected_precision", [
        # ISO dates
        ("2025-03-15", "2025-03-15", "day"),
        # US dates
        ("03/15/2025", "2025-03-15", "day"),
        # Named dates
        ("March 15, 2025", "2025-03-15", "day"),
        ("15 March 2025", "2025-03-15", "day"),
        # Month-Year
        ("March 2025", "2025-03-01", "month"),
        # Quarters
        ("Q1 2025", "2025-01-01", "quarter"),
        ("Q4 2024", "2024-10-01", "quarter"),
        ("2025Q1", "2025-01-01", "quarter"),
        # Fiscal years
        ("FY2025", "2025-01-01", "fiscal_year"),
        ("FY25", "2025-01-01", "fiscal_year"),
        # Half-years
        ("H1 2025", "2025-01-01", "half"),
        ("H2 2025", "2025-07-01", "half"),
        ("1H25", "2025-01-01", "half"),
        # Plain year
        ("2025", "2025-01-01", "year"),
    ])
    def test_date_normalization(self, normalizer, input_val, expected_date, expected_precision):
        """Given a date string, When normalized, Then ISO 8601 format with precision."""
        date_val, precision = normalizer._normalize_date(input_val)
        assert date_val == expected_date
        assert precision == expected_precision

    def test_none_value(self, normalizer):
        """Given None, When date normalized, Then returns (None, 'unknown')."""
        date_val, precision = normalizer._normalize_date(None)
        assert date_val is None
        assert precision == "unknown"

    def test_empty_string(self, normalizer):
        """Given empty string, When date normalized, Then returns (None, 'unknown')."""
        date_val, precision = normalizer._normalize_date("")
        assert date_val is None
        assert precision == "unknown"

    def test_unparseable(self, normalizer):
        """Given non-date string, When date normalized, Then returns (None, 'unknown')."""
        date_val, precision = normalizer._normalize_date("not a date")
        assert date_val is None
        assert precision == "unknown"

    def test_expand_year_2digit(self, normalizer):
        """Given 2-digit year, When expanded, Then correct 4-digit year."""
        assert ClaimNormalizer._expand_year("25") == 2025
        assert ClaimNormalizer._expand_year("99") == 1999
        assert ClaimNormalizer._expand_year("00") == 2000
        assert ClaimNormalizer._expand_year("50") == 2050
        assert ClaimNormalizer._expand_year("51") == 1951


# ═══════════════════════════════════════════════════════════════
# 5. QUALIFIER EXTRACTION
# ═══════════════════════════════════════════════════════════════

class TestQualifierExtraction:
    """Tests extraction of financial reporting qualifiers."""

    @pytest.mark.parametrize("text_field,expected_qualifier", [
        ("non-GAAP EPS", "non-GAAP"),
        ("adjusted revenue", "adjusted"),
        ("pro forma earnings", "pro forma"),
        ("as reported earnings", "as reported"),
        ("GAAP net income", "GAAP"),
        ("normalized margins", "normalized"),
        ("organic growth rate", "organic"),
    ])
    def test_qualifier_detection(self, normalizer, text_field, expected_qualifier):
        """Given claim with qualifier in text, When extracted, Then correct qualifier."""
        claim = {"claim_text": text_field, "attribute": "EPS"}
        result = normalizer._extract_qualifier(claim)
        assert result.get("context_qualifier") == expected_qualifier

    def test_existing_qualifier_not_overwritten(self, normalizer):
        """Given claim with existing qualifier, When extracted, Then not overwritten."""
        claim = {"claim_text": "non-GAAP EPS", "attribute": "EPS",
                 "context_qualifier": "adjusted"}
        result = normalizer._extract_qualifier(claim)
        assert result["context_qualifier"] == "adjusted"

    def test_no_qualifier(self, normalizer):
        """Given claim with no qualifier, When extracted, Then no qualifier set."""
        claim = {"claim_text": "Revenue was $10B", "attribute": "Revenue"}
        result = normalizer._extract_qualifier(claim)
        assert result.get("context_qualifier") is None


# ═══════════════════════════════════════════════════════════════
# 6. DEDUPLICATION
# ═══════════════════════════════════════════════════════════════

class TestDeduplication:
    """Tests claim deduplication."""

    def test_duplicate_removed(self, normalizer):
        """Given two identical claims, When dedup, Then one removed."""
        claims = [
            {"attribute": "Revenue", "claim_type": "numeric", "value": 100},
            {"attribute": "Revenue", "claim_type": "numeric", "value": 100},
        ]
        result, count = normalizer.deduplicate(claims)
        assert len(result) == 1
        assert count == 1

    def test_different_values_kept(self, normalizer):
        """Given claims with different values, When dedup, Then both kept."""
        claims = [
            {"attribute": "Revenue", "claim_type": "numeric", "value": 100},
            {"attribute": "Revenue", "claim_type": "numeric", "value": 200},
        ]
        result, count = normalizer.deduplicate(claims)
        assert len(result) == 2
        assert count == 0

    def test_different_attributes_kept(self, normalizer):
        """Given claims with different attributes, When dedup, Then both kept."""
        claims = [
            {"attribute": "Revenue", "claim_type": "numeric", "value": 100},
            {"attribute": "Profit", "claim_type": "numeric", "value": 100},
        ]
        result, count = normalizer.deduplicate(claims)
        assert len(result) == 2

    def test_empty_claims(self, normalizer):
        """Given empty list, When dedup, Then empty result."""
        result, count = normalizer.deduplicate([])
        assert result == []
        assert count == 0

    def test_normalize_value_for_dedup_numeric(self, normalizer):
        """Given numeric value, When normalized for dedup, Then rounded to 4 decimals."""
        assert normalizer._normalize_value_for_dedup(3.14159265) == str(round(3.14159265, 4))

    def test_normalize_value_for_dedup_none(self, normalizer):
        """Given None value, When normalized, Then 'none'."""
        assert normalizer._normalize_value_for_dedup(None) == "none"

    def test_normalize_value_for_dedup_list(self, normalizer):
        """Given list value, When normalized, Then sorted joined string."""
        result = normalizer._normalize_value_for_dedup(["b", "a", "c"])
        assert result == "a|b|c"


# ═══════════════════════════════════════════════════════════════
# 7. FULL PIPELINE
# ═══════════════════════════════════════════════════════════════

class TestFullNormalizationPipeline:
    """Tests end-to-end normalize() with all steps."""

    def test_full_pipeline(self, normalizer):
        """Given multiple claims, When normalize(), Then all steps applied."""
        claims = [
            {"value": "1.234,56", "claim_type": "numeric", "attribute": "Revenue",
             "unit": None, "claim_text": "non-GAAP revenue"},
            {"value": "Q1 2025", "claim_type": "date", "attribute": "Period",
             "unit": None, "claim_text": "as of Q1 2025"},
            {"value": "1.234,56", "claim_type": "numeric", "attribute": "Revenue",
             "unit": None, "claim_text": "non-GAAP revenue"},  # duplicate
        ]
        result, dedup_count = normalizer.normalize(claims)
        assert dedup_count == 1
        assert len(result) == 2
        # First claim: European format should be normalized
        rev_claim = [c for c in result if c.get("attribute") == "Revenue"][0]
        assert "1234.56" in str(rev_claim["value"])
        assert rev_claim.get("context_qualifier") == "non-GAAP"

    def test_empty_claims(self, normalizer):
        """Given empty list, When normalize(), Then empty result."""
        result, count = normalizer.normalize([])
        assert result == []
        assert count == 0

    def test_error_recovery(self, normalizer):
        """Given a claim that causes an error in processing, When normalized, Then original kept."""
        claims = [
            {"value": None, "claim_type": "numeric", "attribute": "Bad",
             "unit": "%"},
        ]
        result, count = normalizer.normalize(claims)
        assert len(result) == 1  # should not crash


# ═══════════════════════════════════════════════════════════════
# 8. EDGE CASES
# ═══════════════════════════════════════════════════════════════

class TestEdgeCases:
    """Tests edge cases: None values, empty strings, non-string values."""

    def test_safe_float_various_types(self):
        """Given various types, When _safe_float, Then correct conversion."""
        assert ClaimNormalizer._safe_float(42) == 42.0
        assert ClaimNormalizer._safe_float(3.14) == 3.14
        assert ClaimNormalizer._safe_float("1,234.56") == 1234.56
        assert ClaimNormalizer._safe_float("(50)") == -50.0
        assert ClaimNormalizer._safe_float(None) is None
        assert ClaimNormalizer._safe_float("") is None
        assert ClaimNormalizer._safe_float("abc") is None
        assert ClaimNormalizer._safe_float(True) == 1.0  # bool is valid numeric in Python

    def test_looks_like_date(self):
        """Given various values, When _looks_like_date, Then correct detection."""
        assert ClaimNormalizer._looks_like_date("2025-03-15") is True
        assert ClaimNormalizer._looks_like_date("FY2025") is True
        assert ClaimNormalizer._looks_like_date("Q1 2025") is True
        assert ClaimNormalizer._looks_like_date("March 2025") is True
        assert ClaimNormalizer._looks_like_date("03/15/2025") is True
        assert ClaimNormalizer._looks_like_date("hello") is False
        assert ClaimNormalizer._looks_like_date(42) is False
        assert ClaimNormalizer._looks_like_date("") is False

    def test_parse_header_unit_scale(self, normalizer):
        """Given header unit strings, When parsed, Then correct scale."""
        assert normalizer._parse_header_unit_scale("(in millions)") == 1e6
        assert normalizer._parse_header_unit_scale("000s") == 1e3
        assert normalizer._parse_header_unit_scale("(bn)") == 1e9
        assert normalizer._parse_header_unit_scale("") is None
        assert normalizer._parse_header_unit_scale("(%)") is None  # not a scale
