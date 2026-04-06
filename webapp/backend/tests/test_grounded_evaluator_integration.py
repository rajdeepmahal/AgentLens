"""
Integration tests for GroundedEvaluator.

Tests the full evaluate() pipeline with mocked LLM responses.
Covers every GT format, content mode, and edge case a QA would validate.
No real API calls — deterministic and fast.
"""
import json
import pytest
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, patch

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.grounded_evaluator import GroundedEvaluator, GroundingResult
from app.services.claim_extractor import ClaimExtractor


evaluator = GroundedEvaluator()


def _parse_claims_json(claims_json_str):
    """Parse a JSON string of claims and return (claims_list, verifiable_sentence_count)."""
    parsed = json.loads(claims_json_str)
    claims = parsed.get("claims", [])
    return (claims, max(1, len(claims)))


# ═══════════════════════════════════════════════════════════════
# 1. GT FORMAT DETECTION
#    Verifies _detect_gt_format correctly identifies pivoted vs flat
#    for ANY domain's column naming.
# ═══════════════════════════════════════════════════════════════

class TestDetectGTFormat:

    @pytest.mark.parametrize("columns,expect_pivoted,expect_metric,expect_value", [
        # Pivoted — metric_name + metric_value
        (["ID", "METRIC_NAME", "METRIC_VALUE", "DATE"], True, "METRIC_NAME", "METRIC_VALUE"),
        # Pivoted — indicator_label + indicator_value
        (["indicator_label", "indicator_value", "period"], True, "indicator_label", "indicator_value"),
        # Pivoted — mixed case
        (["Measure Name", "Measure Value", "Region"], True, "Measure Name", "Measure Value"),
        # Pivoted — keyword-only columns (e.g., "metric" as column name)
        (["metric", "value", "year"], True, "metric", "value"),
        # Flat — no name/value pair
        (["revenue", "profit", "employees", "year"], False, None, None),
        # Flat — has 'value' but no metric name column
        (["city", "population", "value"], False, None, None),
        # Edge: empty columns
        ([], False, None, None),
    ])
    def test_format_detection(self, columns, expect_pivoted, expect_metric, expect_value):
        is_pivoted, mc, vc = GroundedEvaluator._detect_gt_format(columns)
        assert is_pivoted == expect_pivoted, f"columns={columns}: expected pivoted={expect_pivoted}"
        if expect_pivoted:
            assert mc == expect_metric
            assert vc == expect_value


# ═══════════════════════════════════════════════════════════════
# 2. FULL PIPELINE — STRUCTURED PIVOTED GT
#    Mocks both LLM calls (claim extraction + resolution map)
#    to test the complete evaluate() flow.
# ═══════════════════════════════════════════════════════════════

