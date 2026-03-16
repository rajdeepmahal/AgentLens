"""
Tests for TestExecutor._reclassify_result().

Covers the interaction between tool-error detection and failure_type
classification, ensuring the correct final status is assigned.
"""
import json
import os
import sys
from pathlib import Path

import pytest

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.test_executor import TestExecutor


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_result(
    status: str = "failed",
    failure_type: str = "unknown",
    has_tool_error: bool = False,
    reasoning: str = "",
) -> dict:
    """Build a minimal result dict for _reclassify_result.

    When *has_tool_error* is True the _log_record contains a tool_result
    with a JSON ``{"status": "ERROR"}`` body so that
    ``_extract_tooling_result`` detects an error.  When False the
    tool_result contains a clean ``{"status": "ok"}`` response.
    """
    if has_tool_error:
        tool_content = json.dumps({"status": "ERROR", "error": "something broke"})
    else:
        tool_content = json.dumps({"status": "ok", "data": "all good"})

    log_record = {
        "tool_calls": [
            {
                "id": "call_1",
                "function": {"name": "test-tool", "arguments": "{}"},
            }
        ],
        "tool_results": [
            {
                "tool_call_id": "call_1",
                "content": tool_content,
            }
        ],
        "full_conversation": [],
        "reasoning": reasoning,
    }

    return {
        "status": status,
        "failure_type": failure_type,
        "_log_record": log_record,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def executor():
    """Create a fresh TestExecutor instance."""
    return TestExecutor()


# ---------------------------------------------------------------------------
# Tests — tool error present
# ---------------------------------------------------------------------------

class TestReclassifyWithToolError:
    """Scenarios where tool execution errors are detected."""

    def test_tool_error_with_objective_failure_type_stays_failed(self, executor):
        """Given a result with a tool error and failure_type='objective',
        When _reclassify_result is called,
        Then the status should remain 'failed'.
        """
        result = _make_result(
            status="failed",
            failure_type="objective",
            has_tool_error=True,
        )
        executor._reclassify_result(result)
        assert result["status"] == "failed"

    def test_tool_error_unknown_with_objective_in_reasoning_stays_failed(self, executor):
        """Given a result with a tool error, failure_type='unknown',
        and reasoning containing 'FAILURE_TYPE: OBJECTIVE',
        When _reclassify_result is called,
        Then the status should remain 'failed' because the reasoning
        overrides the unknown classification.
        """
        result = _make_result(
            status="failed",
            failure_type="unknown",
            has_tool_error=True,
            reasoning="The agent failed. FAILURE_TYPE: OBJECTIVE. Missing data.",
        )
        executor._reclassify_result(result)
        assert result["status"] == "failed"

    def test_tool_error_unknown_no_objective_becomes_needs_review(self, executor):
        """Given a result with a tool error, failure_type='unknown',
        and reasoning that does NOT mention OBJECTIVE,
        When _reclassify_result is called,
        Then the status should become 'needs_review'.
        """
        result = _make_result(
            status="failed",
            failure_type="unknown",
            has_tool_error=True,
            reasoning="The tool returned bad data.",
        )
        executor._reclassify_result(result)
        assert result["status"] == "needs_review"

    def test_tool_error_subjective_becomes_needs_review(self, executor):
        """Given a result with a tool error and failure_type='subjective',
        When _reclassify_result is called,
        Then the status should become 'needs_review'.
        """
        result = _make_result(
            status="failed",
            failure_type="subjective",
            has_tool_error=True,
        )
        executor._reclassify_result(result)
        assert result["status"] == "needs_review"


# ---------------------------------------------------------------------------
# Tests — no tool error
# ---------------------------------------------------------------------------

class TestReclassifyWithoutToolError:
    """Scenarios where no tool execution errors are detected."""

    def test_no_tool_error_objective_stays_failed(self, executor):
        """Given a failed result with no tool error and failure_type='objective',
        When _reclassify_result is called,
        Then the status should remain 'failed'.
        """
        result = _make_result(
            status="failed",
            failure_type="objective",
            has_tool_error=False,
        )
        executor._reclassify_result(result)
        assert result["status"] == "failed"

    def test_no_tool_error_unknown_becomes_needs_review(self, executor):
        """Given a failed result with no tool error and failure_type='unknown',
        When _reclassify_result is called,
        Then the status should become 'needs_review'.
        """
        result = _make_result(
            status="failed",
            failure_type="unknown",
            has_tool_error=False,
        )
        executor._reclassify_result(result)
        assert result["status"] == "needs_review"
