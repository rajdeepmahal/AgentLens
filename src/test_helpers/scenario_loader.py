"""
Scenario loader utilities for YAML-based scenario testing

This module provides utilities for loading, validating, and building
scenario test configurations from YAML files.
"""
import pytest
import scenario
import random
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
import src.test_helpers.tool_checker as tool_checker
from config.paths import get_testdata_path


def validate_scenario_def(scenario_def: dict, index: int) -> None:
    """
    Validate scenario definition has required fields.

    Raises ValueError with detailed message if validation fails.

    Args:
        scenario_def: Dictionary containing scenario configuration
        index: Zero-based index of the scenario in scenarios.yaml
    """
    # Check for required fields
    required_fields = ["testrail_id", "name", "description", "markers", "tool_checkers", "judge_criteria", "max_turns"]
    missing = [f for f in required_fields if f not in scenario_def]

    if missing:
        raise ValueError(
            f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
            f"Missing required fields: {missing}\n"
            f"Scenario name: {scenario_def.get('name', 'UNNAMED')}\n"
            f"\n📋 Required fields: {required_fields}\n"
            f"Note: Also requires either 'user_query', 'user_queries' or 'user_goal' (validated separately)"
        )

    # Validate and resolve file_attachment if present
    if "file_attachment" in scenario_def:
        if not isinstance(scenario_def["file_attachment"], str):
            raise ValueError(
                f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
                f"Field 'file_attachment' must be a string (path to file)"
            )

        # Get the file path from scenario
        file_path_str = scenario_def["file_attachment"]

        # Support both formats: "testdata/documents/file.pdf" and "documents/file.pdf"
        if file_path_str.startswith("testdata/"):
            file_path_str = file_path_str.removeprefix("testdata/")

        # Resolve to absolute path using centralized helper
        abs_path = get_testdata_path(file_path_str)

        # Fail at collection time if file doesn't exist
        if not abs_path.exists():
            raise FileNotFoundError(
                f"\n❌ Scenario '{scenario_def.get('name', 'UNNAMED')}' at index {index} references missing file\n"
                f"  Relative path in YAML: {scenario_def['file_attachment']}\n"
                f"  Resolved to: {abs_path}\n"
                f"  \n"
                f"  File does not exist. Please:\n"
                f"    1. Add the file to the testdata/ directory, OR\n"
                f"    2. Update the scenario to reference an existing file\n"
                f"  \n"
                f"  Expected location: {abs_path}"
            )

        # Update scenario_def with absolute path for test execution
        scenario_def["file_attachment"] = str(abs_path)

    # Validate testrail_id is a positive integer
    if not isinstance(scenario_def["testrail_id"], int):
        raise ValueError(
            f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
            f"Field 'testrail_id' must be an integer, got {type(scenario_def['testrail_id']).__name__}"
        )
    
    if scenario_def["testrail_id"] < 1:
        raise ValueError(
            f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"
            f"Field 'testrail_id' must be a positive integer, got {scenario_def['testrail_id']}"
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

    # Validate intent_criteria if provided
    if "intent_criteria" in scenario_def and not isinstance(scenario_def["intent_criteria"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'intent_criteria' must be a list, got {type(scenario_def['intent_criteria']).__name__}"
        )

    # Validate has user_query, user_queries or user_goal
    if all(k not in scenario_def for k in ["user_query", "user_queries", "user_goal"]):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Must have either 'user_query', 'user_queries' or 'user_goal' field"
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

    # Validate tool_checkers is a non-empty list
    if not isinstance(scenario_def["tool_checkers"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'tool_checkers' must be a list, got {type(scenario_def['tool_checkers']).__name__}"
        )
    
    # Note: tool_checkers can be empty if no specific tools are expected to be called

    # Validate markers is a non-empty list
    if not isinstance(scenario_def["markers"], list):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'markers' must be a list, got {type(scenario_def['markers']).__name__}"
        )
    
    if not scenario_def["markers"]:
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'markers' cannot be empty (must have at least 1 marker)"
        )
    
    # Validate max_turns is a positive integer
    if not isinstance(scenario_def["max_turns"], int):
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'max_turns' must be an integer, got {type(scenario_def['max_turns']).__name__}"
        )
    
    if scenario_def["max_turns"] < 1:
        raise ValueError(
            f"\n❌ Invalid scenario '{scenario_def['name']}' at index {index}\n"
            f"Field 'max_turns' must be at least 1, got {scenario_def['max_turns']}"
        )


