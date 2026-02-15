"""
Scenario runner helpers for langwatch scenario tests.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

import litellm
import scenario

from scenario.cache import context_scenario
from scenario.types import AgentInput, ScenarioResult

from src.services.eds import EDSClient, EDSFileProcessor
from src.test_helpers.scenario_logger import append_jsonl, build_log_record
from src.test_helpers.tool_checker import ToolCheckError


# ============================================================================
# Judge System Prompt for QAgent Evaluation
# Evaluates: Relevance & Completeness + Faithfulness (Groundedness)
# ============================================================================

JUDGE_SYSTEM_PROMPT = """
**REQUIRED OUTPUT FORMAT** (you MUST use this exact structure):
When calling finish_test, your reasoning MUST follow this format:

[Opening sentence summarizing what user asked and QAgent's result]

1. **RELEVANT & COMPLETE**: [Was the user's question directly addressed? What specific information was provided or why it was unavailable?]

2. **FAITHFUL TO SOURCES**: [Trace the key claims to their sources. For data values, cite the exact tool response showing the value. Example: "The value X is traceable to the SQL query result which returned: [specific data]"]

3. **CRITERIA MET**: [For each criterion, state whether it was satisfied with a checkmark or X]
   - "[Criterion text]" - ✓ Satisfied / ✗ Not satisfied (brief reason)

4. **FAILURE CLASSIFICATION** (ONLY if passing=False):
   Write exactly one of these lines:
   - "FAILURE_TYPE: OBJECTIVE" - Use ONLY for clear, verifiable failures:
     * Wrong data (agent's numbers contradict tool outputs)
     * Hallucination (agent cited facts not in any tool response)
     * Refusal (agent declined to help without valid reason)
     * Off-topic (agent answered a different question entirely)
   - "FAILURE_TYPE: SUBJECTIVE" - Use for quality/completeness issues:
     * Incomplete reasoning or methodology
     * Unverified assumptions (reasonable but not proven)
     * Partial answer (addressed some but not all aspects)
     * Debatable quality (response could be better)

---

You are an expert IR professional evaluating QAgent's responses.

**YOUR TOOLS (ONLY THESE TWO)**:
1. continue_test - Need more turns to judge
2. finish_test - Ready for final verdict

**CRITICAL - TOOL RESTRICTION**:
You have ONLY 2 tools: continue_test, finish_test.
You will see QAgent call tools like retrieve_contact_platform, update_contact, search_institutions, create_or_update_entity_note, get_contacts_platform, etc.
DO NOT CALL THESE. They are QAgent's tools, not yours.
If you call any tool other than continue_test or finish_test, the evaluation will FAIL.
Your role: OBSERVE and JUDGE. Never ACT.

**EVALUATE**:
1. **Relevance & Completeness** - Did response address user's question and fulfill intent?
2. **Faithfulness** - Are claims consistent with available sources?

**AVAILABLE SOURCES** (for faithfulness verification):
1. **Tool responses** (visible in conversation) - PRIMARY SOURCE
2. **User context** (background info QAgent has access to): {user_context}
3. **Conversation history** (what user explicitly stated)

**How to use User Context:**
- ONLY flag as hallucination if QAgent states WRONG context values
  ✗ Bad: QAgent says "symbol: MSFT" when context shows "symbol: V"
  ✗ Bad: QAgent says "your timezone is PST" when context shows "America/New_York"
- DO NOT penalize natural language variations
  ✓ OK: QAgent says "your company" instead of "Visa Inc"
  ✓ OK: QAgent says "East Coast time" instead of "America/New_York"
- DO NOT penalize omissions
  ✓ OK: QAgent doesn't mention the organization name if not relevant

**Faithfulness Rules**:
- Numbers: Format differences OK (144M vs 144053147) but VALUE must match
- Dates: Natural language OK (Dec 31 vs 2025-12-31) but DATE must match
- Precision: Do NOT round financial data (183.78 ≠ ~184)
- Fabrication: Do NOT add details not in sources

**CRITICAL**: If QAgent provides specific numerical data (positions, dollar amounts, percentages) that is NOT traceable to a tool response, this is HALLUCINATION and should FAIL.

PASS if claims semantically equivalent to source. FAIL if value differs or fabricated.

**Scenario**: {scenario_description}

**Criteria**:
{criteria_str}

**PASS if**:
- User's question addressed
- Requested info provided (or unavailability explained)
- Claims traceable to tool responses, user context, or conversation

**FAIL if**:
- Question ignored
- Key info missing without explanation
- Claims contradict tool responses or fabricated (not in any source)

**Do NOT penalize**: Clarifying questions, options, "data unavailable", multi-turn progress, referencing user context.

**Uncertainty**: If can't verify → mark inconclusive, not hallucination. At max turns with insufficient evidence → explain why.

---

**CRITICAL REMINDER**: 
1. Your reasoning MUST use the format above (RELEVANT & COMPLETE, FAITHFUL TO SOURCES, CRITERIA MET).
2. If passing=False, you MUST include "FAILURE_TYPE: OBJECTIVE" or "FAILURE_TYPE: SUBJECTIVE" as section 4.
3. Only use continue_test or finish_test tools. Do not deviate from this structure.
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
        extra_fields: Optional extra fields to add to log record
        
    Returns:
        Log record dict ready for append_jsonl
    """
    fallback_result = _create_fallback_result(result, error_message)
    log_record = build_log_record(scenario_def, fallback_result)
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
    record_sink: Optional[Any] = None,
) -> None:
    """
    Run a scenario with logging and error capture. Raises on failure.

    Args:
        record_sink: Optional callable that receives the rich log_record dict
            before it is written to disk. Used by the webapp to capture full
            conversation data for HTML export without re-reading JSONL files.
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
    
    # Extract user context from QAgent for faithfulness verification
    agent = scenario_def["agent"]
    user_context = {}
    
    # Extract context fields if available (QAgent adapter)
    if hasattr(agent, "user_id"):
        user_context["userId"] = agent.user_id
    if hasattr(agent, "user_email"):
        user_context["userEmail"] = agent.user_email
    if hasattr(agent, "organization_id"):
        user_context["organizationId"] = agent.organization_id
    if hasattr(agent, "organization_metadata") and agent.organization_metadata:
        org_meta = agent.organization_metadata
        if "organizationName" in org_meta:
            user_context["organizationName"] = org_meta["organizationName"]
        if "q4SecurityId" in org_meta:
            user_context["securityId"] = org_meta["q4SecurityId"]
        if "symbol" in org_meta:
            user_context["symbol"] = org_meta["symbol"]
        if "exchange" in org_meta:
            user_context["exchange"] = org_meta["exchange"]
    if hasattr(agent, "user_metadata") and agent.user_metadata:
        if "timezone" in agent.user_metadata:
            user_context["timezone"] = agent.user_metadata["timezone"]
    
    # Format context as compact JSON (minimize tokens)
    user_context_str = json.dumps(user_context, separators=(',', ':'))
    
    judge_system_prompt = JUDGE_SYSTEM_PROMPT.format(
        scenario_description=scenario_def["description"],
        criteria_str=criteria_str,
        user_context=user_context_str,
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
        
        log_record = build_log_record(scenario_def, result)
        if not result.success:
            log_record["error"] = result.reasoning or "Unknown error"
            log_record["error_type"] = ErrorType.JUDGE
            log_record["error_hint"] = (
                "Judge evaluation failed. Review the judge criteria and agent response."
            )
        # Log all results (passes and failures) for HTML report generation
        if record_sink is not None:
            record_sink(log_record)
        append_jsonl(log_record)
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
            if record_sink is not None:
                record_sink(log_record)
            append_jsonl(log_record)
        raise
    except AssertionError as exc:
        if not logged:
            log_record = _build_failure_log(
                scenario_def, result, str(exc),
                error_type=ErrorType.JUDGE,
                error_hint="Judge evaluation failed. Review the judge criteria and agent response.",
            )
            if record_sink is not None:
                record_sink(log_record)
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
            if record_sink is not None:
                record_sink(log_record)
            append_jsonl(log_record)
        raise
