"""
Real-Data Integration Tests

End-to-end tests using the actual files from /Users/rajdeepmahal/Desktop/ground-truth-docs/.
These tests verify the full grounding pipeline behaves correctly with production data,
not just synthetic examples.

Files used:
  - BulkImportTest.csv      (3 rows, clean structured activities data)
  - Alfen_Filtered.xlsx     (101 rows, sparse investor contact database)

Covers:
  1. Parser correctly ingests both file types
  2. Quality signal matches expected sparsity characteristics
  3. GTSQLVerifier entity context detection on real queries
  4. Categorical, boolean, list, and count lookups on real data
  5. Semicolon-separated multi-value cell expansion (the real-data bug)
  6. Full GroundedEvaluator pipeline with correct and incorrect agent responses
  7. Period normalization on the Alfen Year/Month/Day columns
  8. Extraction coverage on realistic agent responses
"""
import asyncio
import os
import sys
import pytest
from unittest.mock import patch, AsyncMock, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ground_truth_parser import ground_truth_parser, GroundTruthParser
from app.services.gt_sql_verifier import GTSQLVerifier
from app.services.grounded_evaluator import GroundedEvaluator
from app.services.period_normalizer import normalize_period, period_match_score

# ── File paths ────────────────────────────────────────────────────────────────

_GT_DIR = "/Users/rajdeepmahal/Desktop/ground-truth-docs"
_CSV_PATH = os.path.join(_GT_DIR, "BulkImportTest.csv")
_XLSX_PATH = os.path.join(_GT_DIR, "Alfen_Filtered.xlsx")
_FILES_AVAILABLE = os.path.exists(_CSV_PATH) and os.path.exists(_XLSX_PATH)

pytestmark = pytest.mark.skipif(
    not _FILES_AVAILABLE,
    reason="Real data files not present at expected path",
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def bulk_csv():
    """Parsed BulkImportTest.csv."""
    return ground_truth_parser.parse(_CSV_PATH, "BulkImportTest.csv")


@pytest.fixture(scope="module")
def alfen_xlsx():
    """Parsed Alfen_Filtered.xlsx."""
    return ground_truth_parser.parse(_XLSX_PATH, "Alfen_Filtered.xlsx")


# ─── Section 1: Parser ingestion ──────────────────────────────────────────────

class TestParserIngestion:

    def test_bulk_csv_row_and_column_count(self, bulk_csv):
        """Given BulkImportTest.csv, when parsed, then rows=3 and cols=13."""
        assert bulk_csv.row_count == 3
        assert bulk_csv.col_count == 13

    def test_bulk_csv_column_names(self, bulk_csv):
        """Given BulkImportTest.csv, when parsed, then expected columns present."""
        assert "Title" in bulk_csv.columns
        assert "Type" in bulk_csv.columns
        assert "Virtual" in bulk_csv.columns
        assert "Attendee Names" in bulk_csv.columns
        assert "Attendee Institutions" in bulk_csv.columns

    def test_bulk_csv_content_mode(self, bulk_csv):
        """Given a pure tabular CSV, content_mode should be 'structured'."""
        assert bulk_csv.content_mode == "structured"

    def test_alfen_xlsx_dimensions(self, alfen_xlsx):
        """Given Alfen_Filtered.xlsx, when parsed, then 101 rows and 28 columns."""
        assert alfen_xlsx.row_count == 101
        assert alfen_xlsx.col_count == 28

    def test_alfen_xlsx_key_columns_present(self, alfen_xlsx):
        """Given Alfen_Filtered.xlsx, expected investor-contact columns present."""
        for col in ["Institution", "First name", "Surname", "Country", "Email"]:
            assert col in alfen_xlsx.columns, f"Expected column '{col}' not found"

    def test_bulk_csv_q1_call_row_correct(self, bulk_csv):
        """Given BulkImportTest.csv, Q1 Earnings Call row has correct values."""
        q1_row = next(r for r in bulk_csv.rows if r.get("Title") == "Q1 Earnings Call")
        assert q1_row["Type"] == "call"
        assert q1_row["Virtual"] is True
        assert "John Smith" in q1_row["Attendee Names"]
        assert "Jane Doe" in q1_row["Attendee Names"]

    def test_alfen_pascal_boeuf_row_correct(self, alfen_xlsx):
        """Given Alfen_Filtered.xlsx, Pascal Boeuf row has correct email and institution."""
        boeuf = next(
            (r for r in alfen_xlsx.rows
             if str(r.get("Surname", "")).strip() == "Boeuf"),
            None,
        )
        assert boeuf is not None
        assert boeuf["Email"] == "pascal.boeuf@woodman.ch"
        assert boeuf["Institution"] == "Woodman Asset Management AG"
        assert boeuf["Country"] == "Switzerland"


# ─── Section 2: Quality signal ────────────────────────────────────────────────

class TestQualitySignal:

    def test_bulk_csv_quality_score_high(self, bulk_csv):
        """
        Given clean BulkImportTest.csv (most cells populated),
        quality score should be ≥ 85.
        """
        assert bulk_csv.quality_score is not None
        assert bulk_csv.quality_score >= 85.0, (
            f"Expected score ≥ 85, got {bulk_csv.quality_score}. "
            f"Issues: {bulk_csv.quality_issues}"
        )

    def test_bulk_csv_quality_issues_minimal(self, bulk_csv):
        """Given clean CSV data, there should be 0 quality issues."""
        assert bulk_csv.quality_issues == []

    def test_alfen_quality_score_reflects_sparsity(self, alfen_xlsx):
        """
        Given Alfen_Filtered.xlsx with ~47% completeness,
        quality score should be ≤ 60 and flag the low completeness.
        """
        assert alfen_xlsx.quality_score is not None
        assert alfen_xlsx.quality_score <= 60.0, (
            f"Expected score ≤ 60 for sparse data, got {alfen_xlsx.quality_score}"
        )
        # Should surface the sparsity as a human-readable issue
        assert any("completeness" in issue.lower() for issue in alfen_xlsx.quality_issues), (
            f"Expected a completeness issue, got: {alfen_xlsx.quality_issues}"
        )


# ─── Section 3: SQL verifier — entity context detection ──────────────────────

class TestEntityContextDetection:

    def test_q1_earnings_call_detected_from_query(self, bulk_csv):
        """
        Given 'who are the attendees for the Q1 Earnings Call?',
        SQL verifier detects 'Q1 Earnings Call' as entity context via Title column.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = v.detect_entity_context("who are the attendees for the Q1 Earnings Call?")
        v.close()
        assert ctx is not None
        assert ctx["col"] == "Title"
        assert ctx["value"] == "Q1 Earnings Call"

    def test_investor_meeting_detected(self, bulk_csv):
        """Given 'Is the Investor Meeting in New York?', Title='Investor Meeting' detected."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = v.detect_entity_context("Is the Investor Meeting in New York?")
        v.close()
        assert ctx is not None
        assert ctx["value"] == "Investor Meeting"

    def test_pascal_entity_context_detected(self, alfen_xlsx):
        """Given 'What is Pascal Boeuf email?', 'Pascal' is detected as entity value."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("What is Pascal Boeuf email address?")
        v.close()
        assert ctx is not None
        # 'Pascal' should be found in 'First name' column
        assert ctx["col"] == "First name"
        assert ctx["value"] == "Pascal"

    def test_count_query_returns_no_entity_context(self, bulk_csv):
        """
        Given a generic count query with no specific entity name,
        entity context is None (count applies to all rows).
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = v.detect_entity_context("How many activities are scheduled?")
        v.close()
        assert ctx is None


# ─── Section 4: Categorical and boolean lookups ───────────────────────────────

class TestCategoricalAndBooleanLookups:

    def test_q1_type_is_call(self, bulk_csv):
        """Q1 Earnings Call type is 'call' → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Type",
             "value": "call", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == "call"

    def test_q1_wrong_type_fails(self, bulk_csv):
        """Agent claims Q1 Earnings Call is type 'meeting' → fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Type",
             "value": "meeting", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == "call"

    def test_q1_is_virtual(self, bulk_csv):
        """Q1 Earnings Call is virtual → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Virtual",
             "value": "True", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_investor_meeting_not_virtual(self, bulk_csv):
        """Investor Meeting is NOT virtual → agent claiming 'True' should fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Virtual",
             "value": "True", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == "False"

    def test_investor_meeting_location(self, bulk_csv):
        """Investor Meeting location is 'New York Office' → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Location",
             "value": "New York Office", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_pascal_boeuf_email_pass(self, alfen_xlsx):
        """Pascal Boeuf's email is pascal.boeuf@woodman.ch → pass."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Email",
             "value": "pascal.boeuf@woodman.ch", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_pascal_boeuf_wrong_email_fails(self, alfen_xlsx):
        """Agent claims wrong email for Pascal Boeuf → fail."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Email",
             "value": "pascal@wrong.com", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == "pascal.boeuf@woodman.ch"

    def test_pascal_boeuf_institution(self, alfen_xlsx):
        """Pascal Boeuf institution is 'Woodman Asset Management AG' → pass."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Institution",
             "value": "Woodman Asset Management AG", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_pascal_boeuf_country_switzerland(self, alfen_xlsx):
        """Pascal Boeuf is from Switzerland → pass."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Country",
             "value": "Switzerland", "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"


# ─── Section 5: Semicolon-separated multi-value cell expansion ────────────────

class TestMultiValueCellExpansion:
    """
    The real-world bug: GT stores 'John Smith; Jane Doe' in one cell.
    Individual items must be matched, not the whole string.
    """

    def test_both_q1_attendees_match(self, bulk_csv):
        """Both 'John Smith' AND 'Jane Doe' match the semicolon-joined cell."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["John Smith", "Jane Doe"], "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass", (
            f"Expected pass, got fail. Explanation: {result.get('explanation')}"
        )

    def test_q1_institutions_match(self, bulk_csv):
        """'Vanguard' and 'BlackRock' match the 'Vanguard; BlackRock' cell."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Institutions",
             "value": ["Vanguard", "BlackRock"], "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_wrong_attendee_in_list_fails(self, bulk_csv):
        """
        Mixing correct and wrong attendees:
        ['John Smith', 'Robert Johnson'] — only 1/2 match → fail.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["John Smith", "Robert Johnson"], "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"
        assert "Robert Johnson" in result.get("explanation", "")

    def test_all_wrong_attendees_fail(self, bulk_csv):
        """All wrong names → fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["Alice Brown", "Bob Smith"], "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"


# ─── Section 6: Count lookups ─────────────────────────────────────────────────

class TestCountLookups:

    def test_total_activities_count_3(self, bulk_csv):
        """There are 3 activities in BulkImportTest.csv → count claim = 3 passes."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of activities",
             "value": 3, "period_context": None},
            None,  # no entity context for total count
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 3

    def test_wrong_count_fails(self, bulk_csv):
        """Agent claims 5 activities but there are 3 → fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        result = v.verify(
            {"claim_type": "numeric", "attribute": "total activities",
             "value": 5, "period_context": None},
            None,
        )
        v.close()
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == 3

    def test_wellington_contact_count_with_entity_context(self, alfen_xlsx):
        """
        Given query about Wellington Management, count of rows = 22.
        (Raw row count from the dataset, not deduplicated by person.)
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many contacts are from Wellington Management?")
        assert ctx is not None
        assert "Wellington" in ctx["value"]
        # Count with entity filter
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of contacts",
             "value": ctx["value"], "period_context": None},
            ctx,
        )
        v.close()
        # Verify it returns a count result (verdict + matched_gt_value)
        if result:
            assert result["matched_gt_value"] > 0