class TestFullPipelineStructuredPivoted:
    """Pivoted GT with dictionary — the most complex path."""

    GT_ROWS = [
        {"REGION": "West", "YEAR": 2024, "METRIC_NAME": "Satisfaction Score", "METRIC_VALUE": 4.2},
        {"REGION": "West", "YEAR": 2025, "METRIC_NAME": "Satisfaction Score", "METRIC_VALUE": 4.5},
        {"REGION": "East", "YEAR": 2024, "METRIC_NAME": "Satisfaction Score", "METRIC_VALUE": 3.8},
        {"REGION": "West", "YEAR": 2024, "METRIC_NAME": "Response Time", "METRIC_VALUE": 120},
        {"REGION": "West", "YEAR": 2025, "METRIC_NAME": "Response Time", "METRIC_VALUE": 95},
    ]
    GT_COLS = list(GT_ROWS[0].keys())
    SYNONYM_MAP = {
        "Customer Satisfaction": ["satisfaction score", "CSAT", "customer happiness"],
        "Avg Response Time": ["response time", "average response", "reply time"],
    }

    @pytest.mark.asyncio
    async def test_correct_claim_passes(self):
        """Agent states correct value → PASS."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Satisfaction Score", "value": 4.5,
             "unit": None, "period_context": "2025", "quote": "score is 4.5"},
        ]
        mock_resolution = json.dumps({
            "Customer Satisfaction": "Satisfaction Score",
            "Avg Response Time": "Response Time",
        })

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_resolution) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="The satisfaction score is 4.5 for 2025.",
                user_query="What is the satisfaction score?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=self.SYNONYM_MAP, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"
        assert result.passed_claims == 1
        assert result.failed_claims == 0

    @pytest.mark.asyncio
    async def test_wrong_value_fails(self):
        """Agent states wrong value → FAIL."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Satisfaction Score", "value": 9.9,
             "unit": None, "period_context": "2025", "quote": "score is 9.9"},
        ]
        mock_resolution = json.dumps({"Customer Satisfaction": "Satisfaction Score"})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_resolution) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="The satisfaction score is 9.9.",
                user_query="What is the satisfaction score?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=self.SYNONYM_MAP, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict in ("fail", "partial")
        assert result.failed_claims >= 1

    @pytest.mark.asyncio
    async def test_synonym_resolves_through_dictionary(self):
        """Agent uses synonym 'CSAT' → resolves through dictionary → PASS."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "CSAT", "value": 4.2,
             "unit": None, "period_context": "2024", "quote": "CSAT is 4.2"},
        ]
        mock_resolution = json.dumps({"Customer Satisfaction": "Satisfaction Score"})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_resolution) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="The CSAT is 4.2 for 2024.",
                user_query="What is customer satisfaction?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=self.SYNONYM_MAP, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_context_selects_correct_period(self):
        """'2024' context picks year=2024 row, '2025' picks year=2025 row."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Response Time", "value": 120,
             "unit": "ms", "period_context": "2024", "quote": "120ms in 2024"},
            {"claim_type": "numeric", "attribute": "Response Time", "value": 95,
             "unit": "ms", "period_context": "2025", "quote": "95ms in 2025"},
        ]
        mock_resolution = json.dumps({"Avg Response Time": "Response Time"})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 2)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_resolution) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="Response time was 120ms in 2024 and 95ms in 2025.",
                user_query="What is the response time trend?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=self.SYNONYM_MAP, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"
        assert result.passed_claims == 2

    @pytest.mark.asyncio
    async def test_no_claims_extracted(self):
        """Agent response has no verifiable claims → no_claims verdict."""
        mock_resolution = json.dumps({})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=([], 0)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_resolution) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="I'm not sure about that. Let me check.",
                user_query="What is the satisfaction?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=self.SYNONYM_MAP, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "no_claims"

    @pytest.mark.asyncio
    async def test_metadata_claim_verified(self):
        """Agent claims region='West' → metadata column match → PASS."""
        claims_list = [
            {"claim_type": "categorical", "attribute": "Region", "value": "West",
             "unit": None, "period_context": None, "quote": "in the West region"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):
            # synonym_map={} is falsy → no resolution map call
            result = await evaluator.evaluate(
                agent_response="The score in the West region is 4.5.",
                user_query="Tell me about West region.",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map={}, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        # Region claim should be verified via metadata
        assert any(c.verdict == "pass" for c in result.claims)


# ═══════════════════════════════════════════════════════════════
# 3. FULL PIPELINE — STRUCTURED FLAT GT (no pivoting)
# ═══════════════════════════════════════════════════════════════

class TestFullPipelineStructuredFlat:
    """Flat GT: each column IS a metric (no name/value column pair)."""

    GT_ROWS = [
        {"company": "Acme", "revenue": 5000000, "employees": 250, "founded": "1998"},
    ]
    GT_COLS = list(GT_ROWS[0].keys())

    @pytest.mark.asyncio
    async def test_flat_column_match(self):
        """Agent says 'revenue is 5M' → matches 'revenue' column → PASS."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "revenue", "value": 5000000,
             "unit": "$", "period_context": None, "quote": "revenue is $5M"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            result = await evaluator.evaluate(
                agent_response="Acme's revenue is $5M.",
                user_query="What is Acme's revenue?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"
        assert result.passed_claims == 1

    @pytest.mark.asyncio
    async def test_flat_string_match(self):
        """Agent says 'founded in 1998' → matches 'founded' column → PASS."""
        claims_list = [
            {"claim_type": "categorical", "attribute": "founded", "value": "1998",
             "unit": None, "period_context": None, "quote": "founded in 1998"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            result = await evaluator.evaluate(
                agent_response="Acme was founded in 1998.",
                user_query="When was Acme founded?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"


# ═══════════════════════════════════════════════════════════════
# 4. FULL PIPELINE — UNSTRUCTURED GT (semantic verification)
# ═══════════════════════════════════════════════════════════════

class TestFullPipelineUnstructured:
    """Unstructured GT (PDF/TXT body text) → semantic verification via LLM."""

    RAW_TEXT = (
        "The company was founded in 2003 by Jane Smith. "
        "Headquarters are in Portland, Oregon. "
        "Annual revenue reached $12M in FY2024. "
        "The company has 150 full-time employees."
    )

    @pytest.mark.asyncio
    async def test_semantic_verification_pass(self):
        """Claims verified against raw text → PASS."""
        claims_list = [
            {"claim_type": "categorical", "attribute": "Founder", "value": "Jane Smith",
             "unit": None, "period_context": None, "quote": "founded by Jane Smith"},
            {"claim_type": "categorical", "attribute": "Headquarters", "value": "Portland, Oregon",
             "unit": None, "period_context": None, "quote": "in Portland, Oregon"},
        ]
        mock_semantic = json.dumps({"results": [
            {"claim_index": 0, "verdict": "pass", "matched_gt_value": "Jane Smith", "relevant_excerpt": "founded by Jane Smith"},
            {"claim_index": 1, "verdict": "pass", "matched_gt_value": "Portland, Oregon", "relevant_excerpt": "in Portland, Oregon"},
        ]})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 2)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_semantic) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="The company was founded by Jane Smith in Portland, Oregon.",
                user_query="Who founded the company?",
                gt_rows=[], gt_columns=[],
                gt_raw_text=self.RAW_TEXT, content_mode="unstructured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"
        assert result.passed_claims == 2

    @pytest.mark.asyncio
    async def test_semantic_verification_fail(self):
        """Agent states wrong fact → semantic verification → FAIL."""
        claims_list = [
            {"claim_type": "categorical", "attribute": "Headquarters", "value": "New York",
             "unit": None, "period_context": None, "quote": "based in New York"},
        ]
        mock_semantic = json.dumps({"results": [
            {"claim_index": 0, "verdict": "fail", "matched_gt_value": "Portland, Oregon", "relevant_excerpt": "headquartered in Portland, Oregon"},
        ]})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_semantic) as mock_llm:

            result = await evaluator.evaluate(
                agent_response="The company is based in New York.",
                user_query="Where is the company?",
                gt_rows=[], gt_columns=[],
                gt_raw_text=self.RAW_TEXT, content_mode="unstructured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict in ("fail", "partial")


# ═══════════════════════════════════════════════════════════════
# 5. FULL PIPELINE — MIXED GT (tables + text)
# ═══════════════════════════════════════════════════════════════

class TestFullPipelineMixed:
    """Mixed GT: structured claims check tables, unmatched fall back to text."""

    GT_ROWS = [
        {"METRIC_NAME": "Headcount", "METRIC_VALUE": 150},
    ]
    GT_COLS = list(GT_ROWS[0].keys())
    RAW_TEXT = "The company was founded in 2003 by Jane Smith in Portland."

    @pytest.mark.asyncio
    async def test_structured_matched_then_semantic_fallback(self):
        """Headcount matches table, Founder falls back to semantic."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Headcount", "value": 150,
             "unit": None, "period_context": None, "quote": "150 employees"},
            {"claim_type": "categorical", "attribute": "Founder", "value": "Jane Smith",
             "unit": None, "period_context": None, "quote": "founded by Jane Smith"},
        ]
        # Semantic batch only receives the unmatched Founder claim (index 0 in the batch)
        mock_semantic = json.dumps({"results": [
            {"claim_index": 0, "verdict": "pass", "matched_gt_value": "Jane Smith", "relevant_excerpt": "founded by Jane Smith"},
        ]})

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 2)) as mock_extract, \
             patch.object(evaluator, "_call_openai", new_callable=AsyncMock, return_value=mock_semantic) as mock_llm:
            # synonym_map={} is falsy → no resolution map call
            # _call_openai only called for semantic batch for unmatched claims

            result = await evaluator.evaluate(
                agent_response="There are 150 employees. Founded by Jane Smith.",
                user_query="Tell me about the company.",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=self.RAW_TEXT, content_mode="mixed",
                synonym_map={}, tolerance=2.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"
        assert result.passed_claims == 2


# ═══════════════════════════════════════════════════════════════
# 6. NO DICTIONARY — direct matching only
# ═══════════════════════════════════════════════════════════════

class TestNoDictionary:
    """When no synonym dictionary is provided, only exact/normalized matching works."""

    GT_ROWS = [
        {"METRIC_NAME": "Customer Score", "METRIC_VALUE": 92},
        {"METRIC_NAME": "Retention Rate", "METRIC_VALUE": 0.85},
    ]
    GT_COLS = list(GT_ROWS[0].keys())

    @pytest.mark.asyncio
    async def test_exact_match_no_dict(self):
        claims_list = [
            {"claim_type": "numeric", "attribute": "Customer Score", "value": 92,
             "unit": None, "period_context": None, "quote": "score is 92"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            result = await evaluator.evaluate(
                agent_response="The customer score is 92.",
                user_query="What is the customer score?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_unresolvable_synonym_no_dict(self):
        """Without dictionary, 'CSAT' can't resolve to 'Customer Score'."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "CSAT", "value": 92,
             "unit": None, "period_context": None, "quote": "CSAT is 92"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            result = await evaluator.evaluate(
                agent_response="The CSAT is 92.",
                user_query="What is the CSAT?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        # CSAT can't resolve without dictionary
        assert result.passed_claims == 0


# ═══════════════════════════════════════════════════════════════
# 7. TOLERANCE MODES
# ═══════════════════════════════════════════════════════════════

class TestToleranceModes:

    GT_ROWS = [{"METRIC_NAME": "Score", "METRIC_VALUE": 100.0}]
    GT_COLS = list(GT_ROWS[0].keys())

    async def _run(self, value, tolerance, mode):
        claims_list = [
            {"claim_type": "numeric", "attribute": "Score", "value": value,
             "unit": None, "period_context": None, "quote": f"score is {value}"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            return await evaluator.evaluate(
                agent_response=f"The score is {value}.",
                user_query="What is the score?",
                gt_rows=self.GT_ROWS, gt_columns=self.GT_COLS,
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=tolerance, tolerance_mode=mode,
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

    @pytest.mark.asyncio
    async def test_tight_percent_tolerance_pass(self):
        result = await self._run(100.5, 1.0, "percent")  # 0.5% off
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_tight_percent_tolerance_fail(self):
        result = await self._run(105.0, 1.0, "percent")  # 5% off
        assert result.failed_claims >= 1

    @pytest.mark.asyncio
    async def test_absolute_tolerance_pass(self):
        result = await self._run(100.8, 1.0, "absolute")  # 0.8 off, within 1.0
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_absolute_tolerance_fail(self):
        result = await self._run(102.0, 1.0, "absolute")  # 2.0 off, outside 1.0
        assert result.failed_claims >= 1

    @pytest.mark.asyncio
    async def test_zero_tolerance_exact_only(self):
        result = await self._run(100.0, 0.0, "percent")
        assert result.verdict == "pass"


# ═══════════════════════════════════════════════════════════════
# 8. EDGE CASES
# ═══════════════════════════════════════════════════════════════

class TestEdgeCases:

    @pytest.mark.asyncio
    async def test_empty_gt_rows(self):
        """Empty GT data → all claims unmatched."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Score", "value": 42,
             "unit": None, "period_context": None, "quote": "42"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 1)):

            result = await evaluator.evaluate(
                agent_response="The score is 42.",
                user_query="What is the score?",
                gt_rows=[], gt_columns=[],
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "unmatched"

    @pytest.mark.asyncio
    async def test_empty_agent_response(self):
        """Agent says nothing verifiable → no_claims."""

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=([], 0)):

            result = await evaluator.evaluate(
                agent_response="I don't have that information.",
                user_query="What is X?",
                gt_rows=[{"METRIC_NAME": "X", "METRIC_VALUE": 10}],
                gt_columns=["METRIC_NAME", "METRIC_VALUE"],
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "no_claims"

    @pytest.mark.asyncio
    async def test_mixed_pass_and_fail(self):
        """Some claims pass, some fail → partial verdict."""
        claims_list = [
            {"claim_type": "numeric", "attribute": "Score", "value": 100,
             "unit": None, "period_context": None, "quote": "100"},
            {"claim_type": "numeric", "attribute": "Score", "value": 999,
             "unit": None, "period_context": None, "quote": "999"},
        ]

        with patch("app.services.claim_extractor.ClaimExtractor.extract", new_callable=AsyncMock, return_value=(claims_list, 2)):

            result = await evaluator.evaluate(
                agent_response="Score is 100. Wait actually 999.",
                user_query="What is the score?",
                gt_rows=[{"METRIC_NAME": "Score", "METRIC_VALUE": 100}],
                gt_columns=["METRIC_NAME", "METRIC_VALUE"],
                gt_raw_text=None, content_mode="structured",
                synonym_map=None, tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="fake-key",
            )

        assert result.verdict == "partial"
        assert result.passed_claims >= 1
        assert result.failed_claims >= 1


# ═══════════════════════════════════════════════════════════════
# 9. GT PARSER — contract tests for each file format
# ═══════════════════════════════════════════════════════════════

class TestGroundTruthParser:
    """Tests that the parser produces correct ParseResult for each format."""

    def test_csv_produces_structured(self, tmp_path):
        from app.services.ground_truth_parser import GroundTruthParser
        csv_file = tmp_path / "data.csv"
        csv_file.write_text("name,score,grade\nAlice,95,A\nBob,82,B\n")

        parser = GroundTruthParser()
        result = parser.parse(str(csv_file), "data.csv")

        assert result.content_mode == "structured"
        assert result.row_count == 2
        assert result.col_count == 3
        assert set(result.columns) == {"name", "score", "grade"}
        assert len(result.preview_rows) == 2

    def test_txt_prose_produces_unstructured(self, tmp_path):
        from app.services.ground_truth_parser import GroundTruthParser
        txt_file = tmp_path / "doc.txt"
        txt_file.write_text(
            "The company was founded in 2003 by Jane Smith.\n"
            "Revenue reached $12M in FY2024.\n"
            "Headquarters are in Portland, Oregon.\n"
        )

        parser = GroundTruthParser()
        result = parser.parse(str(txt_file), "doc.txt")

        assert result.content_mode == "unstructured"
        assert result.raw_text is not None
        assert "Jane Smith" in result.raw_text
        assert result.row_count == 0

    def test_txt_delimited_produces_structured(self, tmp_path):
        from app.services.ground_truth_parser import GroundTruthParser
        tsv_file = tmp_path / "data.txt"
        tsv_file.write_text("name\tscore\tgrade\nAlice\t95\tA\nBob\t82\tB\n")

        parser = GroundTruthParser()
        result = parser.parse(str(tsv_file), "data.txt")

        assert result.content_mode == "structured"
        assert result.row_count == 2

    def test_empty_file(self, tmp_path):
        from app.services.ground_truth_parser import GroundTruthParser
        empty = tmp_path / "empty.txt"
        empty.write_text("")

        parser = GroundTruthParser()
        result = parser.parse(str(empty), "empty.txt")

        assert result.content_mode == "unstructured"
        assert result.row_count == 0

    def test_data_dictionary_parsing(self, tmp_path):
        from app.services.ground_truth_parser import GroundTruthParser
        dict_file = tmp_path / "dict.csv"
        dict_file.write_text(
            'metric_name,synonyms\n'
            'Revenue,"[""Sales"", ""Top line""]"\n'
            'Profit,"[""Net income"", ""Bottom line""]"\n'
        )

        parser = GroundTruthParser()
        syn_map = parser.parse_data_dictionary(str(dict_file), "dict.csv")

        assert "Revenue" in syn_map
        assert "Sales" in syn_map["Revenue"]
        assert "Top line" in syn_map["Revenue"]
        assert "Profit" in syn_map
        assert "Net income" in syn_map["Profit"]

    def test_unsupported_extension_falls_back(self):
        """Given an unsupported extension, When parsed, Then falls back gracefully."""
        from app.services.ground_truth_parser import GroundTruthParser
        parser = GroundTruthParser()
        result = parser.parse("/fake/path", "data.xyz")
        assert result.content_mode == "unstructured"
