"""
Tests for scenario_runner helper functions.

Covers regression tests for:
  1. _enrich_from_agent — backfill latency, tools, raw responses from adapter
  2. _parse_tool_check_error — tool name extraction from error text
  3. _classify_tool_check_error — INFRA vs TOOL_CHECK classification
  4. _build_failure_log — error path logging correctness
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# Add project root so we can import src.test_helpers
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.test_helpers.scenario_runner import (
    ErrorType,
    _build_failure_log,
    _classify_tool_check_error,
    _enrich_from_agent,
    _parse_tool_check_error,
)


# ═══════════════════════════════════════════════════════════════
# 1. _enrich_from_agent
# ═══════════════════════════════════════════════════════════════


class TestEnrichFromAgent:
    """Given a log_record and an agent adapter, _enrich_from_agent should
    backfill latency, auth retries, raw responses, and tool calls."""

    def test_agent_none_is_noop(self):
        """When agent is None, log_record is unchanged."""
        record = {"e2e_latencies_ms": [100]}
        _enrich_from_agent(record, None)
        assert record == {"e2e_latencies_ms": [100]}

    def test_agent_falsy_is_noop(self):
        """When agent is falsy (0, empty string), log_record is unchanged."""
        record = {"status": "PASSED"}
        _enrich_from_agent(record, 0)
        assert record == {"status": "PASSED"}

    def test_latencies_backfilled_when_missing(self):
        """When log_record has no e2e_latencies_ms, they are backfilled from adapter."""
        agent = MagicMock()
        agent.e2e_latencies = [150.0, 200.0]
        agent.auth_retry_count = 0
        agent.raw_api_responses = []
        agent.raw_api_response = None

        record = {}
        _enrich_from_agent(record, agent)

        assert record["e2e_latencies_ms"] == [150.0, 200.0]
        assert record["e2e_latency_total_ms"] == 350.0

    def test_latencies_not_overwritten_when_present(self):
        """When log_record already has e2e_latencies_ms, adapter values are skipped."""
        agent = MagicMock()
        agent.e2e_latencies = [999.0]
        agent.auth_retry_count = 0
        agent.raw_api_responses = []
        agent.raw_api_response = None

        record = {"e2e_latencies_ms": [100.0], "e2e_latency_total_ms": 100.0}
        _enrich_from_agent(record, agent)

        assert record["e2e_latencies_ms"] == [100.0]
        assert record["e2e_latency_total_ms"] == 100.0

    def test_auth_retry_count_backfilled(self):
        """When adapter has auth_retry_count and record doesn't, it is backfilled."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 3
        agent.raw_api_responses = []
        agent.raw_api_response = None

        record = {}
        _enrich_from_agent(record, agent)

        assert record["auth_retry_count"] == 3

    def test_auth_retry_not_overwritten(self):
        """When log_record already has auth_retry_count, adapter value is skipped."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 5
        agent.raw_api_responses = []
        agent.raw_api_response = None

        record = {"auth_retry_count": 1}
        _enrich_from_agent(record, agent)

        assert record["auth_retry_count"] == 1

    def test_single_raw_response_stored_as_dict(self):
        """When adapter has one raw response, it's stored as a dict (not list)."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.raw_api_responses = [{"answer": "hello"}]
        agent.raw_api_response = None

        record = {}
        _enrich_from_agent(record, agent)

        assert record["raw_qagent_response"] == {"answer": "hello"}

    def test_multiple_raw_responses_stored_as_list(self):
        """When adapter has multiple raw responses, they're stored as a list."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.raw_api_responses = [{"turn": 1}, {"turn": 2}]
        agent.raw_api_response = None

        record = {}
        _enrich_from_agent(record, agent)

        assert record["raw_qagent_response"] == [{"turn": 1}, {"turn": 2}]

    def test_fallback_to_singular_raw_api_response(self):
        """When raw_api_responses is empty, falls back to raw_api_response (singular)."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.raw_api_responses = []
        agent.raw_api_response = {"fallback": True}

        record = {}
        _enrich_from_agent(record, agent)

        assert record["raw_qagent_response"] == {"fallback": True}

    @patch("src.test_helpers.scenario_runner.QAgentResponseParser", create=True)
    def test_tool_calls_extracted_via_parser(self, mock_parser_cls):
        """When raw responses exist and tool_calls is empty, parser extracts them."""
        # Set up the parser mock
        mock_parser_cls._extract_messages_from_response.return_value = [
            {"role": "assistant", "content": "I used a tool"}
        ]
        mock_parser_cls._find_last_ai_message.return_value = {
            "role": "assistant", "content": "I used a tool"
        }
        mock_parser_cls._extract_tool_data.return_value = (
            [{"name": "retrieve_contact_platform", "args": {}}],
            [{"content": "contact data"}],
        )

        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.raw_api_responses = [{"messages": []}]
        agent.raw_api_response = None

        record = {}

        # Patch the import inside _enrich_from_agent
        with patch.dict("sys.modules", {
            "src.adapters.q_agent_parser": MagicMock(
                QAgentResponseParser=mock_parser_cls
            )
        }):
            _enrich_from_agent(record, agent)

        assert record.get("tool_calls") == [
            {"name": "retrieve_contact_platform", "args": {}}
        ]
        assert record.get("tool_results") == ["contact data"]

    def test_empty_adapter_data_is_noop(self):
        """When adapter has all empty/zero values, record gets no new fields."""
        agent = MagicMock()
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.raw_api_responses = []
        agent.raw_api_response = None

        record = {"status": "PASSED"}
        _enrich_from_agent(record, agent)

        assert record == {"status": "PASSED"}

    def test_shared_session_latency_cursor_isolates_per_scenario(self):
        """
        Given a shared agent accumulating latencies across 3 sequential scenarios,
        When _enrich_from_agent is called after each scenario,
        Then each record gets only the NEW latencies from that scenario.

        This simulates single-session sequential runs where one QAgent adapter
        is reused across multiple prompts.
        """
        # Use a simple object instead of MagicMock (MagicMock auto-creates attrs)
        class FakeAgent:
            def __init__(self):
                self.e2e_latencies = []
                self.auth_retry_count = 0
                self.raw_api_responses = []
                self.raw_api_response = None

        agent = FakeAgent()

        # Scenario 1: agent responds in 1 turn (21000ms)
        agent.e2e_latencies = [21000.0]
        record1 = {}
        _enrich_from_agent(record1, agent)
        assert record1["e2e_latencies_ms"] == [21000.0]
        assert record1["e2e_latency_total_ms"] == 21000.0

        # Scenario 2: agent responds in 1 turn (9600ms) — cumulative list grows
        agent.e2e_latencies = [21000.0, 9600.0]
        record2 = {}
        _enrich_from_agent(record2, agent)
        assert record2["e2e_latencies_ms"] == [9600.0], \
            f"Scenario 2 should only get its own latency, got {record2['e2e_latencies_ms']}"
        assert record2["e2e_latency_total_ms"] == 9600.0

        # Scenario 3: agent responds in 2 turns (8600ms + 5000ms)
        agent.e2e_latencies = [21000.0, 9600.0, 8600.0, 5000.0]
        record3 = {}
        _enrich_from_agent(record3, agent)
        assert record3["e2e_latencies_ms"] == [8600.0, 5000.0], \
            f"Scenario 3 should get its 2 turns, got {record3['e2e_latencies_ms']}"
        assert record3["e2e_latency_total_ms"] == 13600.0

    def test_multi_session_latency_unaffected_by_cursor(self):
        """
        Given a fresh agent per scenario (multi-session mode),
        When _enrich_from_agent is called,
        Then the full latency list is assigned (no cursor interference).

        This verifies the cursor change doesn't break multi-session runs.
        """
        class FakeAgent:
            def __init__(self):
                self.e2e_latencies = []
                self.auth_retry_count = 0
                self.raw_api_responses = []
                self.raw_api_response = None

        # Scenario 1: fresh agent with 2-turn conversation
        agent1 = FakeAgent()
        agent1.e2e_latencies = [150.0, 200.0]
        record1 = {}
        _enrich_from_agent(record1, agent1)
        assert record1["e2e_latencies_ms"] == [150.0, 200.0]
        assert record1["e2e_latency_total_ms"] == 350.0

        # Scenario 2: different fresh agent with 3-turn conversation
        agent2 = FakeAgent()
        agent2.e2e_latencies = [100.0, 120.0, 130.0]
        record2 = {}
        _enrich_from_agent(record2, agent2)
        assert record2["e2e_latencies_ms"] == [100.0, 120.0, 130.0]
        assert record2["e2e_latency_total_ms"] == 350.0


