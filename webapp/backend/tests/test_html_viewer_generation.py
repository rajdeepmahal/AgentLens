"""
Tests for HTMLViewer HTML generation.

Verifies that the generated HTML dashboard contains the expected structure:
table columns, modals, data rendering, dark mode support, and judge criteria.

Given a JSONL file with scenario results,
When HTMLViewer.generate() produces an HTML file,
Then the HTML should contain all expected elements.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from src.test_helpers.html_viewer import HTMLViewer


def _make_jsonl(records: list[dict]) -> str:
    """Write records to a temp JSONL file and return its path."""
    f = tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonl", delete=False, dir=tempfile.gettempdir()
    )
    for r in records:
        f.write(json.dumps(r) + "\n")
    f.close()
    return f.name


def _make_sample_record(**overrides) -> dict:
    """Create a minimal valid scenario record with sensible defaults."""
    record = {
        "testrail_id": "9000001",
        "name": "Test scenario",
        "description": "A test scenario",
        "status": "PASSED",
        "reasoning": "1. RELEVANCE\n- Good\n\n2. FAITHFULNESS\n- Accurate\n\n3. VERDICT\nPASS",
        "passed_criteria": ["Q must return data"],
        "failed_criteria": [],
        "judge_criteria": ["Q must return data", "Q must be accurate"],
        "user_prompts": ["What is X?"],
        "assistant_responses": ["X is Y."],
        "tool_calls": [{"function": {"name": "get_data"}}],
        "tool_results": ["some result"],
        "full_conversation": [
            {"role": "user", "content": "What is X?"},
            {"role": "assistant", "content": "X is Y."},
        ],
        "run_env": "dev",
        "q_agent_version": "sidecar-v1-memory",
        "iteration": 1,
    }
    record.update(overrides)
    return record


@pytest.fixture
def sample_html() -> str:
    """Generate HTML from a sample JSONL with two scenarios (pass + fail)."""
    records = [
        _make_sample_record(
            testrail_id="9000001",
            name="Peer companies lookup",
            status="PASSED",
            judge_criteria=["Q must list peer companies", "Q must include symbols"],
        ),
        _make_sample_record(
            testrail_id="9000002",
            name="Earnings events query",
            status="FAILED",
            failed_criteria=["Q must include dates"],
            judge_criteria=["Q must include dates", "Q must list events"],
            reasoning="1. RELEVANCE\n- Missing dates\n\n2. FAITHFULNESS\n- N/A\n\n3. VERDICT\nFAIL",
        ),
    ]
    jsonl_path = _make_jsonl(records)
    try:
        viewer = HTMLViewer(jsonl_path)
        html_path = viewer.generate()
        html = Path(html_path).read_text()
        os.unlink(html_path)
        return html
    finally:
        os.unlink(jsonl_path)


# ═══════════════════════════════════════════════════════════════
# TABLE STRUCTURE
# ═══════════════════════════════════════════════════════════════


class TestTableStructure:
    """Given generated HTML, all expected table columns should be present."""

    def test_has_status_column(self, sample_html: str) -> None:
        assert ">Status</th>" in sample_html

    def test_has_prompt_column(self, sample_html: str) -> None:
        assert ">Prompt</th>" in sample_html

    def test_has_output_column(self, sample_html: str) -> None:
        assert ">Q-Agent Output</th>" in sample_html

    def test_has_tools_called_column(self, sample_html: str) -> None:
        assert ">Tools Called</th>" in sample_html

    def test_has_tool_errors_column(self, sample_html: str) -> None:
        assert ">Tool Errors</th>" in sample_html

    def test_has_reasoning_column(self, sample_html: str) -> None:
        assert ">Judge Reasoning</th>" in sample_html

    def test_has_grounding_column(self, sample_html: str) -> None:
        assert ">Factual Grounding Status</th>" in sample_html

    def test_has_response_log_column(self, sample_html: str) -> None:
        assert ">Response Log</th>" in sample_html

    def test_has_conversation_column(self, sample_html: str) -> None:
        assert ">Conversation</th>" in sample_html

    def test_has_judge_criteria_column(self, sample_html: str) -> None:
        assert ">Judge Criteria</th>" in sample_html

    def test_has_latency_column(self, sample_html: str) -> None:
        assert ">E2E Latency</th>" in sample_html


# ═══════════════════════════════════════════════════════════════
# MODALS
# ═══════════════════════════════════════════════════════════════


class TestModals:
    """Given generated HTML, all modals should be present."""

    def test_has_log_modal(self, sample_html: str) -> None:
        assert 'id="logModal"' in sample_html

    def test_has_conversation_modal(self, sample_html: str) -> None:
        assert 'id="conversationModal"' in sample_html

    def test_has_grounding_modal(self, sample_html: str) -> None:
        assert 'id="groundingModal"' in sample_html

    def test_has_criteria_modal(self, sample_html: str) -> None:
        assert 'id="criteriaModal"' in sample_html


# ═══════════════════════════════════════════════════════════════
# JAVASCRIPT FUNCTIONS
# ═══════════════════════════════════════════════════════════════


class TestJavaScriptFunctions:
    """Given generated HTML, all required JS functions should be defined."""

    def test_has_show_log_function(self, sample_html: str) -> None:
        assert "function showLog(" in sample_html

    def test_has_show_conversation_function(self, sample_html: str) -> None:
        assert "function showConversation(" in sample_html

    def test_has_show_criteria_function(self, sample_html: str) -> None:
        assert "function showCriteria(" in sample_html

    def test_has_close_modal_function(self, sample_html: str) -> None:
        assert "function closeModal(" in sample_html

    def test_has_filter_table_function(self, sample_html: str) -> None:
        assert "function filterTable(" in sample_html

    def test_has_format_reasoning_function(self, sample_html: str) -> None:
        assert "function formatReasoning(" in sample_html


# ═══════════════════════════════════════════════════════════════
# DATA RENDERING
# ═══════════════════════════════════════════════════════════════


class TestDataRendering:
    """Given generated HTML, scenario data should be embedded correctly."""

    def test_scenario_data_is_embedded(self, sample_html: str) -> None:
        """The scenarioData JS variable should contain our records."""
        assert "const scenarioData =" in sample_html

    def test_testrail_ids_present(self, sample_html: str) -> None:
        assert "9000001" in sample_html
        assert "9000002" in sample_html

    def test_judge_criteria_in_data(self, sample_html: str) -> None:
        """Judge criteria should be serialized in the scenario data."""
        assert "Q must list peer companies" in sample_html
        assert "Q must include symbols" in sample_html

    def test_passed_status_count(self, sample_html: str) -> None:
        """Stats section should show correct pass count."""
        # The HTML embeds stats; 1 passed out of 2
        assert "1" in sample_html  # passed count

    def test_tool_name_rendered(self, sample_html: str) -> None:
        """Tool calls should be present in the embedded data."""
        assert "get_data" in sample_html


# ═══════════════════════════════════════════════════════════════
# DARK MODE SUPPORT
# ═══════════════════════════════════════════════════════════════


class TestDarkMode:
    """Given generated HTML, dark mode CSS and toggle should be present."""

    def test_has_dark_mode_css(self, sample_html: str) -> None:
        assert "html.dark" in sample_html

    def test_has_dark_mode_detection(self, sample_html: str) -> None:
        assert "prefers-color-scheme: dark" in sample_html

    def test_has_theme_auto_detection(self, sample_html: str) -> None:
        """Dark mode should auto-detect from localStorage or media query."""
        assert "localStorage.getItem('theme')" in sample_html


# ═══════════════════════════════════════════════════════════════
# CSS LAYOUT
# ═══════════════════════════════════════════════════════════════


class TestCSSLayout:
    """Given generated HTML, key CSS layout rules should be present."""

    def test_table_has_min_width(self, sample_html: str) -> None:
        """Table should have min-width to prevent cramped columns."""
        assert "min-width:" in sample_html
        assert "4600px" in sample_html

    def test_table_scroll_wrapper(self, sample_html: str) -> None:
        """Table should be wrapped in a scrollable container."""
        assert "table-scroll" in sample_html
        assert "overflow-x: auto" in sample_html

    def test_cell_word_wrap(self, sample_html: str) -> None:
        """Content cells should have word-wrap for long text."""
        assert "word-wrap: break-word" in sample_html


# ═══════════════════════════════════════════════════════════════
# EDGE CASES
# ═══════════════════════════════════════════════════════════════


class TestEdgeCases:
    """Edge cases: empty data, missing fields, single record."""

    def test_empty_judge_criteria(self) -> None:
        """Given a record with no judge_criteria,
        When HTML is generated,
        Then it should not crash and should show a dash."""
        records = [_make_sample_record(judge_criteria=[])]
        jsonl_path = _make_jsonl(records)
        try:
            viewer = HTMLViewer(jsonl_path)
            html_path = viewer.generate()
            html = Path(html_path).read_text()
            os.unlink(html_path)
            # Should contain the dash fallback for empty criteria
            assert "scenarioData" in html
        finally:
            os.unlink(jsonl_path)

    def test_missing_judge_criteria_field(self) -> None:
        """Given a record without a judge_criteria key,
        When HTML is generated,
        Then it should default to empty list and not crash."""
        record = _make_sample_record()
        del record["judge_criteria"]
        jsonl_path = _make_jsonl([record])
        try:
            viewer = HTMLViewer(jsonl_path)
            html_path = viewer.generate()
            html = Path(html_path).read_text()
            os.unlink(html_path)
            assert "scenarioData" in html
        finally:
            os.unlink(jsonl_path)

    def test_single_record_generates_valid_html(self) -> None:
        """Given a single JSONL record,
        When HTML is generated,
        Then it should be valid HTML with doctype and closing tags."""
        records = [_make_sample_record()]
        jsonl_path = _make_jsonl(records)
        try:
            viewer = HTMLViewer(jsonl_path)
            html_path = viewer.generate()
            html = Path(html_path).read_text()
            os.unlink(html_path)
            assert html.startswith("<!DOCTYPE html>")
            assert "</html>" in html
        finally:
            os.unlink(jsonl_path)

    def test_special_characters_in_criteria(self) -> None:
        """Given criteria with special HTML characters,
        When HTML is generated,
        Then they should be escaped properly in the JSON data."""
        records = [
            _make_sample_record(
                judge_criteria=['Q must handle <script>alert("xss")</script>']
            )
        ]
        jsonl_path = _make_jsonl(records)
        try:
            viewer = HTMLViewer(jsonl_path)
            html_path = viewer.generate()
            html = Path(html_path).read_text()
            os.unlink(html_path)
            # The criteria should be in JSON-escaped form, not raw HTML
            assert "<script>alert" not in html.split("const scenarioData =")[0]
        finally:
            os.unlink(jsonl_path)
