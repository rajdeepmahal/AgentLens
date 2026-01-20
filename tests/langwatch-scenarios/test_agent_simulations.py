"""
Parametrized scenario tests for Q-Agent.

This module loads scenario definitions from scenarios.yaml and runs them
using pytest parametrization. This approach reduces code duplication and
makes it easier to add new test scenarios.

TestRail IDs are automatically extracted from the scenario definitions
and included in the test node IDs for the pytest_reporter plugin.
"""
import pytest
import scenario
import yaml
from types import SimpleNamespace
from pathlib import Path
from config.settings import settings
from src.adapters.q_agent_adapter import QAgent
from src.adapters.q_agent_config import QAgentConfig
from src.services.eds import EDSClient, EDSFileProcessor
from src.test_helpers.scenario_loader import build_parametrize_args, build_script
from src.test_helpers.scenario_logger import append_jsonl, build_log_record
from src.test_helpers.tool_checker import ToolCheckError
from scenario.types import AgentInput, ScenarioResult
from scenario.cache import context_scenario


# Configure Scenario framework once
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


# Load scenario definitions from YAML
SCENARIOS_FILE = Path(__file__).parent / "scenarios.yaml"
with open(SCENARIOS_FILE, "r") as f:
    SCENARIOS = yaml.safe_load(f)


@pytest.mark.parametrize(
    "scenario_def",
    build_parametrize_args(SCENARIOS)
)
@pytest.mark.asyncio
async def test_scenario(scenario_def, shared_sync_client):
    """
    Run a parameterized scenario test.

    This test function is executed once for each scenario defined in scenarios.yaml.
    The TestRail case ID is automatically extracted from the test node ID by the
    pytest_reporter plugin.

    Args:
        scenario_def: Dictionary containing scenario configuration from YAML
        shared_sync_client: Shared httpx.Client for connection pooling
    """

    # Build the script from scenario definition
    # Note: build_script() dynamically adds the following to the script:
    #   1. User query/queries
    #   2. Agent response(s)
    #   3. Tool checkers (from scenario_def["tool_checkers"]) ← Validates correct tools were called
    #   4. Judge evaluation (from scenario_def["judge_criteria"]) ← Validates response quality
    #   5. Success marker
    
    # 1. Pre-process file attachment if present
    file_metadata = None
    if "file_attachment" in scenario_def:
        # FUTURE IMPACT: When langwatch-scenario releases native file support,
        # check if this manual EDS processing is still required or if it can be
        # integrated more cleanly with their official method.

        # Note: file_attachment is already resolved to absolute path by scenario_loader
        file_path = scenario_def["file_attachment"]
        print(f"\n📂 Processing file attachment: {file_path}")

        # Using new modular EDS architecture (EDSClient + EDSFileProcessor)
        async with EDSClient() as client:
            processor = EDSFileProcessor(client)
            metadata = await processor.process_file(file_path)
        file_metadata = [metadata]  # Scenario expects a list of files
        print(f"✓ File processed. Original ID: {metadata['originalFileS3Id']}, Parsed ID: {metadata['parsedFileS3Id']}")

    # 2. Build the script from scenario definition
    script = build_script(scenario_def, file_metadata=file_metadata)

    result = None
    intent_result = None
    logged = False
    try:
        # 3. Run the scenario
        result = await scenario.run(
            name=scenario_def["name"],
            description=scenario_def["description"],
            set_id="q-agent-e2e-scenarios", # can be used to group tests when viewing results in the Langwatch UI
            cache_key=settings.SCENARIO_CACHE_KEY,
            script=script,
            agents=[
                QAgent(config=QAgentConfig.from_settings(), client=shared_sync_client),
                scenario.UserSimulatorAgent(),
                scenario.JudgeAgent(
                    criteria=scenario_def["judge_criteria"]
                ),
            ],
            max_turns=scenario_def.get("max_turns", 2),
        )

        # Optional intent evaluation (post-run)
        intent_criteria = scenario_def.get("intent_criteria") or []
        if intent_criteria:
            intent_system_prompt = (
                "You are evaluating only whether the user's goal was achieved. "
                "Ignore sourcing, grounding, safety, or policy constraints. "
                "Do not penalize missing tool citations or lack of explicit traceability."
            )
            intent_judge = scenario.JudgeAgent(
                criteria=intent_criteria,
                system_prompt=intent_system_prompt,
            )
            max_turns = scenario_def.get("max_turns", 2)
            intent_state = SimpleNamespace(
                description=scenario_def["description"],
                current_turn=max_turns,
                config=SimpleNamespace(max_turns=max_turns),
            )
            token = context_scenario.set(SimpleNamespace(config=SimpleNamespace(cache_key=None)))
            try:
                intent_result = await intent_judge.call(
                    AgentInput(
                        thread_id="intent-judge",
                        messages=result.messages,
                        new_messages=[],
                        judgment_request=True,
                        scenario_state=intent_state,
                    )
                )
            finally:
                context_scenario.reset(token)

            if not isinstance(intent_result, ScenarioResult):
                assert False, f"Intent judge did not return a verdict: {type(intent_result).__name__}"

            if not intent_result.success:
                failed_criteria = getattr(intent_result, "failed_criteria", None)
                print(f"Intent judge reasoning: {intent_result.reasoning or 'Unknown error'}")
                assert False, (
                    f"Scenario failed intent criteria. Reasoning: {intent_result.reasoning or 'Unknown error'}\n"
                    f"Failed criteria: {failed_criteria}\n"
                )

        log_record = build_log_record(scenario_def, result, intent_result=intent_result)
        if not result.success:
            log_record["error"] = result.reasoning or "Unknown error"
        append_jsonl(log_record)
        logged = True
        # Assert judge criteria passed or failed
        if not result.success:
            failed_criteria = getattr(result, "failed_criteria", None)
            evidence = getattr(result, "evidence", None)
            print(f"Judge failed criteria: {failed_criteria}")
            assert False, (
                f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}\n"
                f"Failed criteria: {failed_criteria}\n"
                f"Evidence: {evidence}\n"
            )
        assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
    except ToolCheckError as exc:
        if not logged:
            error_message = str(exc)
            fallback_result = result or SimpleNamespace(
                success=False,
                reasoning=error_message,
                passed_criteria=None,
                failed_criteria=None,
                messages=[],
            )
            log_record = build_log_record(scenario_def, fallback_result, intent_result=intent_result)
            log_record["error"] = error_message
            log_record["tool_checker_error"] = error_message
            append_jsonl(log_record)
        raise
    except AssertionError as exc:
        if not logged:
            error_message = str(exc)
            fallback_result = result or SimpleNamespace(
                success=False,
                reasoning=error_message,
                passed_criteria=None,
                failed_criteria=None,
                messages=[],
            )
            log_record = build_log_record(scenario_def, fallback_result, intent_result=intent_result)
            log_record["error"] = error_message
            append_jsonl(log_record)
        raise
    except Exception as exc:
        if not logged:
            fallback_result = result or SimpleNamespace(
                success=False,
                reasoning=f"{type(exc).__name__}: {exc}",
                passed_criteria=None,
                failed_criteria=None,
                messages=[],
            )
            log_record = build_log_record(scenario_def, fallback_result, intent_result=intent_result)
            log_record["error"] = f"{type(exc).__name__}: {exc}"
            append_jsonl(log_record)
        raise
