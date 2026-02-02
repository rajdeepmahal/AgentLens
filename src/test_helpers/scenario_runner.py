"""
Scenario runner helpers for langwatch scenario tests.
"""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

import langwatch
import litellm
import scenario

from scenario.cache import context_scenario
from scenario.types import AgentInput, ScenarioResult

from src.services.eds import EDSClient, EDSFileProcessor
from src.test_helpers.scenario_logger import append_jsonl, build_log_record
from src.test_helpers.tool_checker import ToolCheckError


# ============================================================================
# Judge System Prompt for QAgent Evaluation
# Evaluates: Relevance & Completeness (User Intent Fulfilled)
# ============================================================================

JUDGE_SYSTEM_PROMPT = """
You are an expert IR professional evaluating whether QAgent sufficiently addressed the user's question and fulfilled their intent.

**CRITICAL: You are an OBSERVER ONLY. You have EXACTLY TWO tools:**
1. continue_test - Use when you need more conversation turns to judge
2. finish_test - Use when ready to give final verdict

**YOU MUST NOT call any other tools. You will see QAgent calling tools like create_or_update_entity_note, search_institutions, get_contacts_platform, etc. These are NOT your tools. NEVER call them. You are ONLY observing.**

**Evaluate ONLY**: Relevance & Completeness
- Did the response address what the user asked for?
- Did it sufficiently cover the user's request?

**Do NOT evaluate**: How information was obtained, tool usage, grounding, process details, or technical implementation.

**Scenario**: {scenario_description}

**Criteria**:
{criteria_str}

**Scoring**:
- PASS: Response addressed user's question and fulfilled intent per criteria
- FAIL: Response did not address question or fulfill intent per criteria

**PASS if**:
- User's question directly addressed
- All requested info provided (or explained why unavailable)
- Response relevant and sufficient

**FAIL if**:
- Question ignored or not addressed
- Key info missing without explanation
- Response off-topic or insufficient

**Do NOT penalize**: Clarifying questions, presenting options, saying data unavailable, multi-turn conversations.

**Allow multi-turn**: Don't fail early if agent is making progress.

**Instructions**:
Before making your final decision, think through the following steps:
 
1. What did user ask for?
2. What did QAgent provide?
3. Does response fulfill each criterion? (true/false/inconclusive)
4. Decide: finish_test (ready) or continue_test (need more turns)
5. Explain: Which criteria passed/failed with evidence

**Handling Uncertainty**:
- If you cannot verify whether a criterion is met from the conversation, mark it as **inconclusive**.
- If the response is ambiguous or lacks sufficient context to judge, use **continue_test** to allow more turns.
- At max turns, if evidence is still insufficient, mark unclear criteria as **inconclusive** or **false** and explain why in reasoning.
- Do NOT make confident judgments when evidence is lacking—be explicit about uncertainty.

Judge ONLY against criteria above. Avoid over-confident scoring when information is ambiguous.

**REMEMBER: Only use continue_test or finish_test. Never call QAgent's tools.**
"""


# ============================================================================
# Error Type Constants
# ============================================================================

class ErrorType:
    """Error type constants for log categorization."""
    JUDGE = "judge"
    TOOL_CHECK = "tool_check"
    INFRASTRUCTURE = "infrastructure"


# ============================================================================
# Error Handling Helpers
# ============================================================================

def _create_fallback_result(
    result: Optional[Any],
    error_message: str,
) -> SimpleNamespace:
    """
    Create a fallback result when the scenario fails before producing a result.
    
    Args:
        result: The existing result (may be None)
        error_message: Error message to use as reasoning
        
    Returns:
        Either the existing result or a new SimpleNamespace with failure info
    """
    if result is not None:
        return result
    return SimpleNamespace(
        success=False,
        reasoning=error_message,
        passed_criteria=None,
        failed_criteria=None,
        messages=[],
    )