# ═══════════════════════════════════════════════════════════════
# 2. _parse_tool_check_error
# ═══════════════════════════════════════════════════════════════


class TestParseToolCheckError:
    """Given a ToolCheckError message, _parse_tool_check_error should extract
    the actual tools that were called."""

    def test_no_tools_called_none(self):
        """When error says 'Tools actually called: None', returns empty list + False."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: None (no tools were called in this scenario)"
        )
        tools, has_tools = _parse_tool_check_error(msg)
        assert tools == []
        assert has_tools is False

    def test_single_tool_called(self):
        """When error lists one tool, it is extracted."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: ['search_institutions']"
        )
        tools, has_tools = _parse_tool_check_error(msg)
        assert tools == ["search_institutions"]
        assert has_tools is True

    def test_multiple_tools_called(self):
        """When error lists multiple tools, all are extracted."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: ['search_institutions', 'get_contacts_platform']"
        )
        tools, has_tools = _parse_tool_check_error(msg)
        assert tools == ["search_institutions", "get_contacts_platform"]
        assert has_tools is True

    def test_unrecognized_format_returns_empty(self):
        """When error message doesn't match expected format, returns empty list."""
        msg = "Some unexpected error format without tools info"
        tools, has_tools = _parse_tool_check_error(msg)
        assert tools == []
        assert has_tools is False

    def test_tools_with_double_quotes(self):
        """When tool names use double quotes, they are still extracted."""
        msg = (
            "Expected 'X' tool to be called.\n"
            'Tools actually called: ["tool_a", "tool_b"]'
        )
        tools, has_tools = _parse_tool_check_error(msg)
        assert tools == ["tool_a", "tool_b"]
        assert has_tools is True


