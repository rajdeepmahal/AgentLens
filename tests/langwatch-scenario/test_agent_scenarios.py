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
from src.adapters.q_chatbot_adapter import QAgent
import src.utils.tool_checker as tool_checker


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


def validate_scenario_def(scenario_def: dict, index: int) -> None:
    """
    Validate scenario definition has required fields.

    Raises ValueError with detailed message if validation fails.

    Args:
        scenario_def: Dictionary containing scenario configuration
        index: Zero-based index of the scenario in scenarios.yaml
    """
    # Check for required fields
    required_fields = ["name", "description", "judge_criteria"]
    missing = [f for f in required_fields if f not in scenario_def]

    if missing:
        raise ValueError(
            f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
            f"Missing required fields: {missing}\n"
            f"Scenario name: {scenario_def.get('name', 'UNNAMED')}\n"
            f"\n📋 Required fields: {required_fields}"
        )

    # Validate name is non-empty
    if not scenario_def["name"] or not scenario_def["name"].strip():
        raise ValueError(
            f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
            f"Field 'name' cannot be empty"
        )

    # Validate description is non-empty
    if not scenario_def["description"] or not scenario_def["description"].strip():
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'description' cannot be empty"
        )

    # Validate judge_criteria is a non-empty list
    if not isinstance(scenario_def["judge_criteria"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'judge_criteria' must be a list, got {type(scenario_def['judge_criteria']).__name__}"
        )

    if not scenario_def["judge_criteria"]:
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'judge_criteria' cannot be empty (must have at least 1 criterion)"
        )

    # Validate has user_query or user_queries
    if "user_query" not in scenario_def and "user_queries" not in scenario_def:
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Must have either 'user_query' or 'user_queries' field"
        )

    # If user_queries is present, validate it's a non-empty list
    if "user_queries" in scenario_def:
        if not isinstance(scenario_def["user_queries"], list):
            raise ValueError(
                f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
                f"Field 'user_queries' must be a list, got {type(scenario_def['user_queries']).__name__}"
            )
        if not scenario_def["user_queries"]:
            raise ValueError(
                f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
                f"Field 'user_queries' cannot be empty (must have at least 1 query)"
            )

    # If user_query is present, validate it's non-empty
    if "user_query" in scenario_def:
        if not scenario_def["user_query"] or not scenario_def["user_query"].strip():
            raise ValueError(
                f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
                f"Field 'user_query' cannot be empty"
            )

    # Validate tool_checkers (if present) is a list
    if "tool_checkers" in scenario_def and not isinstance(scenario_def["tool_checkers"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'tool_checkers' must be a list, got {type(scenario_def['tool_checkers']).__name__}"
        )

    # Validate markers (if present) is a list
    if "markers" in scenario_def and not isinstance(scenario_def["markers"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'markers' must be a list, got {type(scenario_def['markers']).__name__}"
        )


def build_parametrize_args():
    """
    Build parametrize arguments with markers applied.

    Returns:
        List of pytest.param objects with markers applied

    Raises:
        ValueError: If any scenario definition is invalid
    """
    params = []
    for i, scenario_def in enumerate(SCENARIOS):
        # Validate scenario definition
        validate_scenario_def(scenario_def, i)
        # Build list of marker objects
        markers = [getattr(pytest.mark, m) for m in scenario_def.get("markers", [])]

        # Create pytest.param with marks
        param = pytest.param(
            scenario_def,
            marks=markers,
            id=str(scenario_def.get("testrail_id", scenario_def["name"][:50]))
        )
        params.append(param)

    return params


def build_script(scenario_def: dict) -> list:
    """
    Build scenario script from scenario definition.

    Supports both single-turn (user_query) and multi-turn (user_queries) scenarios.

    Args:
        scenario_def: Dictionary containing scenario configuration

    Returns:
        List of scenario script steps
    """
    script = []

    # Handle multi-turn conversations
    if "user_queries" in scenario_def:
        for query in scenario_def["user_queries"]:
            script.append(scenario.user(query))
            script.append(scenario.agent())
    # Handle single-turn conversations (backward compatibility)
    elif "user_query" in scenario_def:
        script.append(scenario.user(scenario_def["user_query"]))
        script.append(scenario.agent())
    else:
        raise ValueError("Scenario must have either 'user_query' or 'user_queries'")

    # Add tool checkers dynamically
    for tool_checker_name in scenario_def.get("tool_checkers", []):
        # Get the tool checker function from the tool_checker module
        checker_func = getattr(tool_checker, tool_checker_name)
        script.append(checker_func)

    # Add judge and succeed steps
    script.extend([
        scenario.judge(),
        scenario.succeed(),
    ])

    return script


def apply_markers(scenario_def: dict):
    """
    Apply pytest markers based on scenario definition.

    Args:
        scenario_def: Dictionary containing scenario configuration with 'markers' key

    Returns:
        Pytest marker decorator
    """
    markers = scenario_def.get("markers", [])

    # Build marker chain
    marker_decorator = pytest.mark.asyncio
    for marker_name in markers:
        marker_decorator = getattr(pytest.mark, marker_name)(marker_decorator)

    return marker_decorator


@pytest.mark.parametrize(
    "scenario_def",
    build_parametrize_args()
)
@pytest.mark.asyncio
async def test_scenario(scenario_def):
    """
    Run a parameterized scenario test.

    This test function is executed once for each scenario defined in scenarios.yaml.
    The TestRail case ID is automatically extracted from the test node ID by the
    pytest_reporter plugin.

    Args:
        scenario_def: Dictionary containing scenario configuration from YAML
    """

    # Build the script from scenario definition
    script = build_script(scenario_def)

    # Run the scenario
    result = await scenario.run(
        name=scenario_def["name"],
        description=scenario_def["description"],
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=script,
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=scenario_def["judge_criteria"]
            ),
        ],
        max_turns=scenario_def.get("max_turns", 2),
    )

    # Assert success
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
