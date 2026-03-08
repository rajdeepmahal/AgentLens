"""
Tests for TestExecutor._run_scenario() exception handling paths.

Covers:
  1. Success path — run_scenario_test completes normally
  2. ToolCheckError path — expected tool was not called
  3. AssertionError with OBJECTIVE marker
  4. AssertionError with SUBJECTIVE marker
  5. AssertionError without failure type marker (unknown)
  6. Generic Exception — infrastructure error
  7. _enrich_log_record_from_agent static method
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest
import pytest_asyncio

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.test_executor import TestExecutor


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def executor():
    """Create a fresh TestExecutor instance."""
    return TestExecutor()


@pytest.fixture
def base_scenario():
    """Minimal scenario dict used across tests."""
    return {
        "name": "Test Scenario",
        "testrail_id": 12345,
        "steps": [{"user": "What is the stock price?"}],
        "max_turns": 6,
    }


@pytest.fixture
def base_config():
    """Minimal config dict used across tests."""
    return {
        "environment": "staging",
        "llm_model": "gpt-4o-mini",
        "api_url": "https://api.example.com",
        "organization_id": "org-1",
        "user_id_q4": "user-1",
        "user_email": "test@example.com",
        "base_url": "https://example.com",
        "q_agent_version": "v1",
        "stream_enabled": False,
        "organization_name": "TestOrg",
        "q4_security_id": "sec-1",
        "symbol": "TEST",
        "exchange": "NYSE",
    }


# Patch targets for the imports inside _run_scenario
PATCH_SCENARIO_LIB = "app.services.test_executor.TestExecutor._run_scenario"
IMPORT_PREFIX = "app.services.test_executor"


def _build_patches():
    """Return a dict of common patch targets used by _run_scenario tests."""
    return {
        "scenario_lib": "scenario",
        "QAgent": "src.adapters.q_agent_adapter.QAgent",
        "QAgentConfig": "src.adapters.q_agent_config.QAgentConfig",
        "build_script": "src.test_helpers.scenario_loader.build_script",
        "validate_scenario_def": "src.test_helpers.scenario_loader.validate_scenario_def",
        "run_scenario_test": "src.test_helpers.scenario_runner.run_scenario_test",
        "preprocess_file_attachment": "src.test_helpers.scenario_runner.preprocess_file_attachment",
    }


# ═══════════════════════════════════════════════════════════════
# 1. Success path
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioSuccess:
    """Given run_scenario_test completes without raising, _run_scenario should
    return a passed result with judge_verdict='pass'."""

    @pytest.mark.asyncio
    async def test_success_returns_passed_status(self, executor, base_scenario, base_config):
        """Given a scenario that passes all checks,
        When _run_scenario is called,
        Then it returns status='passed' and judge_verdict='pass'.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            # Simulate run_scenario_test appending a log record via record_sink
            async def fake_run(scenario_def, set_id, cache_key, max_turns, record_sink):
                record_sink({
                    "reasoning": "All criteria met",
                    "tool_calls": [],
                })

            mock_run.side_effect = fake_run

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "passed"
        assert result["judge_verdict"] == "pass"
        assert result["judge_reasoning"] == "All criteria met"
        assert result["testrail_id"] == 12345
        assert result["scenario_name"] == "Test Scenario"

    @pytest.mark.asyncio
    async def test_success_extracts_tool_call_names(self, executor, base_scenario, base_config):
        """Given a log record with tool_calls dicts,
        When _run_scenario succeeds,
        Then tool_call_names are extracted from function.name.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            async def fake_run(scenario_def, set_id, cache_key, max_turns, record_sink):
                record_sink({
                    "reasoning": "pass",
                    "tool_calls": [
                        {"function": {"name": "search_institutions"}, "args": {}},
                        {"function": {"name": "get_contacts"}, "args": {}},
                    ],
                })

            mock_run.side_effect = fake_run

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["tool_calls"] == ["search_institutions", "get_contacts"]


# ═══════════════════════════════════════════════════════════════
# 2. ToolCheckError path
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioToolCheckError:
    """Given run_scenario_test raises ToolCheckError, _run_scenario should
    return status='failed' with failure_type='objective' and error_type='tool_check'."""

    @pytest.mark.asyncio
    async def test_tool_check_error_returns_failed(self, executor, base_scenario, base_config):
        """Given run_scenario_test raises ToolCheckError,
        When _run_scenario is called,
        Then it returns status='failed', error_type='tool_check', failure_type='objective'.
        """
        from src.test_helpers.tool_checker import ToolCheckError

        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            mock_run.side_effect = ToolCheckError(
                "Expected 'retrieve_contact_platform' tool to be called.\n"
                "Tools actually called: ['search_institutions']"
            )

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["failure_type"] == "objective"
        assert result["error_type"] == "tool_check"
        assert result["judge_verdict"] == "fail"
        assert "retrieve_contact_platform" in result["judge_reasoning"]

    @pytest.mark.asyncio
    async def test_tool_check_error_with_captured_log_record(self, executor, base_scenario, base_config):
        """Given ToolCheckError and a captured log record exists,
        When _run_scenario is called,
        Then tool_calls are extracted from the log record.
        """
        from src.test_helpers.tool_checker import ToolCheckError

        mock_agent = MagicMock()
        mock_agent.raw_api_responses = [{"messages": []}]
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = [100.0]
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            # Simulate record_sink being called before the error
            original_side_effect = mock_run.side_effect

            async def fake_run_then_raise(scenario_def, set_id, cache_key, max_turns, record_sink):
                record_sink({
                    "tool_calls": [{"function": {"name": "search_institutions"}}],
                    "reasoning": "wrong tool used",
                })
                raise ToolCheckError("Expected 'retrieve_contact_platform'")

            mock_run.side_effect = fake_run_then_raise

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["error_type"] == "tool_check"
        assert result["tool_calls"] == ["search_institutions"]


# ═══════════════════════════════════════════════════════════════
# 3. AssertionError with OBJECTIVE marker
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioAssertionErrorObjective:
    """Given run_scenario_test raises AssertionError with 'FAILURE_TYPE: OBJECTIVE',
    _run_scenario should return failure_type='objective'."""

    @pytest.mark.asyncio
    async def test_objective_failure_type(self, executor, base_scenario, base_config):
        """Given AssertionError with OBJECTIVE marker,
        When _run_scenario is called,
        Then failure_type is 'objective'.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            # Note: The code catches "AssertionError" (typo in source) which is
            # actually just AssertionError — a custom exception or typo for AssertionError.
            # We need to check what type it actually catches.
            mock_run.side_effect = AssertionError(
                "Scenario failed. FAILURE_TYPE: OBJECTIVE - Agent gave wrong answer"
            )

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["failure_type"] == "objective"
        assert result["judge_verdict"] == "fail"
        assert result["error_type"] == "judge"


