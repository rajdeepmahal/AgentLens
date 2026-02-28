"""
Tests for data enrichment and log record building.

Covers regression tests for:
  1. TestExecutor._enrich_log_record_from_agent — webapp-path enrichment
  2. build_log_record — primary record builder correctness
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# Add project root and webapp backend to path
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.test_executor import TestExecutor
from src.test_helpers.scenario_logger import build_log_record


# ═══════════════════════════════════════════════════════════════
# 1. TestExecutor._enrich_log_record_from_agent
# ═══════════════════════════════════════════════════════════════


class TestEnrichLogRecordFromAgent:
    """Given a log_record and an agent adapter, _enrich_log_record_from_agent
    should backfill raw responses, latencies, auth retries, and tool calls."""

    def test_none_log_record_is_noop(self):
        """When log_record is None, no exception is raised."""
        agent = MagicMock()
        TestExecutor._enrich_log_record_from_agent(None, agent)

    def test_none_agent_is_noop(self):
        """When agent is None, log_record is unchanged."""
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, None)
        assert record == {"status": "PASSED"}

    def test_both_none_is_noop(self):
        """When both log_record and agent are None, no exception is raised."""
        TestExecutor._enrich_log_record_from_agent(None, None)

    def test_single_raw_response_stored_as_dict(self):
        """When adapter has one raw response, it's stored as a dict."""
        agent = MagicMock()
        agent.raw_api_responses = [{"answer": "hello"}]
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["raw_qagent_response"] == {"answer": "hello"}

    def test_multiple_raw_responses_stored_as_list(self):
        """When adapter has multiple raw responses, they're stored as a list."""
        agent = MagicMock()
        agent.raw_api_responses = [{"turn": 1}, {"turn": 2}]
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["raw_qagent_response"] == [{"turn": 1}, {"turn": 2}]

    def test_fallback_to_singular_raw_api_response(self):
        """When raw_api_responses is empty, falls back to raw_api_response (singular)."""
        agent = MagicMock()
        agent.raw_api_responses = []
        agent.raw_api_response = {"fallback": True}
        agent.e2e_latencies = []
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["raw_qagent_response"] == {"fallback": True}

    def test_empty_responses_returns_early(self):
        """When both raw_api_responses and raw_api_response are empty/None, returns early."""
        agent = MagicMock()
        agent.raw_api_responses = []
        agent.raw_api_response = None
        agent.e2e_latencies = [100.0]
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        # Method returns early when no raw responses, so latencies are NOT backfilled
        assert "e2e_latencies_ms" not in record

    def test_latencies_backfilled(self):
        """When record has no e2e_latencies_ms, adapter values are backfilled."""
        agent = MagicMock()
        agent.raw_api_responses = [{"data": "x"}]
        agent.raw_api_response = None
        agent.e2e_latencies = [120.5, 80.3]
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["e2e_latencies_ms"] == [120.5, 80.3]
        assert record["e2e_latency_total_ms"] == pytest.approx(200.8)

    def test_latencies_not_overwritten(self):
        """When record already has e2e_latencies_ms, adapter values are skipped."""
        agent = MagicMock()
        agent.raw_api_responses = [{"data": "x"}]
        agent.raw_api_response = None
        agent.e2e_latencies = [999.0]
        agent.auth_retry_count = 0

        record = {"e2e_latencies_ms": [50.0], "e2e_latency_total_ms": 50.0}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["e2e_latencies_ms"] == [50.0]

    def test_auth_retry_count_backfilled(self):
        """When adapter has auth_retry_count and record doesn't, it is backfilled."""
        agent = MagicMock()
        agent.raw_api_responses = [{"data": "x"}]
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 2

        record = {"status": "FAILED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record["auth_retry_count"] == 2

    @patch("app.services.test_executor.QAgentResponseParser", create=True)
    def test_tool_calls_extracted_via_parser(self, mock_parser_cls):
        """When raw responses exist and tool_calls is empty, parser extracts them."""
        mock_parser_cls._extract_messages_from_response.return_value = [
            {"role": "assistant", "content": "tool call result"}
        ]
        mock_parser_cls._find_last_ai_message.return_value = {
            "role": "assistant", "content": "tool call result"
        }
        mock_parser_cls._extract_tool_data.return_value = (
            [{"name": "search_institutions", "args": {"q": "test"}}],
            [{"content": "results"}],
        )

        agent = MagicMock()
        agent.raw_api_responses = [{"messages": []}]
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 0

        record = {"status": "FAILED"}

        with patch.dict("sys.modules", {
            "src.adapters.q_agent_parser": MagicMock(
                QAgentResponseParser=mock_parser_cls
            )
        }):
            TestExecutor._enrich_log_record_from_agent(record, agent)

        assert record.get("tool_calls") == [
            {"name": "search_institutions", "args": {"q": "test"}}
        ]
        assert record.get("tool_results") == ["results"]


# ═══════════════════════════════════════════════════════════════
# 2. build_log_record
# ═══════════════════════════════════════════════════════════════


class TestBuildLogRecord:
    """Given a scenario_def and result, build_log_record should extract
    latencies, tool calls, raw responses, and clean internal fields."""

    def _make_result(self, messages=None, success=True, reasoning=None):
        """Helper to create a result-like object."""
        return SimpleNamespace(
            success=success,
            reasoning=reasoning,
            passed_criteria=["criterion_1"] if success else None,
            failed_criteria=None if success else ["criterion_1"],
            messages=messages or [],
        )

    def _make_scenario_def(self, **overrides):
        """Helper to create a minimal scenario definition."""
        base = {
            "name": "test_scenario",
            "description": "A test scenario",
            "testrail_id": "C12345",
            "user_query": "What is the contact info?",
        }
        base.update(overrides)
        return base

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_e2e_latencies_extracted_from_messages(self):
        """When assistant messages have _e2e_latency_ms, they are extracted."""
        messages = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi", "_e2e_latency_ms": 150.0},
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": "answer", "_e2e_latency_ms": 200.0},
        ]
        result = self._make_result(messages=messages)
        record = build_log_record(self._make_scenario_def(), result)

        assert record["e2e_latencies_ms"] == [150.0, 200.0]
        assert record["e2e_latency_total_ms"] == 350.0

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_tool_calls_extracted_from_assistant_messages(self):
        """When assistant messages have tool_calls, they are extracted."""
        tool_call = {"name": "retrieve_contact_platform", "arguments": "{}"}
        messages = [
            {"role": "user", "content": "get contacts"},
            {"role": "assistant", "content": "calling tool", "tool_calls": [tool_call]},
        ]
        result = self._make_result(messages=messages)
        record = build_log_record(self._make_scenario_def(), result)

        assert record["tool_calls"] == [tool_call]

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_raw_responses_extracted_and_stored(self):
        """When messages have _raw_qagent_response, they are collected at top level."""
        messages = [
            {"role": "assistant", "content": "resp", "_raw_qagent_response": {"api": "data"}},
        ]
        result = self._make_result(messages=messages)
        record = build_log_record(self._make_scenario_def(), result)

        assert record["raw_qagent_responses"] == [{"api": "data"}]
        assert record["raw_qagent_response"] == {"api": "data"}

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_internal_fields_cleaned_from_full_conversation(self):
        """When messages have _-prefixed fields, they are removed from full_conversation."""
        messages = [
            {
                "role": "assistant",
                "content": "response",
                "_e2e_latency_ms": 100.0,
                "_raw_qagent_response": {"data": "x"},
                "_auth_retry_occurred": True,
            },
        ]
        result = self._make_result(messages=messages)
        record = build_log_record(self._make_scenario_def(), result)

        # full_conversation should NOT have _-prefixed keys
        for msg in record["full_conversation"]:
            for key in msg:
                assert not key.startswith("_"), f"Internal field '{key}' leaked into full_conversation"

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_empty_messages_handled_gracefully(self):
        """When result has no messages, record is built without errors."""
        result = self._make_result(messages=[])
        record = build_log_record(self._make_scenario_def(), result)

        assert record["message_count"] == 0
        assert record["full_conversation"] == []
        assert record["tool_calls"] == []
        assert "e2e_latencies_ms" not in record

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_none_messages_handled_gracefully(self):
        """When result.messages is None, record is built without errors."""
        result = SimpleNamespace(
            success=True, reasoning=None,
            passed_criteria=None, failed_criteria=None,
            messages=None,
        )
        record = build_log_record(self._make_scenario_def(), result)

        assert record["message_count"] == 0
        assert record["full_conversation"] == []

    @patch.dict(os.environ, {"TEST_ENV": "test", "Q_AGENT_API": "http://test", "SCENARIO_MODEL": "gpt-4"})
    def test_auth_retry_count_computed(self):
        """When assistant messages have _auth_retry_occurred, count is computed."""
        messages = [
            {"role": "assistant", "content": "r1", "_auth_retry_occurred": True},
            {"role": "assistant", "content": "r2", "_auth_retry_occurred": False},
            {"role": "assistant", "content": "r3", "_auth_retry_occurred": True},
        ]
        result = self._make_result(messages=messages)
        record = build_log_record(self._make_scenario_def(), result)

        assert record["auth_retry_count"] == 2
