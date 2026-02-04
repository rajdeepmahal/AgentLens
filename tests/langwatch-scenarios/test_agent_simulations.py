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
from pathlib import Path
from config.settings import settings
from src.adapters.q_agent_adapter import QAgent
from src.adapters.q_agent_config import QAgentConfig
from src.test_helpers.scenario_loader import build_parametrize_args, build_script
from src.test_helpers.scenario_runner import (
    preprocess_file_attachment,
    run_scenario_test,
)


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
    yaml_data = yaml.safe_load(f)
    # Extract scenarios list (supports both old format (list) and new format (dict with 'scenarios' key)
    SCENARIOS = yaml_data if isinstance(yaml_data, list) else yaml_data.get("scenarios", [])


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
    file_metadata = await preprocess_file_attachment(scenario_def)

    # 2. Build the script from scenario definition
    # build_script returns (script, modified_scenario_def) where modified_scenario_def
    # has {faker} placeholders replaced with actual values
    script, modified_scenario_def = build_script(scenario_def, file_metadata=file_metadata)
    scenario_payload = {
        **modified_scenario_def,
        "script": script,
        "agent": QAgent(config=QAgentConfig.from_settings(), client=shared_sync_client),
    }
    await run_scenario_test(
        scenario_payload,
        set_id="q-agent-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        max_turns=modified_scenario_def.get("max_turns", 2),
    )