# ═══════════════════════════════════════════════════════════════
# 4. AssertionError with SUBJECTIVE marker
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioAssertionErrorSubjective:
    """Given run_scenario_test raises AssertionError with 'FAILURE_TYPE: SUBJECTIVE',
    _run_scenario should return failure_type='subjective'."""

    @pytest.mark.asyncio
    async def test_subjective_failure_type(self, executor, base_scenario, base_config):
        """Given AssertionError with SUBJECTIVE marker,
        When _run_scenario is called,
        Then failure_type is 'subjective'.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            mock_run.side_effect = AssertionError(
                "Scenario failed. FAILURE_TYPE: SUBJECTIVE - Tone was not professional"
            )

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["failure_type"] == "subjective"
        assert result["judge_verdict"] == "fail"
        assert result["error_type"] == "judge"


# ═══════════════════════════════════════════════════════════════
# 5. AssertionError without failure type marker (unknown)
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioAssertionErrorUnknown:
    """Given run_scenario_test raises AssertionError without a FAILURE_TYPE marker,
    _run_scenario should return failure_type='unknown'."""

    @pytest.mark.asyncio
    async def test_unknown_failure_type(self, executor, base_scenario, base_config):
        """Given AssertionError without type marker,
        When _run_scenario is called,
        Then failure_type is 'unknown'.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            mock_run.side_effect = AssertionError(
                "Scenario failed. Agent did not meet expectations"
            )

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["failure_type"] == "unknown"
        assert result["judge_verdict"] == "fail"
        assert result["error_type"] == "judge"

    @pytest.mark.asyncio
    async def test_judge_reasoning_from_log_record_preferred(self, executor, base_scenario, base_config):
        """Given AssertionError and log_record has reasoning,
        When _run_scenario is called,
        Then judge_reasoning comes from log_record, not error message.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            async def fake_run_then_raise(scenario_def, set_id, cache_key, max_turns, record_sink):
                record_sink({
                    "reasoning": "Clean judge reasoning from log record",
                    "tool_calls": [],
                })
                raise AssertionError("Scenario failed. Ugly error message")

            mock_run.side_effect = fake_run_then_raise

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["judge_reasoning"] == "Clean judge reasoning from log record"


# ═══════════════════════════════════════════════════════════════
# 6. Generic Exception
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioGenericException:
    """Given run_scenario_test raises a generic Exception, _run_scenario should
    return status='failed' with error_type='infrastructure'."""

    @pytest.mark.asyncio
    async def test_generic_exception_returns_infrastructure_error(self, executor, base_scenario, base_config):
        """Given a generic Exception is raised,
        When _run_scenario is called,
        Then it returns status='failed' and error_type='infrastructure'.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            mock_run.side_effect = RuntimeError("Connection timeout to QAgent API")

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["error_type"] == "infrastructure"
        assert result["error_message"] == "Connection timeout to QAgent API"
        assert result["testrail_id"] == 12345
        assert result["scenario_name"] == "Test Scenario"
        # Generic exceptions should NOT have judge_verdict
        assert "judge_verdict" not in result

    @pytest.mark.asyncio
    async def test_exception_without_captured_records(self, executor, base_scenario, base_config):
        """Given an exception before any log record is captured,
        When _run_scenario is called,
        Then _log_record is None in the result.
        """
        mock_agent = MagicMock()
        mock_agent.raw_api_responses = []
        mock_agent.raw_api_response = None
        mock_agent.e2e_latencies = []
        mock_agent.auth_retry_count = 0

        with patch("scenario.configure"), \
             patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent), \
             patch("src.adapters.q_agent_config.QAgentConfig"), \
             patch("src.test_helpers.scenario_loader.build_script", return_value=("script_obj", base_scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test", new_callable=AsyncMock) as mock_run, \
             patch("src.test_helpers.scenario_runner.preprocess_file_attachment", new_callable=AsyncMock, return_value=None):

            # Exception raised without record_sink being called first
            mock_run.side_effect = ValueError("Unexpected data format")

            result = await executor._run_scenario(
                base_scenario, "run-1", base_config,
                token="tok", password="pw", llm_api_key="key",
            )

        assert result["status"] == "failed"
        assert result["error_type"] == "infrastructure"
        assert result["_log_record"] is None


# ═══════════════════════════════════════════════════════════════
# 7. _enrich_log_record_from_agent
# ═══════════════════════════════════════════════════════════════


class TestEnrichLogRecordFromAgent:
    """Given a log_record and an agent, _enrich_log_record_from_agent should
    backfill raw_qagent_response, latencies, and auth retries."""

    def test_none_log_record_is_noop(self):
        """When log_record is None, nothing happens (no exception)."""
        agent = MagicMock()
        TestExecutor._enrich_log_record_from_agent(None, agent)
        # Should not raise

    def test_none_agent_is_noop(self):
        """When agent is None, log_record is unchanged."""
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, None)
        assert record == {"status": "PASSED"}

    def test_both_none_is_noop(self):
        """When both log_record and agent are None, nothing happens."""
        TestExecutor._enrich_log_record_from_agent(None, None)

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_single_raw_response_stored_as_dict(self, _mock_parser):
        """When agent has one raw response, it's stored as dict (not list)."""
        agent = SimpleNamespace(
            raw_api_responses=[{"answer": "hello"}],
            raw_api_response=None,
            e2e_latencies=[],
            auth_retry_count=0,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["raw_qagent_response"] == {"answer": "hello"}

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_multiple_raw_responses_stored_as_list(self, _mock_parser):
        """When agent has multiple raw responses, stored as list."""
        agent = SimpleNamespace(
            raw_api_responses=[{"turn": 1}, {"turn": 2}],
            raw_api_response=None,
            e2e_latencies=[],
            auth_retry_count=0,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["raw_qagent_response"] == [{"turn": 1}, {"turn": 2}]

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_fallback_to_singular_raw_api_response(self, _mock_parser):
        """When raw_api_responses is empty, falls back to raw_api_response."""
        agent = SimpleNamespace(
            raw_api_responses=[],
            raw_api_response={"fallback": True},
            e2e_latencies=[],
            auth_retry_count=0,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["raw_qagent_response"] == {"fallback": True}

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_latencies_backfilled(self, _mock_parser):
        """When log_record lacks latencies, they are backfilled from agent."""
        agent = SimpleNamespace(
            raw_api_responses=[{"data": "x"}],
            raw_api_response=None,
            e2e_latencies=[100.0, 200.0],
            auth_retry_count=0,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["e2e_latencies_ms"] == [100.0, 200.0]
        assert record["e2e_latency_total_ms"] == 300.0

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_latencies_not_overwritten(self, _mock_parser):
        """When log_record already has latencies, agent values are skipped."""
        agent = SimpleNamespace(
            raw_api_responses=[{"data": "x"}],
            raw_api_response=None,
            e2e_latencies=[999.0],
            auth_retry_count=0,
        )
        record = {"e2e_latencies_ms": [50.0], "e2e_latency_total_ms": 50.0}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["e2e_latencies_ms"] == [50.0]

    @patch("src.adapters.q_agent_parser.QAgentResponseParser")
    def test_auth_retry_count_backfilled(self, _mock_parser):
        """When agent has auth_retry_count, it's backfilled."""
        agent = SimpleNamespace(
            raw_api_responses=[{"data": "x"}],
            raw_api_response=None,
            e2e_latencies=[],
            auth_retry_count=3,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record["auth_retry_count"] == 3

    def test_no_responses_is_noop(self):
        """When agent has no raw responses at all, record is unchanged."""
        agent = SimpleNamespace(
            raw_api_responses=[],
            raw_api_response=None,
            e2e_latencies=[],
            auth_retry_count=0,
        )
        record = {"status": "PASSED"}
        TestExecutor._enrich_log_record_from_agent(record, agent)
        assert record == {"status": "PASSED"}
