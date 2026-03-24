"""
Tests for TestExecutor shared conversation mode.

Covers:
  1. _create_agent — creates a QAgent adapter from config
  2. _run_scenario_with_agent — runs a scenario with an existing adapter
  3. _execute_scenarios_shared — sequential execution with shared adapter
  4. _run_scenarios_pipeline routing — conversation_mode selects the right path
  5. Cancellation during shared session execution
"""
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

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
        "parallel_workers": 3,
        "conversation_mode": "isolated",
    }


@pytest.fixture
def mock_agent():
    """A mock QAgent adapter with the attributes _run_scenario_with_agent expects."""
    agent = MagicMock()
    agent.raw_api_responses = []
    agent.raw_api_response = None
    agent.e2e_latencies = []
    agent.auth_retry_count = 0
    agent.chat_id = "shared-chat-id"
    return agent


def make_scenario(testrail_id: int, name: str) -> dict:
    """Create a minimal scenario dict."""
    return {
        "name": name,
        "testrail_id": testrail_id,
        "steps": [{"user": f"Question for {name}"}],
        "max_turns": 6,
    }


# ═══════════════════════════════════════════════════════════════
# 1. _create_agent
# ═══════════════════════════════════════════════════════════════


class TestCreateAgent:
    """Given config and token, _create_agent should return a QAgent adapter."""

    def test_creates_agent_successfully(self, executor, base_config):
        """Given valid config,
        When _create_agent is called,
        Then it returns a QAgent instance.
        """
        mock_agent = MagicMock()

        with patch("src.adapters.q_agent_adapter.QAgent", return_value=mock_agent) as mock_cls, \
             patch("src.adapters.q_agent_config.QAgentConfig") as mock_config_cls:
            result = executor._create_agent(base_config, "test-token")

        assert result is mock_agent
        mock_config_cls.assert_called_once()
        mock_cls.assert_called_once()

    def test_returns_none_on_import_error(self, executor, base_config):
        """Given test framework imports fail,
        When _create_agent is called,
        Then it returns None.
        """
        with patch("src.adapters.q_agent_adapter.QAgent", side_effect=ImportError("no module")):
            result = executor._create_agent(base_config, "test-token")

        assert result is None


# ═══════════════════════════════════════════════════════════════
# 2. _run_scenario_with_agent — success and error paths
# ═══════════════════════════════════════════════════════════════


