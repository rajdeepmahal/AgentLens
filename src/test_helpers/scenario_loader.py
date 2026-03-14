"""
Scenario loader utilities for YAML-based scenario testing

This module provides utilities for loading, validating, and building
scenario test configurations from YAML files.
"""
import pytest
import scenario
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
import src.test_helpers.tool_checker as tool_checker
from config.paths import get_testdata_path


# ============================================================================
# Validation Helpers
# ============================================================================

def _error_prefix(scenario_def: dict, index: int, include_name: bool = True) -> str:
    """Build consistent error message prefix."""
    name = scenario_def.get("name", "UNNAMED")
    if include_name and name != "UNNAMED":
        return f"\n❌ Invalid scenario '{name}' at index {index}\n"
    return f"\n❌ Invalid scenario at index {index} in scenarios.yaml\n"


def _validate_type(
    scenario_def: dict,
    index: int,
    field: str,
    expected_type: type,
    type_name: str,
) -> None:
    """Validate field is of expected type."""
    if not isinstance(scenario_def[field], expected_type):
        raise ValueError(
            f"{_error_prefix(scenario_def, index)}"
            f"Field '{field}' must be {type_name}, got {type(scenario_def[field]).__name__}"
        )


def _validate_non_empty_string(scenario_def: dict, index: int, field: str) -> None:
    """Validate field is a non-empty string."""
    value = scenario_def.get(field)
    if not value or not str(value).strip():
        raise ValueError(
            f"{_error_prefix(scenario_def, index)}"
            f"Field '{field}' cannot be empty"
        )


def _validate_non_empty_list(
    scenario_def: dict,
    index: int,
    field: str,
    item_description: str = "item",
) -> None:
    """Validate field is a non-empty list."""
    _validate_type(scenario_def, index, field, list, "a list")
    if not scenario_def[field]:
        raise ValueError(
            f"{_error_prefix(scenario_def, index)}"
            f"Field '{field}' cannot be empty (must have at least 1 {item_description})"
        )


def _validate_positive_int(scenario_def: dict, index: int, field: str) -> None:
    """Validate field is a positive integer."""
    _validate_type(scenario_def, index, field, int, "an integer")
    if scenario_def[field] < 1:
        raise ValueError(
            f"{_error_prefix(scenario_def, index)}"
            f"Field '{field}' must be a positive integer, got {scenario_def[field]}"
        )


def _validate_file_attachment(scenario_def: dict, index: int) -> None:
    """Validate and resolve file_attachment field if present."""
    if "file_attachment" not in scenario_def:
        return

    if not isinstance(scenario_def["file_attachment"], str):
        raise ValueError(
            f"{_error_prefix(scenario_def, index, include_name=False)}"
            f"Field 'file_attachment' must be a string (path to file)"
        )

    # Get the file path from scenario
    file_path_str = scenario_def["file_attachment"]

    # If path is already absolute and exists (e.g., uploaded via webapp), skip resolution
    candidate = Path(file_path_str)
    if candidate.is_absolute() and candidate.exists():
        return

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


def _validate_file_attachments(scenario_def: dict, index: int) -> None:
    """Validate and resolve file_attachments (plural) field if present."""
    if "file_attachments" not in scenario_def:
        return

    paths = scenario_def["file_attachments"]
    if not isinstance(paths, list):
        raise ValueError(
            f"{_error_prefix(scenario_def, index, include_name=False)}"
            f"Field 'file_attachments' must be a list of file paths"
        )

    resolved = []
    for file_path_str in paths:
        if not isinstance(file_path_str, str):
            raise ValueError(
                f"{_error_prefix(scenario_def, index, include_name=False)}"
                f"Each entry in 'file_attachments' must be a string path"
            )
        candidate = Path(file_path_str)
        if candidate.is_absolute() and candidate.exists():
            resolved.append(file_path_str)
            continue

        if file_path_str.startswith("testdata/"):
            file_path_str = file_path_str.removeprefix("testdata/")

        abs_path = get_testdata_path(file_path_str)
        if not abs_path.exists():
            raise FileNotFoundError(
                f"\n❌ Scenario '{scenario_def.get('name', 'UNNAMED')}' at index {index} "
                f"references missing file: {file_path_str}\n"
                f"  Resolved to: {abs_path}\n"
            )
        resolved.append(str(abs_path))

    scenario_def["file_attachments"] = resolved


