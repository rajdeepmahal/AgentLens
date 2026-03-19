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


# ═══════════════════════════════════════════════════════════════
# 3. Conversation endpoint enrichment
# ═══════════════════════════════════════════════════════════════


class TestEnrichmentConversationEndpoint:
    """Given an agent with endpoint_mode='conversation',
    _enrich_log_record_from_agent should use extract_conversation_response
    and backfill synthesized content into assistant_responses."""

    def _make_agent(self, raw_responses, endpoint_mode="conversation"):
        agent = MagicMock()
        agent.raw_api_responses = raw_responses
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.endpoint_mode = endpoint_mode
        return agent

    def test_conversation_endpoint_uses_extract_conversation_response(self):
        """Given an agent with endpoint_mode='conversation' and inline toolCalls,
        When _enrich_log_record_from_agent is called,
        Then tool calls are extracted via extract_conversation_response path."""
        import json
        raw = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Show revenue"},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [{
                            "id": "tc_1",
                            "type": "function",
                            "function": {
                                "name": "present_data_table",
                                "arguments": json.dumps({
                                    "title": "Revenue",
                                    "columns": [{"id": "co", "label": "Company"}],
                                    "rows": [{"co": "AAPL"}],
                                }),
                            }
                        }],
                    },
                    {"role": "tool", "toolCallId": "tc_1", "content": "{}"},
                ]
            }
        }
        agent = self._make_agent([raw])
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        # Tool calls should be extracted
        assert record.get("tool_calls") is not None
        assert len(record["tool_calls"]) == 1
        assert record["tool_calls"][0]["function"]["name"] == "present_data_table"

    def test_synthesized_content_backfilled_when_empty(self):
        """Given a /conversation response where last AI message has empty content,
        When _enrich_log_record_from_agent is called,
        Then synthesized content is backfilled into assistant_responses[-1]."""
        import json
        raw = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Show chart"},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [{
                            "id": "tc_1",
                            "type": "function",
                            "function": {
                                "name": "present_data_table",
                                "arguments": json.dumps({
                                    "title": "My Table",
                                    "columns": [{"id": "x", "label": "X"}],
                                    "rows": [{"x": "1"}],
                                }),
                            }
                        }],
                    },
                    {"role": "tool", "toolCallId": "tc_1", "content": "{}"},
                ]
            }
        }
        agent = self._make_agent([raw])
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        # The assistant_responses should be backfilled with synthesized content
        responses = record.get("assistant_responses", [])
        assert len(responses) >= 1
        # The last response should contain something meaningful (not empty)
        last_resp = responses[-1]
        assert last_resp, "Last assistant response should be non-empty after synthesis"
        assert "My Table" in last_resp

    def test_tool_calls_collected_from_conversation_response(self):
        """Given a /conversation response with multiple tool calls across messages,
        When _enrich_log_record_from_agent is called,
        Then all tool calls are collected correctly."""
        import json
        raw = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Compare financials"},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [{
                            "id": "tc_1",
                            "type": "function",
                            "function": {
                                "name": "search_institutions",
                                "arguments": json.dumps({"q": "test"}),
                            },
                        }],
                    },
                    {"role": "tool", "toolCallId": "tc_1", "content": '{"results": []}'},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [{
                            "id": "tc_2",
                            "type": "function",
                            "function": {
                                "name": "present_data_table",
                                "arguments": json.dumps({
                                    "title": "Results",
                                    "columns": [],
                                    "rows": [],
                                }),
                            },
                        }],
                    },
                    {"role": "tool", "toolCallId": "tc_2", "content": "{}"},
                ]
            }
        }
        agent = self._make_agent([raw])
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        tool_calls = record.get("tool_calls", [])
        assert len(tool_calls) == 2
        names = [tc["function"]["name"] for tc in tool_calls]
        assert "search_institutions" in names
        assert "present_data_table" in names


# ═══════════════════════════════════════════════════════════════
# 4. has_real_content guard for assistant_responses
# ═══════════════════════════════════════════════════════════════