# ═══════════════════════════════════════════════════════════════
# 3. _classify_tool_check_error
# ═══════════════════════════════════════════════════════════════


class TestClassifyToolCheckError:
    """Given a ToolCheckError message and message count, _classify_tool_check_error
    should distinguish INFRA failures from TOOL_CHECK failures."""

    def test_no_messages_no_tools_is_infrastructure(self):
        """When message_count=0 and no tools were called, classify as INFRA."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: None (no tools were called in this scenario)"
        )
        error_type, error_hint, actual_tools = _classify_tool_check_error(msg, 0)

        assert error_type == ErrorType.INFRASTRUCTURE
        assert "API failed" in error_hint
        assert actual_tools == []

    def test_tools_called_wrong_tool_is_tool_check(self):
        """When tools were called but not the expected one, classify as TOOL_CHECK."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: ['search_institutions']"
        )
        error_type, error_hint, actual_tools = _classify_tool_check_error(msg, 5)

        assert error_type == ErrorType.TOOL_CHECK
        assert "search_institutions" in error_hint
        assert actual_tools == ["search_institutions"]

    def test_tools_called_but_zero_messages_still_tool_check(self):
        """When message_count=0 but tools exist in error, classify as TOOL_CHECK (not INFRA).
        This is the bug-3 regression: message_count alone is unreliable."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: ['search_institutions']"
        )
        error_type, error_hint, actual_tools = _classify_tool_check_error(msg, 0)

        assert error_type == ErrorType.TOOL_CHECK
        assert actual_tools == ["search_institutions"]

    def test_messages_exist_no_tools_is_tool_check(self):
        """When there are messages but no tools called, classify as TOOL_CHECK."""
        msg = (
            "Expected 'retrieve_contact_platform' tool to be called.\n"
            "Tools actually called: None (no tools were called in this scenario)"
        )
        error_type, error_hint, actual_tools = _classify_tool_check_error(msg, 3)

        assert error_type == ErrorType.TOOL_CHECK
        assert "did not call any tools" in error_hint
        assert actual_tools == []


# ═══════════════════════════════════════════════════════════════
# 4. _build_failure_log
# ═══════════════════════════════════════════════════════════════


class TestBuildFailureLog:
    """Given scenario_def and error info, _build_failure_log should produce
    a well-structured log record."""

    @patch("src.test_helpers.scenario_runner.build_log_record")
    @patch("src.test_helpers.scenario_runner._enrich_from_agent")
    def test_basic_failure_log_structure(self, mock_enrich, mock_build):
        """When called with error info, the log record contains error fields."""
        mock_build.return_value = {"name": "test_scenario", "status": "FAILED"}

        scenario_def = {"name": "test_scenario", "agent": None}
        result = _build_failure_log(
            scenario_def,
            result=None,
            error_message="something broke",
            error_type=ErrorType.INFRASTRUCTURE,
            error_hint="Check connectivity",
        )

        assert result["error"] == "something broke"
        assert result["error_type"] == ErrorType.INFRASTRUCTURE
        assert result["error_hint"] == "Check connectivity"

    @patch("src.test_helpers.scenario_runner.build_log_record")
    @patch("src.test_helpers.scenario_runner._enrich_from_agent")
    def test_extra_fields_merged(self, mock_enrich, mock_build):
        """When extra_fields is provided, they are merged into the log record."""
        mock_build.return_value = {"name": "test_scenario"}

        result = _build_failure_log(
            {"name": "test_scenario"},
            result=None,
            error_message="error",
            error_type=ErrorType.JUDGE,
            error_hint="hint",
            extra_fields={"custom_key": "custom_value"},
        )

        assert result["custom_key"] == "custom_value"

    @patch("src.test_helpers.scenario_runner.build_log_record")
    @patch("src.test_helpers.scenario_runner._enrich_from_agent")
    def test_none_result_creates_fallback(self, mock_enrich, mock_build):
        """When result is None, _create_fallback_result provides a SimpleNamespace."""
        mock_build.return_value = {"status": "FAILED"}

        # The fallback result is passed to build_log_record; we verify build was called
        _build_failure_log(
            {"name": "test"}, result=None,
            error_message="boom", error_type="infra", error_hint="hint",
        )

        # build_log_record should have been called with a SimpleNamespace fallback
        call_args = mock_build.call_args
        fallback = call_args[0][1]
        assert isinstance(fallback, SimpleNamespace)
        assert fallback.success is False
        assert fallback.reasoning == "boom"

    @patch("src.test_helpers.scenario_runner.build_log_record")
    @patch("src.test_helpers.scenario_runner._enrich_from_agent")
    def test_existing_result_preserved(self, mock_enrich, mock_build):
        """When result is not None, it is passed through unchanged."""
        existing_result = SimpleNamespace(success=False, reasoning="judge said no")
        mock_build.return_value = {"status": "FAILED"}

        _build_failure_log(
            {"name": "test"}, result=existing_result,
            error_message="error", error_type="judge", error_hint="hint",
        )

        call_args = mock_build.call_args
        passed_result = call_args[0][1]
        assert passed_result is existing_result