def build_parametrize_args(scenarios: List[Dict[str, Any]]) -> List[pytest.param]:
    """
    Build parametrize arguments with markers applied.

    Args:
        scenarios: List of scenario definitions from YAML

    Returns:
        List of pytest.param objects with markers applied

    Raises:
        ValueError: If any scenario definition is invalid
    """
    params = []
    for i, scenario_def in enumerate(scenarios):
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


def generate_faker_value() -> str:
    """
    Generate a random value for faker substitution.
    
    Currently generates a random 6-digit number. This can be extended
    to support different faker types in the future (e.g., {faker:email},
    {faker:uuid}, etc.).
    
    Returns:
        Random 6-digit number as string
    """
    return str(random.randint(100000, 999999))


def build_script(scenario_def: Dict[str, Any], file_metadata: Optional[List[Dict[str, Any]]] = None) -> List:
    """
    Build scenario script from scenario definition.

    Supports both single-turn (user_query) and multi-turn (user_queries) scenarios.
    If file_metadata is provided, it is attached to the FIRST user message.
    
    Processes {faker} placeholders in queries, generating a consistent random value
    that is reused across all queries in the scenario.

    Args:
        scenario_def: Dictionary containing scenario configuration
        file_metadata: Optional list of file metadata objects to attach

    Returns:
        List of scenario script steps
    """
    script = []
    
    # Process {faker} placeholders if present
    faker_value = None
    if "user_query" in scenario_def and "{faker}" in scenario_def["user_query"]:
        faker_value = generate_faker_value()
        scenario_def["user_query"] = scenario_def["user_query"].replace("{faker}", faker_value)
    elif "user_queries" in scenario_def:
        # Check if any query has {faker}
        if any("{faker}" in query for query in scenario_def["user_queries"]):
            faker_value = generate_faker_value()
            scenario_def["user_queries"] = [
                query.replace("{faker}", faker_value)
                for query in scenario_def["user_queries"]
            ]
    elif "user_goal" in scenario_def and "{faker}" in scenario_def["user_goal"]:
        faker_value = generate_faker_value()
        scenario_def["user_goal"] = scenario_def["user_goal"].replace("{faker}", faker_value)
    
    # Log faker value if used (for debugging and test reproducibility)
    if faker_value:
        print(f"🔢 Generated faker value for scenario '{scenario_def.get('name', 'UNNAMED')}': {faker_value}")

    # Handle multi-turn conversations
    if "user_queries" in scenario_def:
        for i, query in enumerate(scenario_def["user_queries"]):
            # Attach files ONLY to the first message if provided
            # FUTURE IMPACT: When langwatch-scenario releases native file support, replace this custom dict
            # with their official file attachment method.
            if i == 0 and file_metadata:
                script.append(scenario.user({
                    "role": "user",
                    "content": query,
                    "files": file_metadata  # Custom field for our adapter
                }))
            else:
                script.append(scenario.user(query))
            script.append(scenario.agent())
    # Handle single-turn conversations
    elif "user_query" in scenario_def:
        # FUTURE IMPACT: When langwatch-scenario releases native file support, replace this custom dict
        # with their official file attachment method.
        if file_metadata:
            script.append(scenario.user({
                "role": "user",
                "content": scenario_def["user_query"],
                "files": file_metadata  # Custom field for our adapter
            }))
        else:
            script.append(scenario.user(scenario_def["user_query"]))
        script.append(scenario.agent())
    elif "user_goal" in scenario_def:
        # For unscripted simulations, trigger the UserSimulatorAgent to start
        # by calling scenario.user() without arguments. This tells the simulator
        # to generate the first message based on its instructions (user_goal).
        # Then use scenario.proceed() to allow the conversation to flow automatically
        # for the remaining turns until max_turns is reached.
        script.append(scenario.user())
        script.append(scenario.agent())
        # Allow the conversation to proceed automatically for multiple turns
        # The exact number will be controlled by max_turns in scenario.run()
        script.append(scenario.proceed())
    else:
        raise ValueError("Scenario must have either 'user_query', 'user_queries' or 'user_goal'")

    # Add tool checkers dynamically
    for tool_checker_name in scenario_def.get("tool_checkers", []):
        # Accept either full checker function names or raw tool names.
        if hasattr(tool_checker, tool_checker_name):
            checker_func = getattr(tool_checker, tool_checker_name)
        else:
            checker_func = tool_checker.make_tool_checker(tool_checker_name)
        script.append(checker_func)

    # Add judge and succeed steps
    script.extend([
        scenario.judge(),
        scenario.succeed(),
    ])

    return script