class TestEnrichmentHasRealContentGuard:
    """Tests that the has_real_content guard correctly controls
    whether assistant_responses is overwritten by synthesized content."""

    def _make_agent(self, raw_responses, endpoint_mode="conversation"):
        agent = MagicMock()
        agent.raw_api_responses = raw_responses
        agent.raw_api_response = None
        agent.e2e_latencies = []
        agent.auth_retry_count = 0
        agent.endpoint_mode = endpoint_mode
        return agent

    def test_empty_responses_overwritten_by_synthesized(self):
        """Given assistant_responses = ["", "", ""] (all empty),
        When _enrich_log_record_from_agent runs,
        Then they are overwritten by synthesized content."""
        import json
        raw = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Q1"},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [{
                            "id": "tc_1",
                            "type": "function",
                            "function": {
                                "name": "present_data_table",
                                "arguments": json.dumps({
                                    "title": "Synth",
                                    "columns": [{"id": "a", "label": "A"}],
                                    "rows": [{"a": "v"}],
                                }),
                            }
                        }],
                    },
                    {"role": "tool", "toolCallId": "tc_1", "content": "{}"},
                ]
            }
        }
        agent = self._make_agent([raw])
        record = {"status": "PASSED", "assistant_responses": ["", "", ""]}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        # Since all existing responses are empty (falsy), has_real_content is False
        # and the synthesized content should overwrite
        responses = record.get("assistant_responses", [])
        # At least one response should be non-empty now
        assert any(r for r in responses), "Synthesized content should overwrite empty responses"

    def test_real_content_not_overwritten(self):
        """Given assistant_responses = ["", "real content", ""],
        When _enrich_log_record_from_agent runs,
        Then they are NOT overwritten (has real content)."""
        import json
        raw = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Q1"},
                    {"role": "ai", "content": "real content"},
                ]
            }
        }
        agent = self._make_agent([raw])
        record = {"status": "PASSED", "assistant_responses": ["", "real content", ""]}
        TestExecutor._enrich_log_record_from_agent(record, agent)

        # Since "real content" is truthy, has_real_content is True
        # The existing responses should NOT be overwritten
        assert record["assistant_responses"] == ["", "real content", ""]


# ═══════════════════════════════════════════════════════════════
# 5. Widget deduplication in HTMLViewer
# ═══════════════════════════════════════════════════════════════


class TestWidgetDeduplication:
    """Tests for widget deduplication logic used in HTMLViewer.
    The logic keeps only the LAST tool call per (tool_name, title) pair."""

    @staticmethod
    def _deduplicate(tool_calls: list) -> list:
        """Reproduce the deduplication logic from html_viewer.py."""
        import json as _json
        presentation_tool_calls_raw = []
        for tc in tool_calls:
            if isinstance(tc, dict):
                func = tc.get("function", {})
                tool_name = func.get("name", "")
                if tool_name in (
                    "present_data_table", "PresentDataTable",
                    "present_chart", "PresentChart",
                    "present_kpis", "PresentKPIs", "present_kpi", "PresentKPI",
                ):
                    presentation_tool_calls_raw.append({
                        "tool_name": tool_name,
                        "arguments": func.get("arguments", "{}"),
                    })
        # Deduplicate: keep last occurrence per (tool_name, title) pair
        seen = {}
        for ptc in presentation_tool_calls_raw:
            try:
                args = _json.loads(ptc["arguments"])
                title = args.get("title", "")
            except Exception:
                title = ""
            key = (ptc["tool_name"], title)
            seen[key] = ptc
        return list(seen.values())

    def test_duplicate_chart_same_title_keeps_last(self):
        """Given two present_chart tool calls with the same title,
        When deduplication runs,
        Then only the LAST one is kept."""
        import json
        tc1 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "Revenue Trend", "version": 1}),
            }
        }
        tc2 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "Revenue Trend", "version": 2}),
            }
        }
        result = self._deduplicate([tc1, tc2])
        assert len(result) == 1
        args = json.loads(result[0]["arguments"])
        assert args["version"] == 2, "Should keep the last (version 2), not the first"

    def test_different_titles_both_kept(self):
        """Given two present_chart tool calls with different titles,
        When deduplication runs,
        Then both are kept."""
        import json
        tc1 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "Revenue"}),
            }
        }
        tc2 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "EBITDA"}),
            }
        }
        result = self._deduplicate([tc1, tc2])
        assert len(result) == 2

    def test_different_tool_types_same_title_both_kept(self):
        """Given present_chart and present_data_table with same title,
        When deduplication runs,
        Then both are kept (different tool_name keys)."""
        import json
        tc1 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "Revenue"}),
            }
        }
        tc2 = {
            "function": {
                "name": "present_data_table",
                "arguments": json.dumps({"title": "Revenue"}),
            }
        }
        result = self._deduplicate([tc1, tc2])
        assert len(result) == 2

    def test_non_presentation_tools_excluded(self):
        """Given a mix of presentation and non-presentation tools,
        When deduplication runs,
        Then non-presentation tools are excluded."""
        import json
        tc1 = {
            "function": {
                "name": "search_institutions",
                "arguments": json.dumps({"q": "test"}),
            }
        }
        tc2 = {
            "function": {
                "name": "present_chart",
                "arguments": json.dumps({"title": "Chart"}),
            }
        }
        result = self._deduplicate([tc1, tc2])
        assert len(result) == 1
        assert result[0]["tool_name"] == "present_chart"