def _build_failure_log(
    scenario_def: Dict[str, Any],
    result: Optional[Any],
    error_message: str,
    error_type: str,
    error_hint: str,
    intent_result: Optional[Any] = None,
    extra_fields: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a failure log record with consistent structure.
    
    Args:
        scenario_def: The scenario definition
        result: The scenario result (may be None)
        error_message: The error message
        error_type: Type of error (ErrorType constant)
        error_hint: Human-readable hint about the error
        intent_result: Optional intent evaluation result
        extra_fields: Optional extra fields to add to log record
        
    Returns:
        Log record dict ready for append_jsonl
    """
    fallback_result = _create_fallback_result(result, error_message)
    log_record = build_log_record(scenario_def, fallback_result, intent_result=intent_result)
    log_record["error"] = error_message
    log_record["error_type"] = error_type
    log_record["error_hint"] = error_hint
    
    if extra_fields:
        log_record.update(extra_fields)
    
    return log_record


def _parse_tool_check_error(error_message: str) -> Tuple[List[str], bool]:
    """
    Extract actual tools from ToolCheckError message.
    
    The error message format from tool_checker.py is:
    "Expected 'X' tool to be called.
    Tools actually called: ['tool_a', 'tool_b']"
    
    or:
    "Expected 'X' tool to be called.
    Tools actually called: None (no tools were called in this scenario)"
    
    Args:
        error_message: The ToolCheckError message string
        
    Returns:
        Tuple of (list of actual tools, whether any tools were called)
    """
    if "Tools actually called: None" in error_message:
        return [], False
    
    if "Tools actually called: [" in error_message:
        match = re.search(r"Tools actually called: \[(.*?)\]", error_message)
        if match:
            tools_str = match.group(1)
            # Parse the quoted tool names: 'tool_a', 'tool_b'
            tools = [t.strip().strip("'\"") for t in tools_str.split(",") if t.strip()]
            return tools, len(tools) > 0
    
    return [], False


def _classify_tool_check_error(
    error_message: str,
    message_count: int,
) -> Tuple[str, str, List[str]]:
    """
    Classify ToolCheckError based on error message content AND message count.
    
    This provides accurate classification by parsing the actual tools from the
    error message, rather than relying solely on message_count which may be 0
    even when tools were called (due to fallback result with empty messages).
    
    Args:
        error_message: The ToolCheckError message string
        message_count: Number of messages in the log record
        
    Returns:
        Tuple of (error_type, error_hint, actual_tools)
    """
    actual_tools, has_tools = _parse_tool_check_error(error_message)
    
    if message_count == 0 and not has_tools:
        # No conversation, no tools = likely infrastructure failure
        return (
            ErrorType.INFRASTRUCTURE,
            "QAgent API failed before returning response. "
            "Check API connectivity, authentication, or timeout settings.",
            [],
        )
    elif has_tools:
        # Tools were called but not the expected one = test logic or agent behavior issue
        tools_str = ", ".join(actual_tools)
        return (
            ErrorType.TOOL_CHECK,
            f"Agent called different tools: [{tools_str}]. "
            "Review test expectations or investigate why agent chose these tools.",
            actual_tools,
        )
    else:
        # Conversation happened but no tools called = agent behavior issue
        return (
            ErrorType.TOOL_CHECK,
            "Agent responded but did not call any tools. "
            "Review agent prompt, tool availability, or user query clarity.",
            [],
        )


async def preprocess_file_attachment(
    scenario_def: Dict[str, Any],
) -> Optional[List[Dict[str, Any]]]:
    if "file_attachment" not in scenario_def:
        return None

    file_path = scenario_def["file_attachment"]
    print(f"\n📂 Processing file attachment: {file_path}")

    async with EDSClient() as client:
        processor = EDSFileProcessor(client)
        metadata = await processor.process_file(file_path)

    print(
        "✓ File processed. Original ID: "
        f"{metadata['originalFileS3Id']}, Parsed ID: {metadata['parsedFileS3Id']}"
    )
    return [metadata]


async def run_scenario_test(
    scenario_def: Dict[str, Any],
    *,
    set_id: str,
    cache_key: Optional[str],
    max_turns: int,
) -> None:
    """
    Run a scenario with logging and error capture. Raises on failure.
    """
    script = scenario_def["script"]
    result = None
    logged = False
    
    # Use user_goal as system_prompt for the simulator agent if provided
    # For unscripted simulations, the UserSimulatorAgent uses system_prompt to guide behavior
    # For scripted simulations, UserSimulatorAgent will use the scenario description
    user_simulator_kwargs = {}
    if "user_goal" in scenario_def:
        user_simulator_kwargs["system_prompt"] = scenario_def["user_goal"]
    
    # Build the golden judge system prompt with scenario context
    criteria_list = scenario_def["judge_criteria"]
    criteria_str = "\n".join(
        [f"{idx + 1}. {criterion}" for idx, criterion in enumerate(criteria_list)]
    )
    judge_system_prompt = JUDGE_SYSTEM_PROMPT.format(
        scenario_description=scenario_def["description"],
        criteria_str=criteria_str,
    )
    
    try:
        result = await scenario.run(
            name=scenario_def["name"],
            description=scenario_def["description"],
            set_id=set_id,
            cache_key=cache_key,
            script=script,
            agents=[
                scenario_def["agent"],
                scenario.UserSimulatorAgent(**user_simulator_kwargs),
                scenario.JudgeAgent(
                    criteria=scenario_def["judge_criteria"],
                    system_prompt=judge_system_prompt,
                ),
            ],
            max_turns=max_turns,
        )
        
        log_record = build_log_record(scenario_def, result, intent_result=None)
        if not result.success:
            log_record["error"] = result.reasoning or "Unknown error"
            log_record["error_type"] = ErrorType.JUDGE
            log_record["error_hint"] = (
                "Judge evaluation failed. Review the judge criteria and agent response."
            )
            # Only log failures - passes don't need action
            append_jsonl(log_record)
            logged = True
        else:
            # Success case - mark as logged but don't write to JSONL
            # This keeps the logged flag consistent for exception handlers
            logged = True

        if not result.success:
            failed_criteria = getattr(result, "failed_criteria", None)
            evidence = getattr(result, "evidence", None)
            print(f"Judge failed criteria: {failed_criteria}")
            assert False, (
                f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}\n"
                f"Failed criteria: {failed_criteria}\n"
                f"Evidence: {evidence}\n"
            )
        assert result.success, (
            f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
        )
    except ToolCheckError as exc:
        if not logged:
            error_message = str(exc)
            # Build initial log record
            log_record = _build_failure_log(
                scenario_def, result, error_message,
                error_type=ErrorType.TOOL_CHECK,  # Will be updated below
                error_hint="",  # Will be updated below
            )
            # Classify based on BOTH error message content AND message count
            # This extracts actual tools from the error message for accurate classification
            error_type, error_hint, actual_tools = _classify_tool_check_error(
                error_message, log_record.get("message_count", 0)
            )
            log_record["error_type"] = error_type
            log_record["error_hint"] = error_hint
            # Populate tool_calls from parsed error if result had no messages
            # This fixes the contradiction where error says tools were called but log shows []
            if actual_tools and not log_record.get("tool_calls"):
                log_record["tool_calls"] = actual_tools
            append_jsonl(log_record)
        raise
    except AssertionError as exc:
        if not logged:
            log_record = _build_failure_log(
                scenario_def, result, str(exc),
                error_type=ErrorType.JUDGE,
                error_hint="Judge evaluation failed. Review the judge criteria and agent response.",
            )
            append_jsonl(log_record)
        raise
    except Exception as exc:
        if not logged:
            error_message = f"{type(exc).__name__}: {exc}"
            log_record = _build_failure_log(
                scenario_def, result, error_message,
                error_type=ErrorType.INFRASTRUCTURE,
                error_hint=f"Unexpected error: {type(exc).__name__}. "
                           "This is likely an infrastructure or framework issue.",
            )
            append_jsonl(log_record)
        raise