class TestRunScenarioWithAgent:
    """_run_scenario_with_agent runs a scenario using an existing QAgent adapter."""

    @pytest.mark.asyncio
    async def test_success_returns_passed(self, executor, mock_agent, base_config):
        """Given a scenario that passes,
        When _run_scenario_with_agent is called with an existing agent,
        Then it returns status='passed' and reuses the same agent.
        """
        scenario = make_scenario(100, "Shared scenario 1")

        with patch("scenario.configure"), \
             patch("src.test_helpers.scenario_loader.build_script",
                   return_value=("script", scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test",
                   new_callable=AsyncMock) as mock_run:

            async def fake_run(scenario_def, set_id, cache_key, max_turns, record_sink):
                # Verify the agent passed to run_scenario_test is our shared agent
                assert scenario_def["agent"] is mock_agent
                record_sink({"reasoning": "All criteria met", "tool_calls": []})

            mock_run.side_effect = fake_run

            result = await executor._run_scenario_with_agent(
                scenario=scenario,
                run_id="run-1",
                config=base_config,
                agent=mock_agent,
            )

        assert result["status"] == "passed"
        assert result["judge_verdict"] == "pass"
        assert result["testrail_id"] == 100

    @pytest.mark.asyncio
    async def test_assertion_error_returns_failed(self, executor, mock_agent, base_config):
        """Given the judge fails the scenario,
        When _run_scenario_with_agent is called,
        Then it returns status='failed' with failure details.
        """
        scenario = make_scenario(101, "Failing scenario")

        with patch("scenario.configure"), \
             patch("src.test_helpers.scenario_loader.build_script",
                   return_value=("script", scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test",
                   new_callable=AsyncMock) as mock_run:

            mock_run.side_effect = AssertionError(
                "Scenario failed. FAILURE_TYPE: OBJECTIVE - Wrong answer"
            )

            result = await executor._run_scenario_with_agent(
                scenario=scenario,
                run_id="run-1",
                config=base_config,
                agent=mock_agent,
            )

        assert result["status"] == "failed"
        assert result["failure_type"] == "objective"
        assert result["judge_verdict"] == "fail"

    @pytest.mark.asyncio
    async def test_generic_exception_returns_infrastructure_error(self, executor, mock_agent, base_config):
        """Given a generic exception during execution,
        When _run_scenario_with_agent is called,
        Then it returns error_type='infrastructure'.
        """
        scenario = make_scenario(102, "Crashing scenario")

        with patch("scenario.configure"), \
             patch("src.test_helpers.scenario_loader.build_script",
                   return_value=("script", scenario.copy())), \
             patch("src.test_helpers.scenario_loader.validate_scenario_def"), \
             patch("src.test_helpers.scenario_runner.run_scenario_test",
                   new_callable=AsyncMock) as mock_run:

            mock_run.side_effect = RuntimeError("Connection refused")

            result = await executor._run_scenario_with_agent(
                scenario=scenario,
                run_id="run-1",
                config=base_config,
                agent=mock_agent,
            )

        assert result["status"] == "failed"
        assert result["error_type"] == "infrastructure"
        assert result["error_message"] == "Connection refused"


# ═══════════════════════════════════════════════════════════════
# 3. _execute_scenarios_shared — sequential execution
# ═══════════════════════════════════════════════════════════════


class TestExecuteScenariosShared:
    """_execute_scenarios_shared runs all scenarios sequentially with one shared adapter."""

    @pytest.mark.asyncio
    async def test_all_scenarios_use_same_agent(self, executor, mock_agent, base_config):
        """Given 3 scenarios in shared mode,
        When _execute_scenarios_shared is called,
        Then all scenarios are executed with the same QAgent adapter instance.
        """
        scenarios = [
            make_scenario(1, "First"),
            make_scenario(2, "Second"),
            make_scenario(3, "Third"),
        ]

        agents_seen = []

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock, return_value=None), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def capture_agent(scenario, run_id, config, agent, file_metadata=None):
                agents_seen.append(agent)
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture_agent

            results = await executor._execute_scenarios_shared(
                run_id="run-shared",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        # All 3 scenarios should have received the same agent instance
        assert len(agents_seen) == 3
        assert all(a is mock_agent for a in agents_seen)
        assert len(results) == 3
        assert all(r["status"] == "passed" for r in results)

    @pytest.mark.asyncio
    async def test_scenarios_run_in_order(self, executor, mock_agent, base_config):
        """Given 3 scenarios in shared mode,
        When _execute_scenarios_shared is called,
        Then scenarios are executed in the order they appear.
        """
        scenarios = [
            make_scenario(10, "First"),
            make_scenario(20, "Second"),
            make_scenario(30, "Third"),
        ]

        execution_order = []

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock, return_value=None), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def track_order(scenario, run_id, config, agent, file_metadata=None):
                execution_order.append(scenario["testrail_id"])
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = track_order

            await executor._execute_scenarios_shared(
                run_id="run-shared",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        assert execution_order == [10, 20, 30]

    @pytest.mark.asyncio
    async def test_agent_creation_failure_fails_all_scenarios(self, executor, base_config):
        """Given _create_agent returns None (import failure),
        When _execute_scenarios_shared is called,
        Then all scenarios are marked as failed.
        """
        scenarios = [make_scenario(1, "A"), make_scenario(2, "B")]

        with patch.object(executor, "_create_agent", return_value=None):
            results = await executor._execute_scenarios_shared(
                run_id="run-fail",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        assert len(results) == 2
        assert all(r["status"] == "failed" for r in results)
        assert all(r["error_type"] == "infrastructure" for r in results)

    @pytest.mark.asyncio
    async def test_one_failure_does_not_stop_remaining(self, executor, mock_agent, base_config):
        """Given scenario 1 fails with an exception,
        When _execute_scenarios_shared is called,
        Then scenario 2 still runs (no early abort).
        """
        scenarios = [
            make_scenario(1, "Fails"),
            make_scenario(2, "Passes"),
        ]

        call_count = 0

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock, return_value=None), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def fail_then_pass(scenario, run_id, config, agent, file_metadata=None):
                nonlocal call_count
                call_count += 1
                if scenario["testrail_id"] == 1:
                    raise RuntimeError("API timeout")
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = fail_then_pass

            results = await executor._execute_scenarios_shared(
                run_id="run-mixed",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        assert call_count == 2
        assert results[0]["status"] == "failed"
        assert results[1]["status"] == "passed"

    @pytest.mark.asyncio
    async def test_single_file_attachment_preprocessed_only_once(self, executor, mock_agent, base_config):
        """Given two scenarios with file_attachment and one uploaded path,
        When _execute_scenarios_shared is called,
        Then _preprocess_attachment is called only for the first scenario
        and both scenarios have file_attachment overridden.
        """
        scenarios = [
            {**make_scenario(1, "Has file"), "file_attachment": "/yaml/path/doc.pdf"},
            {**make_scenario(2, "Also has file"), "file_attachment": "/yaml/path/doc.pdf"},
        ]

        file_metadata_values_seen = []
        scenarios_seen = []

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock,
                          return_value=[{"originalFileS3Id": "abc"}]) as mock_preprocess, \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def capture(scenario, run_id, config, agent, file_metadata=None):
                file_metadata_values_seen.append(file_metadata)
                scenarios_seen.append(dict(scenario))
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture

            await executor._execute_scenarios_shared(
                run_id="run-attach",
                scenarios=scenarios,
                config=base_config,
                uploaded_attachment_paths=["/uploads/doc.pdf"],
                token="tok",
                password="pw",
            )

        # _preprocess_attachment called only once (for the first scenario)
        assert mock_preprocess.call_count == 1
        # First scenario received file_metadata; second received None
        assert file_metadata_values_seen[0] == [{"originalFileS3Id": "abc"}]
        assert file_metadata_values_seen[1] is None
        # Both scenarios should have file_attachment overridden to the uploaded path
        assert scenarios_seen[0]["file_attachment"] == "/uploads/doc.pdf"
        assert scenarios_seen[1]["file_attachment"] == "/uploads/doc.pdf"

    @pytest.mark.asyncio
    async def test_multi_file_override_removes_singular_field(self, executor, mock_agent, base_config):
        """Given two scenarios with file_attachment and TWO uploaded paths,
        When _execute_scenarios_shared is called,
        Then file_attachment (singular) is removed and file_attachments (plural) is set
        on both scenarios, preventing stale path validation errors.
        """
        scenarios = [
            {**make_scenario(1, "Has file"), "file_attachment": "/yaml/path/doc.pdf"},
            {**make_scenario(2, "Also has file"), "file_attachment": "/yaml/path/other.pdf"},
        ]

        scenarios_seen = []

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock,
                          return_value=[{"originalFileS3Id": "abc"}, {"originalFileS3Id": "def"}]) as mock_preprocess, \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def capture(scenario, run_id, config, agent, file_metadata=None):
                scenarios_seen.append(dict(scenario))
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture

            await executor._execute_scenarios_shared(
                run_id="run-multi",
                scenarios=scenarios,
                config=base_config,
                uploaded_attachment_paths=["/uploads/nvidia.pdf", "/uploads/amazon.pdf"],
                token="tok",
                password="pw",
            )

        # Both scenarios should have singular removed and plural set
        for i, s in enumerate(scenarios_seen):
            assert "file_attachment" not in s, \
                f"Scenario {i} still has stale file_attachment — would cause validation error"
            assert s["file_attachments"] == ["/uploads/nvidia.pdf", "/uploads/amazon.pdf"]

        # EDS processing only happens once (same global files on both scenarios)
        assert mock_preprocess.call_count == 1

    @pytest.mark.asyncio
    async def test_different_per_prompt_files_each_processed(self, executor, mock_agent, base_config):
        """Given two scenarios with DIFFERENT file_attachment paths (inline per-prompt),
        When _execute_scenarios_shared is called (no uploaded_attachment_paths override),
        Then _preprocess_attachment is called once per unique file — both files get
        uploaded to EDS at their respective turns, just like a real user would.
        """
        scenarios = [
            {**make_scenario(1, "NVIDIA question"), "file_attachment": "/uploads/nvidia.pdf"},
            {**make_scenario(2, "Amazon question"), "file_attachment": "/uploads/amazon.pdf"},
        ]

        file_metadata_values_seen = []
        preprocess_call_count = 0

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock) as mock_preprocess, \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def preprocess_side_effect(scenario, config, token):
                nonlocal preprocess_call_count
                preprocess_call_count += 1
                return [{"originalFileS3Id": f"s3-{preprocess_call_count}"}]

            mock_preprocess.side_effect = preprocess_side_effect

            async def capture(scenario, run_id, config, agent, file_metadata=None):
                file_metadata_values_seen.append(file_metadata)
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture

            await executor._execute_scenarios_shared(
                run_id="run-per-prompt",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        # _preprocess_attachment called TWICE — once per unique file
        assert mock_preprocess.call_count == 2
        # Each scenario received its own file_metadata
        assert file_metadata_values_seen[0] == [{"originalFileS3Id": "s3-1"}]
        assert file_metadata_values_seen[1] == [{"originalFileS3Id": "s3-2"}]

    @pytest.mark.asyncio
    async def test_same_file_on_two_prompts_processed_once(self, executor, mock_agent, base_config):
        """Given two scenarios with the SAME file_attachment path (inline, same file),
        When _execute_scenarios_shared is called,
        Then _preprocess_attachment is called only once — the file persists in chat context.
        """
        scenarios = [
            {**make_scenario(1, "First question"), "file_attachment": "/uploads/nvidia.pdf"},
            {**make_scenario(2, "Second question"), "file_attachment": "/uploads/nvidia.pdf"},
        ]

        file_metadata_values_seen = []

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock,
                          return_value=[{"originalFileS3Id": "abc"}]) as mock_preprocess, \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def capture(scenario, run_id, config, agent, file_metadata=None):
                file_metadata_values_seen.append(file_metadata)
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture

            await executor._execute_scenarios_shared(
                run_id="run-same-file",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        # Only processed once — same file path
        assert mock_preprocess.call_count == 1
        # First scenario got metadata, second did not (file already in context)
        assert file_metadata_values_seen[0] == [{"originalFileS3Id": "abc"}]
        assert file_metadata_values_seen[1] is None

    @pytest.mark.asyncio
    async def test_three_scenarios_two_unique_files(self, executor, mock_agent, base_config):
        """Given three scenarios: file A, file B, file A again,
        When _execute_scenarios_shared is called,
        Then _preprocess_attachment is called exactly twice (once per unique file).
        """
        scenarios = [
            {**make_scenario(1, "Q about A"), "file_attachment": "/uploads/a.pdf"},
            {**make_scenario(2, "Q about B"), "file_attachment": "/uploads/b.pdf"},
            {**make_scenario(3, "Another Q about A"), "file_attachment": "/uploads/a.pdf"},
        ]

        preprocess_call_count = 0

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock) as mock_preprocess, \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def preprocess_side_effect(scenario, config, token):
                nonlocal preprocess_call_count
                preprocess_call_count += 1
                return [{"originalFileS3Id": f"s3-{preprocess_call_count}"}]

            mock_preprocess.side_effect = preprocess_side_effect

            async def capture(scenario, run_id, config, agent, file_metadata=None):
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = capture

            await executor._execute_scenarios_shared(
                run_id="run-3-scenarios",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        # Only 2 unique file paths → 2 preprocess calls
        assert mock_preprocess.call_count == 2


# ═══════════════════════════════════════════════════════════════
# 4. Cancellation during shared session
# ═══════════════════════════════════════════════════════════════


class TestSharedSessionCancellation:
    """Cancellation should skip remaining scenarios without errors."""

    @pytest.mark.asyncio
    async def test_cancelled_before_second_scenario(self, executor, mock_agent, base_config):
        """Given a run is cancelled after the first scenario completes,
        When _execute_scenarios_shared is called,
        Then the second scenario is skipped.
        """
        scenarios = [
            make_scenario(1, "Runs"),
            make_scenario(2, "Skipped"),
        ]

        with patch.object(executor, "_create_agent", return_value=mock_agent), \
             patch.object(executor, "_preprocess_attachment", new_callable=AsyncMock, return_value=None), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock), \
             patch("app.core.state.app_state.add_scenario_result", new_callable=AsyncMock), \
             patch.object(executor, "_run_scenario_with_agent", new_callable=AsyncMock) as mock_run, \
             patch.object(executor, "_reclassify_result"):

            async def run_then_cancel(scenario, run_id, config, agent, file_metadata=None):
                # Simulate cancellation after first scenario
                executor._cancelled_runs.add("run-cancel")
                return {
                    "testrail_id": scenario["testrail_id"],
                    "scenario_name": scenario["name"],
                    "status": "passed",
                    "judge_verdict": "pass",
                    "tool_calls": [],
                }

            mock_run.side_effect = run_then_cancel

            results = await executor._execute_scenarios_shared(
                run_id="run-cancel",
                scenarios=scenarios,
                config=base_config,
                token="tok",
                password="pw",
            )

        # First scenario ran but was marked skipped during post-processing (cancel detected).
        # Second scenario was skipped before execution (cancel check at loop top).
        assert len(results) == 2
        assert results[0]["status"] == "skipped", "First scenario should be skipped (cancelled during post-processing)"
        assert results[1]["status"] == "skipped", "Second scenario should be skipped (cancelled before execution)"

        # Clean up
        executor._cancelled_runs.discard("run-cancel")


