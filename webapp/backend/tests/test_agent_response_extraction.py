"""
Tests for agent response extraction and storage in ScenarioResult.

Covers:
  1. _extract_agent_response_text — all extraction paths
  2. agent_response stored in ScenarioResult.raw_response
  3. agent_response serialized to API response via agent_response field
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.test_executor import TestExecutor


# ═══════════════════════════════════════════════════════════════
# 1. _extract_agent_response_text — extraction paths
# ═══════════════════════════════════════════════════════════════


class TestExtractAgentResponseText:
    """Given various log_record shapes, the correct agent text should be extracted."""

    def test_returns_none_when_log_record_is_none(self):
        """When log_record is None, then None is returned."""
        result = TestExecutor._extract_agent_response_text(None)
        assert result is None

    def test_returns_none_when_log_record_is_empty(self):
        """When log_record is empty dict, then None is returned."""
        result = TestExecutor._extract_agent_response_text({})
        assert result is None

    def test_extracts_from_assistant_responses_list(self):
        """When assistant_responses is a list of strings, then they are joined."""
        log_record = {"assistant_responses": ["Hello, here are the shareholders.", "In summary: Vanguard leads."]}
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Hello, here are the shareholders.\nIn summary: Vanguard leads."

    def test_extracts_single_assistant_response(self):
        """When assistant_responses has one item, then that item is returned."""
        log_record = {"assistant_responses": ["The stock closed at $182.50."]}
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "The stock closed at $182.50."

    def test_skips_empty_assistant_responses(self):
        """When assistant_responses contains empty strings, then they are filtered out."""
        log_record = {"assistant_responses": ["", "Valid response", ""]}
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Valid response"

    def test_extracts_from_raw_qagent_response_dict_with_text_field(self):
        """When raw_qagent_response is a dict with a direct text field, then it is returned."""
        log_record = {
            "raw_qagent_response": {"text": "Here are the top 5 funds."}
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Here are the top 5 funds."

    def test_extracts_from_raw_qagent_response_dict_with_messages(self):
        """When raw_qagent_response has a messages array with assistant role, then text is extracted."""
        log_record = {
            "raw_qagent_response": {
                "messages": [
                    {"role": "user", "content": "Who are the top shareholders?"},
                    {"role": "assistant", "content": "Vanguard holds 8.2%."},
                ]
            }
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Vanguard holds 8.2%."

    def test_extracts_from_raw_qagent_response_list(self):
        """When raw_qagent_response is a list of dicts, then texts are extracted and joined."""
        log_record = {
            "raw_qagent_response": [
                {"text": "Turn one response."},
                {"text": "Turn two response."},
            ]
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Turn one response.\nTurn two response."

    def test_falls_back_to_full_conversation(self):
        """When no direct response fields exist, then last assistant message from conversation is used."""
        log_record = {
            "full_conversation": [
                {"role": "user", "content": "What are the top shareholders?"},
                {"role": "assistant", "content": "Vanguard holds 8.2%."},
            ]
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Vanguard holds 8.2%."

    def test_full_conversation_joins_multiple_assistant_messages_in_isolated_mode(self):
        """When multiple assistant messages exist in isolated mode, then all are joined."""
        log_record = {
            "full_conversation": [
                {"role": "user", "content": "Query"},
                {"role": "assistant", "content": "First turn."},
                {"role": "user", "content": "Follow-up"},
                {"role": "assistant", "content": "Second turn."},
            ]
        }
        result = TestExecutor._extract_agent_response_text(log_record, prev_response_count=0)
        assert result == "First turn.\nSecond turn."

    def test_shared_mode_uses_only_last_assistant_message(self):
        """When prev_response_count > 0 (shared mode), then only the last assistant message is used."""
        log_record = {
            "full_conversation": [
                {"role": "assistant", "content": "Previous scenario response."},
                {"role": "user", "content": "New query"},
                {"role": "assistant", "content": "Current scenario response."},
            ]
        }
        result = TestExecutor._extract_agent_response_text(log_record, prev_response_count=1)
        assert result == "Current scenario response."

    def test_shared_mode_skips_previous_assistant_responses(self):
        """When prev_response_count > 0, only responses after that index are used."""
        log_record = {
            "assistant_responses": ["Scenario 1 response.", "Scenario 2 response.", "Scenario 3 response."]
        }
        result = TestExecutor._extract_agent_response_text(log_record, prev_response_count=2)
        assert result == "Scenario 3 response."

    def test_assistant_responses_takes_priority_over_raw_qagent(self):
        """When both assistant_responses and raw_qagent_response exist, assistant_responses wins."""
        log_record = {
            "assistant_responses": ["Direct response text."],
            "raw_qagent_response": {"content": [{"type": "text", "text": "Raw response text."}]},
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result == "Direct response text."

    def test_returns_none_when_no_assistant_content_found(self):
        """When log record has keys but no assistant content, then None is returned."""
        log_record = {
            "full_conversation": [
                {"role": "user", "content": "Question"},
            ]
        }
        result = TestExecutor._extract_agent_response_text(log_record)
        assert result is None


# ═══════════════════════════════════════════════════════════════
# 2. ScenarioResult.raw_response stores extracted agent text
# ═══════════════════════════════════════════════════════════════


class TestScenarioResultRawResponse:
    """Given ScenarioResult dataclass, raw_response should store agent text."""

    def test_raw_response_defaults_to_none(self):
        """When ScenarioResult is created without raw_response, then it is None."""
        from app.core.state import ScenarioResult, ScenarioStatus

        result = ScenarioResult(testrail_id=1, scenario_name="Test", iteration=1)
        assert result.raw_response is None

    def test_raw_response_stores_agent_text(self):
        """When raw_response is set, then it persists on the dataclass."""
        from app.core.state import ScenarioResult, ScenarioStatus

        agent_text = "The top 5 shareholders are: 1. Vanguard Group 8.2%..."
        result = ScenarioResult(
            testrail_id=100,
            scenario_name="Who are my top shareholders?",
            iteration=1,
            status=ScenarioStatus.NEEDS_REVIEW,
            raw_response=agent_text,
        )
        assert result.raw_response == agent_text


# ═══════════════════════════════════════════════════════════════
# 3. API serializes raw_response as agent_response
# ═══════════════════════════════════════════════════════════════


class TestAgentResponseSerialization:
    """Given ScenarioResult with raw_response, the API should expose it as agent_response."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        yield
        app_state._runs.clear()

    def test_raw_response_exposed_as_agent_response_in_api(self, client):
        """Given raw_response on ScenarioResult, when run detail is fetched,
        then agent_response field contains the text."""
        from app.core.state import app_state, TestRun, ScenarioResult, ScenarioStatus, RunStatus

        run = TestRun(
            id="run-1",
            scenario_file_id="f1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=1,
            status=RunStatus.COMPLETED,
        )
        run.results["42_1"] = ScenarioResult(
            testrail_id=42,
            scenario_name="What is the latest stock price?",
            iteration=1,
            status=ScenarioStatus.PASSED,
            raw_response="NVIDIA closed at $875.20 on 2025-09-30.",
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1")
        assert response.status_code == 200

        result = response.json()["results"][0]
        assert "agent_response" in result
        assert result["agent_response"] == "NVIDIA closed at $875.20 on 2025-09-30."

    def test_agent_response_field_present_even_when_null(self, client):
        """Given no raw_response, when run detail is fetched,
        then agent_response field is present but null."""
        from app.core.state import app_state, TestRun, ScenarioResult, ScenarioStatus, RunStatus

        run = TestRun(
            id="run-2",
            scenario_file_id="f1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=1,
            status=RunStatus.COMPLETED,
        )
        run.results["43_1"] = ScenarioResult(
            testrail_id=43,
            scenario_name="Error scenario",
            iteration=1,
            status=ScenarioStatus.ERROR,
        )
        app_state._runs["run-2"] = run

        response = client.get("/api/runs/run-2")
        assert response.status_code == 200

        result = response.json()["results"][0]
        assert "agent_response" in result
        assert result["agent_response"] is None