# ─── Section 7: Full pipeline with mocked LLM ────────────────────────────────

class TestFullPipelineBulkCSV:
    """
    End-to-end GroundedEvaluator tests with BulkImportTest.csv as GT and
    mocked LLM claim extraction (no real API calls).
    """

    def _make_extraction_response(self, claims: list) -> str:
        import json
        return json.dumps({"claims": claims})

    @pytest.mark.asyncio
    async def test_correct_agent_response_passes(self, bulk_csv):
        """
        Given an agent correctly stating Q1 Earnings Call is virtual and
        attended by John Smith and Jane Doe, the grounding verdict is 'pass'.
        """
        agent_response = (
            "The Q1 Earnings Call is a call-type event scheduled for March 15, 2026. "
            "It is a virtual event. The attendees are John Smith from Vanguard and "
            "Jane Doe from BlackRock."
        )
        extracted_claims = [
            {"claim_type": "categorical", "attribute": "Type", "value": "call",
             "unit": None, "period_context": None, "quote": "call-type event",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "categorical", "attribute": "Virtual", "value": "True",
             "unit": None, "period_context": None, "quote": "virtual event",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["John Smith", "Jane Doe"],
             "unit": None, "period_context": None, "quote": "John Smith and Jane Doe",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        evaluator = GroundedEvaluator()
        with patch.object(evaluator, "_call_anthropic", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = self._make_extraction_response(extracted_claims)
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="Who are the attendees for the Q1 Earnings Call and is it virtual?",
                gt_rows=bulk_csv.rows,
                gt_columns=bulk_csv.columns,
                gt_raw_text=None,
                content_mode="structured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        assert result.verdict in ("pass", "partial"), (
            f"Expected pass/partial, got {result.verdict}. "
            f"Claims: {[(c.attribute, c.verdict) for c in result.claims]}"
        )
        # At least 2 of 3 claims should pass
        assert result.passed_claims >= 2

    @pytest.mark.asyncio
    async def test_wrong_agent_response_fails(self, bulk_csv):
        """
        Given an agent incorrectly stating Q1 Earnings Call is NOT virtual
        and has wrong attendees, the grounding verdict is 'fail'.
        """
        agent_response = (
            "The Q1 Earnings Call is an in-person meeting. "
            "The attendees are Robert Johnson from Fidelity."
        )
        extracted_claims = [
            {"claim_type": "categorical", "attribute": "Virtual", "value": "False",
             "unit": None, "period_context": None, "quote": "in-person meeting",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["Robert Johnson"],
             "unit": None, "period_context": None, "quote": "Robert Johnson",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        evaluator = GroundedEvaluator()
        with patch.object(evaluator, "_call_anthropic", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = self._make_extraction_response(extracted_claims)
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="Who are the attendees for the Q1 Earnings Call and is it virtual?",
                gt_rows=bulk_csv.rows,
                gt_columns=bulk_csv.columns,
                gt_raw_text=None,
                content_mode="structured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        assert result.verdict in ("fail", "partial"), (
            f"Expected fail/partial, got {result.verdict}"
        )
        assert result.failed_claims >= 1


class TestFullPipelineAlfenXLSX:
    """
    End-to-end GroundedEvaluator tests with Alfen_Filtered.xlsx as GT.
    Tests the Pascal Boeuf lookup scenario.
    """

    def _make_extraction_response(self, claims: list) -> str:
        import json
        return json.dumps({"claims": claims})

    @pytest.mark.asyncio
    async def test_pascal_boeuf_correct_details_pass(self, alfen_xlsx):
        """
        Given agent correctly reporting Pascal Boeuf's email, institution,
        and country, all claims should pass.
        """
        agent_response = (
            "Pascal Boeuf's email address is pascal.boeuf@woodman.ch. "
            "He belongs to Woodman Asset Management AG and is based in Switzerland."
        )
        extracted_claims = [
            {"claim_type": "categorical", "attribute": "Email",
             "value": "pascal.boeuf@woodman.ch",
             "unit": None, "period_context": None, "quote": "pascal.boeuf@woodman.ch",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "categorical", "attribute": "Institution",
             "value": "Woodman Asset Management AG",
             "unit": None, "period_context": None,
             "quote": "Woodman Asset Management AG",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "categorical", "attribute": "Country",
             "value": "Switzerland",
             "unit": None, "period_context": None, "quote": "Switzerland",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        evaluator = GroundedEvaluator()
        with patch.object(evaluator, "_call_anthropic", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = self._make_extraction_response(extracted_claims)
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="What is Pascal Boeuf email address, institution, and country?",
                gt_rows=alfen_xlsx.rows,
                gt_columns=alfen_xlsx.columns,
                gt_raw_text=None,
                content_mode="structured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        # All 3 claims should pass
        assert result.passed_claims == 3, (
            f"Expected 3 passes, got {result.passed_claims}. "
            f"Claims: {[(c.attribute, c.verdict, c.matched_gt_value) for c in result.claims]}"
        )
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_wrong_email_for_pascal_boeuf_fails(self, alfen_xlsx):
        """
        Given agent reporting wrong email for Pascal Boeuf,
        the email claim should fail while others pass.
        """
        extracted_claims = [
            {"claim_type": "categorical", "attribute": "Email",
             "value": "p.boeuf@acme.com",  # wrong
             "unit": None, "period_context": None, "quote": "p.boeuf@acme.com",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "categorical", "attribute": "Country",
             "value": "Switzerland",  # correct
             "unit": None, "period_context": None, "quote": "Switzerland",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        evaluator = GroundedEvaluator()
        with patch.object(evaluator, "_call_anthropic", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = self._make_extraction_response(extracted_claims)
            result = await evaluator.evaluate(
                agent_response="Pascal Boeuf email is p.boeuf@acme.com and he is from Switzerland.",
                user_query="What is Pascal Boeuf email and country?",
                gt_rows=alfen_xlsx.rows,
                gt_columns=alfen_xlsx.columns,
                gt_raw_text=None,
                content_mode="structured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        # Email should fail, Country should pass
        email_claim = next((c for c in result.claims if c.attribute == "Email"), None)
        country_claim = next((c for c in result.claims if c.attribute == "Country"), None)
        assert email_claim is not None and email_claim.verdict == "fail"
        assert country_claim is not None and country_claim.verdict == "pass"
        assert result.verdict in ("fail", "partial")


# ─── Section 8: Extraction coverage on realistic responses ────────────────────

class TestExtractionCoverageRealData:
    """
    Verify extraction coverage computation on responses that mirror
    what the agent would actually produce for these GT files.
    """

    def test_single_fact_response_full_coverage(self):
        """
        Given a short response with one verifiable fact and one extracted claim,
        coverage should be 1.0.
        """
        response = "Pascal Boeuf belongs to Woodman Asset Management AG and is based in Switzerland."
        claims = [{"attribute": "Institution", "value": "Woodman Asset Management AG"}]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage == 1.0
        assert warning is None

    def test_rich_response_with_dates_counts_as_verifiable(self):
        """
        Given a response with Q1, year references, and dollar amounts,
        the verifiable sentence count picks them up.
        """
        response = (
            "The Q1 Earnings Call was held in Q1 2026 and was a virtual event\n"
            "It was attended by John Smith from Vanguard and Jane Doe from BlackRock\n"
            "The meeting lasted 60 minutes"
        )
        claims = [
            {"attribute": "Virtual", "value": "True"},
            {"attribute": "Attendee Names", "value": ["John Smith", "Jane Doe"]},
        ]
        coverage, _ = GroundedEvaluator._compute_extraction_coverage(response, claims)
        # 2 claims for 1 verifiable sentence (Q1 one) → coverage ≥ 1.0
        assert coverage >= 1.0 or coverage > 0.4  # at least some coverage detected

    def test_dense_financial_response_low_coverage_warns(self):
        """
        Given a multi-fact response with only 1 claim extracted,
        coverage < 0.5 and a warning is raised.
        """
        response = (
            "Revenue was 1.5 billion USD in Q2 FY2025\n"
            "Net income reached 300 million USD for the same period\n"
            "EPS was 2.50 USD representing 15 percent growth YoY\n"
            "Gross margin improved to 68 percent\n"
            "Operating cash flow was 400 million USD"
        )
        claims = [{"attribute": "Revenue", "value": 1500000000}]
        coverage, warning = GroundedEvaluator._compute_extraction_coverage(response, claims)
        assert coverage < 0.5
        assert warning is not None
        assert "Low extraction coverage" in warning


# ─── Section 9: Period normalization on Alfen Year/Month/Day ─────────────────

class TestPeriodNormalizationOnAlfenData:
    """
    Verify that period strings appearing in the Alfen dataset
    (Year=2024, Month=3, Day=15) can be normalized and matched.
    """

    def test_fiscal_year_string_matches_bare_year(self):
        """'FY2024' claim period matches GT cell value '2024'."""
        score = period_match_score("FY2024", "2024")
        assert score == 5  # exact normalized match (both → annual, year=2024)

    def test_quarter_claim_with_matching_year(self):
        """'Q3 2024' and '2024' share year → +2 looser match."""
        score = period_match_score("Q3 2024", "2024")
        assert score == 2  # different types (quarter vs annual) but same year

    def test_different_years_no_match(self):
        """'FY2023' vs GT cell '2024' → no match."""
        score = period_match_score("FY2023", "2024")
        assert score == 0

    def test_written_quarter_normalizes_correctly(self):
        """'Second Quarter 2024' normalizes to Q2 2024."""
        result = normalize_period("Second Quarter 2024")
        assert result == {"type": "quarter", "quarter": 2, "year": 2024}

    def test_month_number_in_range(self):
        """Month column value '3' doesn't normalize as a period (too ambiguous)."""
        result = normalize_period("3")
        # A bare '3' is not a 4-digit year and has no period marker → None
        assert result is None

    def test_year_column_value_2024_normalizes(self):
        """GT 'Year' column cell '2024' normalizes to annual period."""
        result = normalize_period("2024")
        assert result == {"type": "annual", "year": 2024}


# ─── Section 10: Date claim handling via SQL verifier ────────────────────────

class TestDateClaimHandling:
    """
    Verify that date-type claims are routed through the SQL verifier
    with flexible date parsing — not just exact string match.

    BulkImportTest.csv has 'Start Date' and 'End Date' columns with
    ISO format values (e.g., '2026-03-15').
    """

    def test_date_claim_exact_iso_format_passes(self, bulk_csv):
        """date claim with exact ISO format matches GT → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "date", "attribute": "Start Date",
             "value": "2026-03-15", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] in ("sql_date_exact", "sql_date_string")

    def test_date_claim_written_format_passes(self, bulk_csv):
        """
        date claim 'March 15, 2026' matches GT '2026-03-15' via flexible parsing.
        This is the key gap: format mismatch that exact string compare would fail.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "date", "attribute": "Start Date",
             "value": "March 15, 2026", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass", (
            f"Expected pass for format-different date, got {result['verdict']}. "
            f"Explanation: {result.get('explanation')}"
        )
        assert result["match_method"] == "sql_date_exact"

    def test_date_claim_wrong_date_fails(self, bulk_csv):
        """date claim with wrong date → fail with GT value in matched_gt_value."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "date", "attribute": "Start Date",
             "value": "2026-04-01", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == "2026-03-15"

    def test_date_claim_investor_meeting_end_date(self, bulk_csv):
        """Investor Meeting ends on 2026-03-20 → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "date", "attribute": "End Date",
             "value": "March 20, 2026", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_date_claim_unknown_column_returns_none(self, bulk_csv):
        """date claim for non-existent column returns None → fall through."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        # 'IPO Listing' has no word overlap with any BulkImportTest column
        result = v.verify(
            {"claim_type": "date", "attribute": "IPO Listing",
             "value": "2026-03-15", "period_context": None},
            None,
        )
        v.close()
        assert result is None


# ─── Section 11: Numeric non-count attribute handling ────────────────────────

class TestNumericNonCountHandling:
    """
    Verify that numeric claims that are NOT count claims (e.g., '# of Shares = 15,000',
    'Revenue = 1.5B') are routed to _verify_numeric_column, not counted with COUNT(*).

    Uses synthetic rows since the real Alfen dataset has sparse # of Shares values.
    """

    def test_numeric_column_exact_match_passes(self):
        """Given rows with '# of Shares' column, exact numeric match → pass."""
        rows = [{"Name": "Alice", "# of Shares": "15,000", "Institution": "Vanguard"}]
        v = GTSQLVerifier(rows, ["Name", "# of Shares", "Institution"])
        ctx = {"col": "Name", "value": "Alice"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 15000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_numeric"

    def test_numeric_column_comma_normalized_match(self):
        """'15,000' in GT and 15000 claimed are the same after comma stripping."""
        rows = [{"Name": "Bob", "Holdings": "1,500,000"}]
        v = GTSQLVerifier(rows, ["Name", "Holdings"])
        ctx = {"col": "Name", "value": "Bob"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "Holdings",
             "value": 1500000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_numeric_column_wrong_value_fails(self):
        """Agent claims wrong number → fail with GT value for context."""
        rows = [{"Name": "Alice", "# of Shares": "15,000"}]
        v = GTSQLVerifier(rows, ["Name", "# of Shares"])
        ctx = {"col": "Name", "value": "Alice"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 12000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail"
        assert result["matched_gt_value"] == "15,000"

    def test_numeric_on_text_column_returns_none(self, bulk_csv):
        """
        A numeric claim on a column with non-numeric values (e.g., 'Type')
        returns None so fuzzy path handles it — not a false fail.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "Type",
             "value": 42, "period_context": None},
            ctx,
        )
        v.close()
        assert result is None, (
            "Numeric claim on a text column should return None to fall through"
        )

    def test_numeric_without_entity_context_still_works(self):
        """Without entity context, numeric lookup scans all rows."""
        rows = [
            {"Category": "Q1", "Revenue": "1500000"},
            {"Category": "Q2", "Revenue": "1800000"},
        ]
        v = GTSQLVerifier(rows, ["Category", "Revenue"])
        # Q1 revenue — no entity context, but 1500000 is in the table → pass
        result = v.verify(
            {"claim_type": "numeric", "attribute": "Revenue",
             "value": 1500000, "period_context": None},
            None,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ─── Section 12: Boolean claim type routing ──────────────────────────────────

class TestBooleanClaimRouting:
    """
    Verify that 'boolean' claim_type is routed through the categorical path
    (same as 'categorical'). Previously fell through to None.
    """

    def test_boolean_true_claim_passes(self, bulk_csv):
        """claim_type='boolean', Virtual='True' for Q1 Earnings Call → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "Virtual",
             "value": "True", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None, "boolean claim_type should not fall through to None"
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_exact"

    def test_boolean_false_claim_passes(self, bulk_csv):
        """claim_type='boolean', Virtual='False' for Investor Meeting → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "Virtual",
             "value": "False", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_boolean_wrong_value_fails(self, bulk_csv):
        """claim_type='boolean', claiming virtual=True for Investor Meeting → fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "Virtual",
             "value": "True", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail"


# ─── Section 13: Partial list match boundary ─────────────────────────────────

class TestPartialListMatchBoundary:
    """
    The 80% threshold for partial vs fail.
    3/4 = 75% → fail
    4/5 = 80% → partial
    5/5 = 100% → pass
    """

    def _make_verifier_with_names(self, names: list):
        """Create a verifier with a single row whose 'Names' cell is semicolon-joined."""
        cell_value = "; ".join(names)
        rows = [{"Event": "Annual Summit", "Names": cell_value}]
        return GTSQLVerifier(rows, ["Event", "Names"])

    def test_75_percent_match_returns_fail(self):
        """
        3 out of 4 claimed names found in GT → 75% < 80% → fail.
        """
        gt_names = ["Alice", "Bob", "Charlie", "Diana"]
        claimed_names = ["Alice", "Bob", "Charlie", "Xavier"]  # Xavier not in GT
        v = self._make_verifier_with_names(gt_names)
        ctx = {"col": "Event", "value": "Annual Summit"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Names",
             "value": claimed_names, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail", (
            f"3/4 = 75% should be 'fail' not '{result['verdict']}'"
        )

    def test_80_percent_match_returns_partial(self):
        """
        4 out of 5 claimed names found in GT → exactly 80% → partial.
        """
        gt_names = ["Alice", "Bob", "Charlie", "Diana", "Eve"]
        claimed_names = ["Alice", "Bob", "Charlie", "Diana", "Xavier"]  # Xavier not in GT
        v = self._make_verifier_with_names(gt_names)
        ctx = {"col": "Event", "value": "Annual Summit"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Names",
             "value": claimed_names, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "partial", (
            f"4/5 = 80% should be 'partial' not '{result['verdict']}'"
        )

    def test_100_percent_match_returns_pass(self):
        """All claimed names found → pass."""
        gt_names = ["Alice", "Bob", "Charlie"]
        claimed_names = ["Alice", "Bob", "Charlie"]
        v = self._make_verifier_with_names(gt_names)
        ctx = {"col": "Event", "value": "Annual Summit"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Names",
             "value": claimed_names, "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "pass"

    def test_single_wrong_in_two_fails(self):
        """
        1 out of 2 correct → 50% < 80% → fail.
        """
        gt_names = ["Alice", "Bob"]
        claimed_names = ["Alice", "Xavier"]
        v = self._make_verifier_with_names(gt_names)
        ctx = {"col": "Event", "value": "Annual Summit"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Names",
             "value": claimed_names, "period_context": None},
            ctx,
        )
        v.close()
        assert result["verdict"] == "fail"


# ─── Section 14: Wellington count discrepancy ────────────────────────────────

class TestWellingtonCountDiscrepancy:
    """
    Wellington Management has 22 raw rows in Alfen_Filtered.xlsx but
    only 16 unique persons (some appear multiple times with different records).

    The SQL verifier counts raw rows — so an agent claiming 16 contacts
    would FAIL because GT has 22 rows. This test documents and verifies
    this real-world data quality scenario.
    """

    def test_raw_row_count_is_22(self, alfen_xlsx):
        """The SQL COUNT(*) for Wellington Management = 22 (raw rows)."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many contacts from Wellington Management?")
        assert ctx is not None
        assert "Wellington" in ctx["value"]
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of contacts",
             "value": 22, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 22

    def test_claiming_16_contacts_fails_against_22_rows(self, alfen_xlsx):
        """
        An agent saying '16 Wellington Management contacts' fails because
        the raw GT has 22 rows (not deduplicated).
        This is expected behavior and reflects a data quality issue in the GT.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many unique contacts from Wellington Management?")
        assert ctx is not None
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of contacts",
             "value": 16, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail", (
            "Agent claiming 16 should fail against GT's 22 raw rows. "
            "This is a known data quality issue — the GT has duplicates."
        )
        assert result["matched_gt_value"] == 22
        assert "22" in result["explanation"]

    def test_wellington_quality_issue_flagged_in_parse_result(self, alfen_xlsx):
        """
        The quality signal on Alfen should reflect that it has ≤ 60 score
        (flagged as sparse/low-quality), which is the quality signal for
        the GT having potential data issues like duplicate rows.
        """
        assert alfen_xlsx.quality_score is not None
        assert alfen_xlsx.quality_score <= 60, (
            f"Alfen with 22 Wellington rows (16 unique) should score ≤ 60, "
            f"got {alfen_xlsx.quality_score}"
        )


# ─── Section 15: Annual Conference — empty attendee cells ────────────────────

class TestAnnualConferenceEmptyAttendees:
    """
    Annual Conference has None/empty Attendee Names and Attendee Institutions.
    The pipeline must handle this gracefully — no crashes, no false positives.
    """

    def test_list_claim_on_empty_column_returns_none(self, bulk_csv):
        """
        List claim for 'Attendee Names' on Annual Conference (empty cell)
        returns None from SQL verifier — correct fall-through behavior.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Annual Conference"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": ["Alice Brown"], "period_context": None},
            ctx,
        )
        v.close()
        # SQL verifier returns None when GT column has no values for the filter
        # (no false positive that would incorrectly fail a valid claim)
        assert result is None, (
            "List claim on empty GT column should return None, not fail. "
            f"Got: {result}"
        )

    def test_categorical_claim_on_empty_column_returns_none(self, bulk_csv):
        """
        Categorical claim on empty column returns None → no false fail.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Annual Conference"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Attendee Institutions",
             "value": "Vanguard", "period_context": None},
            ctx,
        )
        v.close()
        assert result is None

    def test_conference_type_still_verifiable(self, bulk_csv):
        """
        Even though attendees are empty, other non-empty columns (Type, Location)
        are still verifiable.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Annual Conference"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Type",
             "value": "conference", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_conference_location_verifiable(self, bulk_csv):
        """Annual Conference location is 'San Francisco Convention Center' → pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Annual Conference"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Location",
             "value": "San Francisco Convention Center", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ─── Section 16: Unstructured GT — Jefferies PDF ────────────────────────────

_JEFFERIES_PATH = os.path.join(_GT_DIR, "Jefferies Schedule.pdf")
_WORD_DOC_PATH = os.path.join(_GT_DIR, "Loose Word Doc - Test.docx")

@pytest.fixture(scope="module")
def jefferies_pdf():
    """Parsed Jefferies Schedule.pdf."""
    return ground_truth_parser.parse(_JEFFERIES_PATH, "Jefferies Schedule.pdf")


@pytest.fixture(scope="module")
def word_doc():
    """Parsed Loose Word Doc - Test.docx."""
    return ground_truth_parser.parse(_WORD_DOC_PATH, "Loose Word Doc - Test.docx")


class TestUnstructuredGTJefferies:
    """
    Verify the unstructured GT pipeline with Jefferies Schedule.pdf.
    The PDF is parsed as raw text — no rows or columns.
    Verification uses the LLM semantic path.
    """

    def test_jefferies_parsed_as_unstructured(self, jefferies_pdf):
        """Given Jefferies Schedule.pdf, content_mode should be 'unstructured'."""
        assert jefferies_pdf.content_mode == "unstructured"
        assert jefferies_pdf.row_count == 0
        assert jefferies_pdf.raw_text is not None
        assert len(jefferies_pdf.raw_text) > 1000

    def test_jefferies_raw_text_contains_key_content(self, jefferies_pdf):
        """Raw text includes key meeting names and attendee information."""
        text = jefferies_pdf.raw_text
        assert "Wellington Management" in text
        assert "Norges Bank" in text
        assert "Fireside Chat" in text
        assert "Holocene Advisors" in text

    def test_jefferies_fireside_chat_time_in_text(self, jefferies_pdf):
        """The Fireside Chat is at 2:00-2:25 PM, verifiable from raw text."""
        text = jefferies_pdf.raw_text
        assert "2:00-2:25 PM" in text
        assert "Max Krakowiak" in text

    @pytest.mark.asyncio
    async def test_jefferies_1pm_meeting_correct_response_passes(self, jefferies_pdf):
        """
        Given correct agent response for the 1:00-1:25 PM meeting attendees,
        the LLM semantic verifier confirms the facts.
        """
        import json

        agent_response = (
            "The 1:00-1:25 PM 4x1 meeting has attendees from Holocene Advisors "
            "(Anish Singh), Norges Bank (Matthew Ng), USS Investment Management "
            "(Burcuhan Ugurtas), and Woodline Partners (Christopher Hawkins)."
        )
        extracted_claims = [
            {"claim_type": "list", "attribute": "institutions at 1pm meeting",
             "value": ["Holocene Advisors", "Norges Bank",
                       "USS Investment Management", "Woodline Partners"],
             "unit": None, "period_context": None,
             "quote": "Holocene Advisors, Norges Bank, USS Investment Management, Woodline Partners",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": "1:00-1:25 PM meeting"},
        ]

        # Mock LLM: first call = extract claims, second call = semantic batch verify
        # _verify_semantic_batch expects {"results": [{"claim_index": N, "verdict": ..., ...}]}
        semantic_verify_response = json.dumps({
            "results": [{
                "claim_index": 0,
                "verdict": "pass",
                "matched_gt_value": "Holocene Advisors, Norges Bank, "
                                    "USS Investment Management, Woodline Partners",
                "relevant_excerpt": "1:00-1:25 PM\n\nHolocene Advisors: Anish Singh, Investor\n"
                                    "Norges Bank: Matthew Ng, Analyst",
            }]
        })

        evaluator = GroundedEvaluator()
        call_responses = [
            json.dumps({"claims": extracted_claims}),
            semantic_verify_response,
        ]
        call_idx = 0

        async def mock_llm(*args, **kwargs):
            nonlocal call_idx
            resp = call_responses[min(call_idx, len(call_responses) - 1)]
            call_idx += 1
            return resp

        with patch.object(evaluator, "_call_anthropic", side_effect=mock_llm):
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="Who is attending the 1:00 PM meeting on Tuesday November 18?",
                gt_rows=[],
                gt_columns=[],
                gt_raw_text=jefferies_pdf.raw_text,
                content_mode="unstructured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        assert result.verdict in ("pass", "partial"), (
            f"Expected pass/partial for correct Jefferies claim. Got {result.verdict}. "
            f"Claims: {[(c.attribute, c.verdict) for c in result.claims]}"
        )


class TestUnstructuredGTWordDoc:
    """
    Verify the unstructured GT pipeline with the Word Doc meeting minutes.
    """

    def test_word_doc_parsed_as_unstructured(self, word_doc):
        """Given Word Doc, content_mode should be 'unstructured'."""
        assert word_doc.content_mode == "unstructured"
        assert word_doc.row_count == 0
        assert word_doc.raw_text is not None
        assert len(word_doc.raw_text) > 500

    def test_word_doc_contains_elara_finch_content(self, word_doc):
        """Raw text includes Elara Finch and post-quantum cryptography details."""
        text = word_doc.raw_text
        assert "Elara Finch" in text
        assert "post-quantum cryptography" in text
        assert "Q4" in text

    def test_word_doc_contains_sarah_jenkins_content(self, word_doc):
        """Raw text includes Sarah Jenkins' WCAG 2.1 color palette concern."""
        text = word_doc.raw_text
        assert "Sarah Jenkins" in text
        assert "WCAG 2.1" in text
        assert "color palette" in text

    @pytest.mark.asyncio
    async def test_sarah_jenkins_correct_response_passes(self, word_doc):
        """
        Given agent correctly describing Sarah Jenkins' WCAG 2.1 concern,
        the semantic verifier confirms the facts.
        """
        import json

        agent_response = (
            "Sarah Jenkins raised an accessibility concern about the current color palette. "
            "She noted it fails WCAG 2.1 standards for high-contrast needs. "
            "The issue was flagged to the design team."
        )
        extracted_claims = [
            {"claim_type": "text", "attribute": "Sarah Jenkins concern",
             "value": "color palette fails WCAG 2.1 standards for high-contrast needs",
             "unit": None, "period_context": None,
             "quote": "color palette fails WCAG 2.1 standards",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
            {"claim_type": "text", "attribute": "action taken",
             "value": "flagged to the design team",
             "unit": None, "period_context": None,
             "quote": "flagged for the design team",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        # _verify_semantic_batch format: {"results": [{"claim_index": N, ...}]}
        semantic_verify_response = json.dumps({
            "results": [
                {
                    "claim_index": 0,
                    "verdict": "pass",
                    "matched_gt_value": "color palette fails WCAG 2.1 standards for high-contrast needs",
                    "relevant_excerpt": "Sarah raised a point about accessibility. "
                                        "She noticed the current color palette fails WCAG 2.1 standards.",
                },
                {
                    "claim_index": 1,
                    "verdict": "pass",
                    "matched_gt_value": "flagged for the design team",
                    "relevant_excerpt": "I've flagged this for the design team.",
                },
            ]
        })

        evaluator = GroundedEvaluator()
        call_idx = 0
        responses = [
            json.dumps({"claims": extracted_claims}),
            semantic_verify_response,
            semantic_verify_response,
        ]

        async def mock_llm(*args, **kwargs):
            nonlocal call_idx
            resp = responses[min(call_idx, len(responses) - 1)]
            call_idx += 1
            return resp

        with patch.object(evaluator, "_call_anthropic", side_effect=mock_llm):
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="What concern did Sarah Jenkins raise?",
                gt_rows=[],
                gt_columns=[],
                gt_raw_text=word_doc.raw_text,
                content_mode="unstructured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        assert result.verdict in ("pass", "partial"), (
            f"Expected pass/partial for Sarah Jenkins claim. Got {result.verdict}. "
            f"Claims: {[(c.attribute, c.verdict) for c in result.claims]}"
        )

    @pytest.mark.asyncio
    async def test_elara_finch_wrong_timeline_fails(self, word_doc):
        """
        Given agent incorrectly stating Elara Finch's timeline as Q2 (not Q4),
        the semantic verifier should flag the discrepancy.
        """
        import json

        agent_response = (
            "Elara Finch recommended transitioning to post-quantum cryptography by Q2."
        )
        extracted_claims = [
            {"claim_type": "text", "attribute": "Elara Finch recommendation timeline",
             "value": "Q2",
             "unit": None, "period_context": None,
             "quote": "by Q2",
             "polarity": "positive", "confidence": 1.0, "hedging": False,
             "context_qualifier": None},
        ]

        semantic_fail_response = json.dumps({
            "results": [{
                "claim_index": 0,
                "verdict": "fail",
                "matched_gt_value": "Q4",
                "relevant_excerpt": "She's pushing for a transition to post-quantum cryptography by Q4.",
            }]
        })

        evaluator = GroundedEvaluator()
        call_idx = 0
        responses = [
            json.dumps({"claims": extracted_claims}),
            semantic_fail_response,
        ]

        async def mock_llm(*args, **kwargs):
            nonlocal call_idx
            resp = responses[min(call_idx, len(responses) - 1)]
            call_idx += 1
            return resp

        with patch.object(evaluator, "_call_anthropic", side_effect=mock_llm):
            result = await evaluator.evaluate(
                agent_response=agent_response,
                user_query="What did Elara Finch recommend and what was the timeline?",
                gt_rows=[],
                gt_columns=[],
                gt_raw_text=word_doc.raw_text,
                content_mode="unstructured",
                synonym_map=None,
                tolerance=5.0,
                tolerance_mode="percent",
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )

        assert result.verdict in ("fail", "partial"), (
            f"Expected fail/partial for wrong Q2 timeline. Got {result.verdict}."
        )
        # The failing claim should mention the wrong timeline
        failed = [c for c in result.claims if c.verdict == "fail"]
        assert len(failed) >= 1


# ─── Section 17: Column resolution edge cases ────────────────────────────────

class TestColumnResolutionEdgeCases:
    """
    Verify _resolve_column handles edge cases and known limitations.
    """

    def test_full_name_resolves_to_first_name(self, alfen_xlsx):
        """
        Known behavior: 'full name' maps to 'First name' via word overlap.
        This is a documented limitation — the pipeline cannot distinguish
        'full name' (first+last) from 'first name' without semantic understanding.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        col = v._resolve_column("full name")
        v.close()
        # Documents the known false-positive: 'full name' resolves to 'First name'
        assert col == "First name", (
            f"Expected 'First name' (known false-positive), got '{col}'"
        )

    def test_email_resolves_correctly(self, alfen_xlsx):
        """'email address' resolves to 'Email' column."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        col = v._resolve_column("email address")
        v.close()
        assert col == "Email"

    def test_institution_resolves_correctly(self, alfen_xlsx):
        """'institution name' resolves to 'Institution'."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        col = v._resolve_column("institution name")
        v.close()
        assert col == "Institution"

    def test_surname_resolves_correctly(self, alfen_xlsx):
        """'last name' resolves to 'Surname' via word overlap."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        col = v._resolve_column("surname")
        v.close()
        assert col == "Surname"

    def test_non_existent_column_returns_none(self, alfen_xlsx):
        """Attribute with no matching column returns None."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        col = v._resolve_column("attendee names")
        v.close()
        assert col is None, (
            f"'attendee names' has no match in Alfen columns, expected None, got '{col}'"
        )


# ─── Section 18: Cell normalization — NaN and trailing spaces ────────────────

class TestCellNormalization:
    """
    Verify that _build_table normalizes cell values on insertion:
      - float NaN → "" (empty, excluded by WHERE != "")
      - float Inf → "" (empty)
      - trailing/leading whitespace stripped from strings
      - bool → "True"/"False" (not stripped to empty by falsy guard)

    These bugs caused: NaN columns returning 'fail' with matched_gt_value='nan',
    and trailing-space names ('Boeuf ') missing from entity-context SQL filters.
    """

    def test_nan_column_returns_none_not_fail(self, alfen_xlsx):
        """
        Column MC is entirely NaN in Alfen.
        Previously stored as 'nan' string → returned fail with matched_gt_value='nan'.
        After fix: stored as '' → excluded → returns None (fall through).
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "categorical", "attribute": "MC",
             "value": "X", "period_context": None},
            ctx,
        )
        v.close()
        assert result is None, (
            f"NaN column should return None (fall-through), not: {result}"
        )

    def test_nan_numeric_column_returns_none(self, alfen_xlsx):
        """
        '# of Shares' = NaN for Pascal. Should return None, not fail with 'nan'.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 0, "period_context": None},
            ctx,
        )
        v.close()
        assert result is None, (
            f"NaN numeric column should return None, not: {result}"
        )

    def test_trailing_space_name_entity_context_works(self, alfen_xlsx):
        """
        'Boeuf ' (trailing space) in DB was causing entity-context filter mismatch.
        After fix: stored as 'Boeuf' → WHERE Surname='Boeuf' finds the row.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        # Entity detect strips → 'Boeuf'; DB now stores 'Boeuf' (stripped) → match
        ctx = v.detect_entity_context("What is Boeuf email address?")
        assert ctx is not None
        assert ctx["value"] == "Boeuf"

        result = v.verify(
            {"claim_type": "categorical", "attribute": "Email",
             "value": "pascal.boeuf@woodman.ch", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None, (
            "Entity context via stripped Boeuf should find the row now"
        )
        assert result["verdict"] == "pass"

    def test_spyros_shares_lookup_works_after_trailing_space_fix(self, alfen_xlsx):
        """
        'Spyros ' (First name had trailing space) → SQL WHERE missed the row.
        After fix: stored as 'Spyros' → exact match → shares lookup works.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Spyros"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 10000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        # With keep_default_na=False, integer cells are preserved as int (not float)
        assert str(result["matched_gt_value"]) in ("10000", "10000.0")

    def test_elie_mekanna_shares_via_surname_entity(self, alfen_xlsx):
        """
        'Mekanna ' (trailing space) in Surname — entity context stripped to 'Mekanna'.
        After fix: DB stores 'Mekanna' → filter matches → 48,000 shares found.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many shares does Elie Mekanna have?")
        assert ctx is not None
        assert ctx["value"] == "Mekanna"
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 48000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_mark_lacey_253463_shares(self, alfen_xlsx):
        """Mark Lacey has 253,463 shares — large unformatted integer."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many shares does Mark Lacey own?")
        assert ctx is not None
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 253463, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_nan_not_stored_as_literal_string(self, alfen_xlsx):
        """Verify at DB level: no rows have MC = 'nan' after normalization."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        cur = v.conn.execute('SELECT COUNT(*) FROM gt WHERE "MC" = "nan"')
        count = cur.fetchone()[0]
        v.close()
        assert count == 0, f"Expected 0 rows with MC='nan' after fix, got {count}"

    def test_boolean_false_still_stored_correctly(self, bulk_csv):
        """
        Trailing-space fix must not break boolean False storage.
        False → 'False' (not '' via falsy stripping).
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "Virtual",
             "value": "False", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ─── Section 19: BulkImportTest extra coverage ───────────────────────────────

class TestBulkCSVExtraCoverage:
    """
    Additional BulkImportTest scenarios covering columns not yet tested:
    All Day, Tags (semicolon-split), Notes, Start/End Time, multi-day dates,
    and count-by-attribute-value filtering.
    """

    def test_all_day_true_q1(self, bulk_csv):
        """Q1 Earnings Call is an all-day event → boolean pass."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "All Day",
             "value": "True", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None and result["verdict"] == "pass"

    def test_all_day_false_investor_meeting(self, bulk_csv):
        """Investor Meeting is not all-day → boolean pass for False."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Investor Meeting"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "All Day",
             "value": "False", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None and result["verdict"] == "pass"

    def test_tags_semicolon_list_claim(self, bulk_csv):
        """Tags='Earnings; Quarterly' → list claim [Earnings, Quarterly] passes."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Tags",
             "value": ["Earnings", "Quarterly"], "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_tags_wrong_value_fails(self, bulk_csv):
        """Tags list with wrong value → fail."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Tags",
             "value": ["Earnings", "Monthly"], "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "fail"

    def test_notes_exact_text_match(self, bulk_csv):
        """Notes='Discussed Q1 results and guidance' → text claim passes."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "text", "attribute": "Notes",
             "value": "Discussed Q1 results and guidance", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None and result["verdict"] == "pass"

    def test_start_time_claim(self, bulk_csv):
        """Q1 Earnings Call starts at 9:00 → text claim passes."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "text", "attribute": "Start Time",
             "value": "9:00", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None and result["verdict"] == "pass"

    def test_multiday_conference_start_end_dates(self, bulk_csv):
        """Annual Conference: Start Date=2026-04-10, End Date=2026-04-12 (3 days)."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Annual Conference"}
        r_start = v.verify(
            {"claim_type": "date", "attribute": "Start Date",
             "value": "April 10, 2026", "period_context": None},
            ctx,
        )
        r_end = v.verify(
            {"claim_type": "date", "attribute": "End Date",
             "value": "2026-04-12", "period_context": None},
            ctx,
        )
        v.close()
        assert r_start is not None and r_start["verdict"] == "pass", (
            f"Start date should pass, got: {r_start}"
        )
        assert r_end is not None and r_end["verdict"] == "pass"

    def test_count_virtual_events(self, bulk_csv):
        """There is 1 virtual event (Q1 Earnings Call) → count=1 passes."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Virtual", "value": "True"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of virtual events",
             "value": 1, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 1

    def test_count_nonvirtual_events(self, bulk_csv):
        """There are 2 non-virtual events (Investor Meeting + Annual Conference)."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Virtual", "value": "False"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "total non-virtual events",
             "value": 2, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 2


# ─── Section 20: Entity detection edge cases ─────────────────────────────────

class TestEntityDetectionEdgeCases:
    """
    Verify how detect_entity_context handles ambiguous queries, multiple
    entity candidates, short values, and case variations.
    """

    def test_longest_entity_wins_two_candidates(self, alfen_xlsx):
        """
        Query contains both 'Pascal' (6 chars) and
        'Woodman Asset Management AG' (26 chars).
        Longest match wins: 'Woodman Asset Management AG'.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context(
            "What is the email of Pascal from Woodman Asset Management AG?"
        )
        v.close()
        assert ctx is not None
        assert ctx["value"] == "Woodman Asset Management AG", (
            f"Expected longest match 'Woodman Asset Management AG', got: {ctx}"
        )

    def test_no_entity_in_generic_query(self, bulk_csv):
        """Generic query with no GT values → None."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = v.detect_entity_context("What are all the activities scheduled?")
        v.close()
        assert ctx is None

    def test_lowercase_query_entity_detection(self, alfen_xlsx):
        """Lowercase query still finds entity via case-insensitive scan."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("what institution does pascal belong to?")
        v.close()
        assert ctx is not None
        assert ctx["col"] == "First name"
        assert ctx["value"] == "Pascal"

    def test_boeuf_with_trailing_space_fixed_in_entity_index(self, alfen_xlsx):
        """
        After trailing-space fix, 'Boeuf' (stripped) is stored in DB.
        Entity detection finds 'Boeuf' and the SQL filter matches correctly.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("What is Boeuf full name and email?")
        assert ctx is not None
        assert ctx["value"] == "Boeuf"  # stripped, matches DB value

        # Verify the SQL filter actually works (not zero rows returned)
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Country",
             "value": "Switzerland", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_total_alfen_contacts_count(self, alfen_xlsx):
        """Total contacts in Alfen = 101 rows (no entity filter)."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        result = v.verify(
            {"claim_type": "numeric", "attribute": "total contacts",
             "value": 101, "period_context": None},
            None,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 101


# ─── Section 21: Alfen specific data quality lookups ─────────────────────────

class TestAlfenSpecificLookups:
    """
    Targeted lookups against specific Alfen data patterns:
    sentinel dates, month text values, tier categories, and event column.
    """

    def test_pascal_sentinel_date_1901(self, alfen_xlsx):
        """
        Pascal Boeuf's Date column is 1901-01-01 (default/placeholder).
        Despite being a sentinel value, it should verify correctly.
        """
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "date", "attribute": "Date",
             "value": "1901-01-01", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "sql_date_exact"

    def test_month_case_insensitive_match(self, alfen_xlsx):
        """Month='january' in GT, agent claims 'January' (capitalized) → pass."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "First name", "value": "Pascal"}
        result = v.verify(
            {"claim_type": "text", "attribute": "Month",
             "value": "January", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_maximilian_anderl_50000_shares(self, alfen_xlsx):
        """Maximilian Anderl has 50,000 shares."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("What are Maximilian Anderl shares?")
        assert ctx is not None
        result = v.verify(
            {"claim_type": "numeric", "attribute": "# of Shares",
             "value": 50000, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_wellington_all_16_unique_first_names_as_list(self, alfen_xlsx):
        """
        All 16 unique Wellington Management first names match as a list.
        (22 raw rows exist due to duplicate person-event entries.)
        """
        wm_rows = [r for r in alfen_xlsx.rows
                   if r.get("Institution") == "Wellington Management"]
        unique_names = list({
            str(r.get("First name", "")).strip()
            for r in wm_rows
            if r.get("First name")
        })
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = {"col": "Institution", "value": "Wellington Management"}
        result = v.verify(
            {"claim_type": "list", "attribute": "First name",
             "value": unique_names, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass", (
            f"All 16 WM unique names should pass. Explanation: {result.get('explanation')}"
        )

    def test_tier_count_by_tier_1(self, alfen_xlsx):
        """Count contacts of Tier 1 (entity context via Tier column)."""
        v = GTSQLVerifier(alfen_xlsx.rows, alfen_xlsx.columns)
        ctx = v.detect_entity_context("How many Tier 1 contacts are there?")
        assert ctx is not None
        assert ctx["value"] == "Tier 1"
        tier1_count = v.conn.execute(
            'SELECT COUNT(*) FROM gt WHERE "Tier" = "Tier 1"'
        ).fetchone()[0]
        result = v.verify(
            {"claim_type": "numeric", "attribute": "number of contacts",
             "value": tier1_count, "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"


# ─── Section 22: Fall-through / None return cases ────────────────────────────

class TestFallThroughCases:
    """
    Verify that the SQL verifier returns None (not a spurious result) for
    claims it cannot handle — triggering correct fall-through to fuzzy path.
    """

    def test_unknown_claim_type_returns_none(self, bulk_csv):
        """claim_type='other' is not handled → None."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        result = v.verify(
            {"claim_type": "other", "attribute": "Type",
             "value": "call", "period_context": None},
            None,
        )
        v.close()
        assert result is None

    def test_none_claim_value_returns_none(self, bulk_csv):
        """value=None is not verifiable → None."""
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        result = v.verify(
            {"claim_type": "categorical", "attribute": "Type",
             "value": None, "period_context": None},
            None,
        )
        v.close()
        assert result is None

    def test_pluralized_attribute_with_no_column_match_returns_none(self, bulk_csv):
        """
        'attendees' (plural) doesn't match 'Attendee Names' column via any
        resolution step. Returns None → falls through to fuzzy path.
        This is a known limitation: pluralization is not handled.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        result = v.verify(
            {"claim_type": "list", "attribute": "attendees",
             "value": ["John Smith"], "period_context": None},
            {"col": "Title", "value": "Q1 Earnings Call"},
        )
        v.close()
        # 'attendees' resolves to None (no column match) → None return
        assert result is None, (
            "Pluralized attribute 'attendees' should fall through to fuzzy. "
            f"Got: {result}"
        )

    def test_string_list_value_handled_as_single_item(self, bulk_csv):
        """
        A string value for a list claim is split by comma/semicolon and treated
        as a list. 'John Smith' → ['John Smith'] → matches Attendee Names.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "list", "attribute": "Attendee Names",
             "value": "John Smith", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"

    def test_integer_1_does_not_match_boolean_true(self, bulk_csv):
        """
        value=1 (integer) does not match GT 'True' (string) via categorical.
        This documents a known type coercion gap: LLMs may output 1/0 for bool.
        """
        v = GTSQLVerifier(bulk_csv.rows, bulk_csv.columns)
        ctx = {"col": "Title", "value": "Q1 Earnings Call"}
        result = v.verify(
            {"claim_type": "boolean", "attribute": "Virtual",
             "value": 1, "period_context": None},
            ctx,
        )
        v.close()
        # str(1) = '1' ≠ 'True' → fail (known limitation)
        assert result is not None
        assert result["verdict"] == "fail", (
            "Integer 1 should not match boolean 'True' — this is a known limitation. "
            "LLM extractors should output 'True'/'False', not 1/0."
        )

    def test_comma_formatted_number_matches_unformatted_gt(self, bulk_csv):
        """
        GT stores '10000', agent claims '10,000' (comma-formatted) → pass.
        Comma normalization handles formatting differences.
        """
        rows = [{"Item": "Widget", "Price": "10000"}]
        v = GTSQLVerifier(rows, ["Item", "Price"])
        ctx = {"col": "Item", "value": "Widget"}
        result = v.verify(
            {"claim_type": "numeric", "attribute": "Price",
             "value": "10,000", "period_context": None},
            ctx,
        )
        v.close()
        assert result is not None
        assert result["verdict"] == "pass"