# ═══════════════════════════════════════════════════════════════
# 5. Pipeline routing — conversation_mode selects the right path
# ═══════════════════════════════════════════════════════════════


class TestPipelineRouting:
    """_run_scenarios_pipeline should route to the correct execution method."""

    @pytest.mark.asyncio
    async def test_isolated_mode_calls_execute_scenarios(self, executor, base_config):
        """Given conversation_mode='isolated',
        When _run_scenarios_pipeline is called,
        Then _execute_scenarios (parallel) is used.
        """
        base_config["conversation_mode"] = "isolated"

        with patch.object(executor, "_set_shared_env_vars"), \
             patch.object(executor, "_fetch_token", new_callable=AsyncMock, return_value="token"), \
             patch.object(executor, "_make_token_refresh_fn", return_value=lambda: "tok"), \
             patch.object(executor, "_execute_scenarios", new_callable=AsyncMock, return_value=[]) as mock_parallel, \
             patch.object(executor, "_execute_scenarios_shared", new_callable=AsyncMock) as mock_shared, \
             patch.object(executor, "_generate_html_export", new_callable=AsyncMock, return_value=None), \
             patch("app.core.state.app_state.update_run", new_callable=AsyncMock), \
             patch("app.core.state.app_state.get_run", new_callable=AsyncMock, return_value=MagicMock(started_at=None)), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock):

            await executor._run_scenarios_pipeline(
                run_id="run-iso",
                scenarios=[make_scenario(1, "A")],
                total_scenarios=1,
                config=base_config,
                password="pw",
                llm_api_key="key",
            )

        mock_parallel.assert_called_once()
        mock_shared.assert_not_called()

    @pytest.mark.asyncio
    async def test_shared_mode_calls_execute_scenarios_shared(self, executor, base_config):
        """Given conversation_mode='shared',
        When _run_scenarios_pipeline is called,
        Then _execute_scenarios_shared (sequential) is used.
        """
        base_config["conversation_mode"] = "shared"

        with patch.object(executor, "_set_shared_env_vars"), \
             patch.object(executor, "_fetch_token", new_callable=AsyncMock, return_value="token"), \
             patch.object(executor, "_make_token_refresh_fn", return_value=lambda: "tok"), \
             patch.object(executor, "_execute_scenarios", new_callable=AsyncMock) as mock_parallel, \
             patch.object(executor, "_execute_scenarios_shared", new_callable=AsyncMock, return_value=[]) as mock_shared, \
             patch.object(executor, "_generate_html_export", new_callable=AsyncMock, return_value=None), \
             patch("app.core.state.app_state.update_run", new_callable=AsyncMock), \
             patch("app.core.state.app_state.get_run", new_callable=AsyncMock, return_value=MagicMock(started_at=None)), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock):

            await executor._run_scenarios_pipeline(
                run_id="run-shared",
                scenarios=[make_scenario(1, "A")],
                total_scenarios=1,
                config=base_config,
                password="pw",
                llm_api_key="key",
            )

        mock_shared.assert_called_once()
        mock_parallel.assert_not_called()

    @pytest.mark.asyncio
    async def test_default_mode_is_isolated(self, executor, base_config):
        """Given no conversation_mode in config,
        When _run_scenarios_pipeline is called,
        Then _execute_scenarios (parallel) is used by default.
        """
        base_config.pop("conversation_mode", None)

        with patch.object(executor, "_set_shared_env_vars"), \
             patch.object(executor, "_fetch_token", new_callable=AsyncMock, return_value="token"), \
             patch.object(executor, "_make_token_refresh_fn", return_value=lambda: "tok"), \
             patch.object(executor, "_execute_scenarios", new_callable=AsyncMock, return_value=[]) as mock_parallel, \
             patch.object(executor, "_execute_scenarios_shared", new_callable=AsyncMock) as mock_shared, \
             patch.object(executor, "_generate_html_export", new_callable=AsyncMock, return_value=None), \
             patch("app.core.state.app_state.update_run", new_callable=AsyncMock), \
             patch("app.core.state.app_state.get_run", new_callable=AsyncMock, return_value=MagicMock(started_at=None)), \
             patch("app.services.progress_manager.progress_manager.broadcast", new_callable=AsyncMock):

            await executor._run_scenarios_pipeline(
                run_id="run-default",
                scenarios=[make_scenario(1, "A")],
                total_scenarios=1,
                config=base_config,
                password="pw",
                llm_api_key="key",
            )

        mock_parallel.assert_called_once()
        mock_shared.assert_not_called()