# ============================================================================
# Main Validation Function
# ============================================================================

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

    # Validate and resolve file attachment(s) if present
    _validate_file_attachment(scenario_def, index)
    _validate_file_attachments(scenario_def, index)

    # Validate testrail_id is a positive integer
    _validate_positive_int(scenario_def, index, "testrail_id")

    # Validate name is non-empty
    _validate_non_empty_string(scenario_def, index, "name")

    # Validate description is non-empty
    _validate_non_empty_string(scenario_def, index, "description")

    # Validate judge_criteria is a non-empty list
    _validate_non_empty_list(scenario_def, index, "judge_criteria", "criterion")

    # Validate has user_query, user_queries, user_goal, or is unscripted (driven by description)
    # For fully unscripted scenarios, none of these are required - the description drives the simulation
    is_unscripted = scenario_def.get("unscripted", False)
    if not is_unscripted and all(k not in scenario_def for k in ["user_query", "user_queries", "user_goal"]):
        raise ValueError(
            f"{_error_prefix(scenario_def, index)}"
            f"Must have either 'user_query', 'user_queries', 'user_goal', or 'unscripted: true' field"
        )

    # Validate user_queries if present
    if "user_queries" in scenario_def:
        _validate_non_empty_list(scenario_def, index, "user_queries", "query")

    # Validate user_query if present
    if "user_query" in scenario_def:
        _validate_non_empty_string(scenario_def, index, "user_query")

    # Validate tool_checkers is a list (can be empty)
    _validate_type(scenario_def, index, "tool_checkers", list, "a list")

    # Validate markers is a non-empty list
    _validate_non_empty_list(scenario_def, index, "markers", "marker")

    # Validate max_turns is a positive integer
    _validate_positive_int(scenario_def, index, "max_turns")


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
    Generate a unique value for faker substitution using UUID.
    
    Uses the last 8 hexadecimal characters of a UUID4 to ensure uniqueness
    across test runs, pytest-repeat iterations, and parallel execution.
    This provides ~4.3 billion unique possibilities (16^8).
    
    Returns:
        8-character hexadecimal string (e.g., 'a3f5b2c1')
    """
    import uuid
    return uuid.uuid4().hex[-8:]


def build_script(scenario_def: Dict[str, Any], file_metadata: Optional[List[Dict[str, Any]]] = None) -> tuple[List, Dict[str, Any]]:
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
        Tuple of (script steps, modified scenario_def with faker replacements)
    """
    import copy
    
    # Work on a deep copy to avoid mutating the original scenario_def
    # This ensures pytest-repeat generates new faker values for each iteration
    scenario_def = copy.deepcopy(scenario_def)
    
    script = []
    
    # Process {faker} placeholders if present
    # Generate a single faker value and replace it in all relevant fields
    faker_value = None
    
    # Check all string fields that might contain {faker}
    string_fields = ["user_query", "user_goal", "description"]
    for field in string_fields:
        if field in scenario_def and "{faker}" in scenario_def[field]:
            if faker_value is None:
                faker_value = generate_faker_value()
            scenario_def[field] = scenario_def[field].replace("{faker}", faker_value)
    
    # Handle list fields (user_queries, judge_criteria)
    list_fields = ["user_queries", "judge_criteria"]
    for field in list_fields:
        if field in scenario_def:
            if any("{faker}" in item for item in scenario_def[field]):
                if faker_value is None:
                    faker_value = generate_faker_value()
                scenario_def[field] = [
                    item.replace("{faker}", faker_value)
                    for item in scenario_def[field]
                ]
    
    # Log faker value if used (for debugging and test reproducibility)
    if faker_value:
        print(f"🔢 Generated faker value for scenario '{scenario_def.get('name', 'UNNAMED')}': {faker_value}")

    # Build file context prefix for the first message if files are attached
    # This ensures the judge sees evidence of file attachment in the conversation
    file_context_prefix = ""
    if file_metadata:
        file_names = [f.get("originalFileName", "unknown") for f in file_metadata]
        file_context_prefix = f"[File attached: {', '.join(file_names)}]\n\n"

    # Handle multi-turn conversations
    if "user_queries" in scenario_def:
        for i, query in enumerate(scenario_def["user_queries"]):
            # Attach files ONLY to the first message if provided
            # FUTURE IMPACT: When langwatch-scenario releases native file support, replace this custom dict
            # with their official file attachment method.
            if i == 0 and file_metadata:
                # Prepend file context so judge sees file was attached
                content_with_context = file_context_prefix + query
                script.append(scenario.user({
                    "role": "user",
                    "content": content_with_context,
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
            # Prepend file context so judge sees file was attached
            content_with_context = file_context_prefix + scenario_def["user_query"]
            script.append(scenario.user({
                "role": "user",
                "content": content_with_context,
                "files": file_metadata  # Custom field for our adapter
            }))
        else:
            script.append(scenario.user(scenario_def["user_query"]))
        script.append(scenario.agent())
    elif "user_goal" in scenario_def or scenario_def.get("unscripted", False):
        # For unscripted simulations, use an empty script and let UserSimulatorAgent
        # handle the conversation flow automatically based on:
        # - user_goal (if provided) as system_prompt for UserSimulatorAgent
        # - description (always) as context for the simulation
        # The UserSimulatorAgent will generate the first message and continue the
        # conversation naturally up to max_turns.
        # NOTE: For unscripted simulations, we do NOT add scenario.judge() to the script.
        # The JudgeAgent in the agents list will evaluate at the end of the conversation.
        # Adding judge() here would cut off the conversation prematurely.
        return [], scenario_def  # Empty script - UserSimulatorAgent handles everything automatically
    else:
        raise ValueError("Scenario must have either 'user_query', 'user_queries', 'user_goal', or 'unscripted: true'")

    # Add tool checkers dynamically (only for scripted scenarios)
    for tool_checker_name in scenario_def.get("tool_checkers", []):
        # Accept either full checker function names or raw tool names.
        if hasattr(tool_checker, tool_checker_name):
            checker_func = getattr(tool_checker, tool_checker_name)
        else:
            checker_func = tool_checker.make_tool_checker(tool_checker_name)
        script.append(checker_func)

    # Add judge and succeed steps (only for scripted scenarios)
    script.extend([
        scenario.judge(),
        scenario.succeed(),
    ])

    return script, scenario_def
