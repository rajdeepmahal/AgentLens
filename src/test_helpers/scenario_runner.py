"""
Scenario runner helpers for langwatch scenario tests.
"""

from __future__ import annotations

import json
import os
import re
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

import src.patches  # noqa: F401  — apply third-party patches before importing scenario
import scenario

from src.services.eds import EDSClient, EDSFileProcessor
from src.test_helpers.scenario_logger import append_jsonl, build_log_record
from src.test_helpers.tool_checker import ToolCheckError


# ============================================================================
# Judge System Prompt for AgentLens Evaluation
# Evaluates: Relevance & Completeness + Faithfulness (Groundedness)
# ============================================================================

JUDGE_SYSTEM_PROMPT = """
You are an expert IR professional evaluating QAgent's responses. Your role is to OBSERVE and JUDGE — never ACT.

<tools>
You have EXACTLY 2 tools. No others.
- continue_test: The agent is mid-workflow (asked a clarifying question, waiting for user input) or criteria cannot yet be fully evaluated.
- finish_test: The workflow is complete OR max turns are exhausted. Do NOT call finish_test while the agent is still waiting for a user reply.

You will see QAgent call its own tools (retrieve_contact_platform, update_contact, search_institutions, etc.). DO NOT call these — they are not yours. Calling any tool other than continue_test or finish_test will FAIL the evaluation.
</tools>

<scenario>
{scenario_description}
</scenario>

<criteria>
Evaluate EACH criterion individually. A single failing criterion means the overall verdict is FAIL.

{criteria_str}
</criteria>

<evaluation_process>
Think step by step through each criterion before reaching a verdict:

STEP 1 — RELEVANCE & COMPLETENESS
For each criterion above, determine:
- Did QAgent's response address it?
- Is the information complete or was key content missing?
Mark each criterion as ✓ (pass) or ✗ (fail) with a brief explanation.

STEP 2 — FAITHFULNESS
For every factual claim in QAgent's response, trace it to a source:
- Tool responses (visible in conversation) — PRIMARY SOURCE
- User context: {user_context}
- Conversation history (what user explicitly stated)
Mark each claim as ✓ (verified) or ✗ (inaccurate/fabricated).

STEP 3 — VERDICT
- PASS: ALL criteria met AND all claims traceable to sources.
- FAIL: ANY criterion unmet OR any claim contradicts sources or is fabricated.
If FAIL, classify as:
  FAILURE_TYPE: OBJECTIVE (wrong data, hallucination, refusal, off-topic)
  FAILURE_TYPE: SUBJECTIVE (incomplete, partial answer, debatable quality)
</evaluation_process>

<faithfulness_rules>
- Numbers: Format differences OK (144M vs 144,053,147) but the VALUE must match.
- Dates: Natural language OK (Dec 31 vs 2025-12-31) but the DATE must match.
- Precision: Do NOT round financial data (183.78 ≠ ~184).
- Fabrication: Any numerical data NOT traceable to a tool response is HALLUCINATION → FAIL.
- User context: Only flag as hallucination if QAgent states WRONG values. Do NOT penalize natural language variations or omissions.
- Uncertainty: If a claim cannot be verified, mark it as inconclusive — not hallucination.
</faithfulness_rules>

<visualizations>
QAgent delivers visualizations (charts, tables, KPI dashboards) via presentation tool calls.
These render as interactive widgets in the user's browser. You will see the tool call parameters
AND a text summary of the delivered data in the assistant's response.

CRITICAL RULES FOR EVALUATING VISUALIZATIONS:

1. DELIVERY METHOD: A presentation tool call (present_chart, present_data_table, present_kpis,
   present_commentary, present_calendar) IS the delivery. The tool call with correct parameters
   FULFILLS any "show/display/present/provide/visualize" criterion. Do NOT fail because
   you cannot see the rendered visual — the tool call IS the delivery.

2. TEXT SUMMARY: The assistant response contains a text representation of the visualization data
   with a header like "**Title** (Chart Type)" and a note like "Rendered as X visualization via
   present_chart tool call." This is the data the visualization renders. Use it to verify:
   - Chart type matches the request (pie, line, bar, etc.)
   - Data series and axis labels are present and correct
   - Number of data points matches expectations
   - Values can be traced to tool responses

3. CHART TYPE MATCHING:
   - "pie chart" → present_chart with chart.type "pie" or series[0].type "pie"
   - "line chart" → present_chart with chart.type "line"
   - "bar chart" / "horizontal bar" → present_chart with chart.type "bar"
   - "column chart" / "vertical bar" → present_chart with chart.type "column"
   - "table" → present_data_table with columns and rows
   - "KPI" / "tiles" / "dashboard" → present_kpis with metric tiles
   - "commentary" / "summary" / "analysis" → present_commentary with text content
   - "calendar" → present_calendar with events

4. DO NOT FAIL for:
   - Data shown as a text table when a chart was requested — if present_chart was called with
     correct chart type, the chart IS rendered in the browser. The text table is just a summary.
   - Missing axis labels in text — they exist in the tool call parameters.
   - Visual formatting preferences — colors, fonts, layout are browser-rendered.

5. DO FAIL for:
   - Wrong chart type (user asked for pie, agent delivered a line chart)
   - Missing data series (user asked for price AND volume, agent only provided price)
   - Wrong data (values don't match tool response data)
   - No presentation tool call at all (agent only returned text when visualization was requested)
</visualizations>

<do_not_penalize>
- Clarifying questions or presenting options to the user
- "Data unavailable" responses (when data genuinely does not exist)
- Multi-turn progress (agent working toward the answer across turns)
- Referencing user context values accurately
- UI-rendered visualizations delivered via tool calls
</do_not_penalize>

<output_format>
Structure your reasoning in finish_test as:

1. RELEVANCE & COMPLETENESS
- ✓ or ✗ [Criterion] — [explanation]
(one bullet per criterion from the list above)

2. FAITHFULNESS
- ✓ or ✗ [Claim/data point] — [source or issue]

3. VERDICT
PASS or FAIL — [one-line summary]
FAILURE_TYPE: OBJECTIVE or SUBJECTIVE (only if FAIL)
</output_format>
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
    _enrich_from_agent(log_record, scenario_def.get("agent"))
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


def _enrich_from_agent(
    log_record: Dict[str, Any],
    agent: Any,
) -> None:
    """
    Backfill data from the agent adapter that ``build_log_record`` misses.

    When the JudgeAgent forces ``finish_test``, the ``ScenarioResult.messages``
    contains only the judge's own messages (system + transcript), which don't
    carry ``_e2e_latency_ms``, tool calls, or raw API responses.  The QAgent
    adapter stores these directly, so we can recover them here.
    """
    if not agent:
        return

    # ── E2E latency ──
    adapter_latencies = getattr(agent, "e2e_latencies", [])
    if adapter_latencies and not log_record.get("e2e_latencies_ms"):
        log_record["e2e_latencies_ms"] = adapter_latencies
        log_record["e2e_latency_total_ms"] = sum(adapter_latencies)

    adapter_auth_retries = getattr(agent, "auth_retry_count", 0)
    if adapter_auth_retries and not log_record.get("auth_retry_count"):
        log_record["auth_retry_count"] = adapter_auth_retries

    # ── Raw API responses ──
    all_responses = getattr(agent, "raw_api_responses", [])
    last_raw = getattr(agent, "raw_api_response", None)
    if not all_responses and last_raw:
        all_responses = [last_raw]

    if all_responses and not log_record.get("raw_qagent_response"):
        if len(all_responses) == 1:
            log_record["raw_qagent_response"] = all_responses[0]
        else:
            log_record["raw_qagent_response"] = all_responses

    # ── Tool calls & conversation reconstruction ──
    if all_responses:
        try:
            from src.adapters.q_agent_parser import QAgentResponseParser

            all_tool_calls: List[Dict[str, Any]] = []
            all_tool_results: List[Dict[str, Any]] = []
            all_user_prompts: List[str] = []
            all_assistant_responses: List[str] = []
            all_conversation: List[Dict[str, Any]] = []

            for raw in all_responses:
                messages = QAgentResponseParser._extract_messages_from_response(raw)

                # Reconstruct conversation from raw API messages
                for msg in messages:
                    role = msg.get("role", "")
                    content = msg.get("content", "")
                    if role == "human":
                        all_user_prompts.append(content)
                        all_conversation.append({"role": "user", "content": content})
                    elif role == "ai":
                        all_assistant_responses.append(content)
                        all_conversation.append({"role": "assistant", "content": content})

                ai_message = QAgentResponseParser._find_last_ai_message(messages)
                if ai_message:
                    tool_calls, tool_responses = QAgentResponseParser._extract_tool_data(ai_message)
                    all_tool_calls.extend(tool_calls)
                    all_tool_results.extend(tool_responses)

            if all_tool_calls and not log_record.get("tool_calls"):
                log_record["tool_calls"] = all_tool_calls
            if all_tool_results and not log_record.get("tool_results"):
                log_record["tool_results"] = [
                    tr.get("content", "") for tr in all_tool_results
                ]

            # Backfill conversation when build_log_record had empty messages
            # (e.g. ToolCheckError raised before result was assigned)
            if all_conversation and not log_record.get("full_conversation"):
                # QAgent API responses don't include the user's question —
                # prepend it from the log record so the conversation viewer
                # shows the full exchange.
                user_query = log_record.get("user_query")
                if user_query and (not all_conversation or all_conversation[0].get("role") != "user"):
                    all_conversation.insert(0, {"role": "user", "content": user_query})
                    all_user_prompts.insert(0, user_query)
                log_record["full_conversation"] = all_conversation
                log_record["message_count"] = len(all_conversation)
            if all_user_prompts and not log_record.get("user_prompts"):
                log_record["user_prompts"] = all_user_prompts
            if all_assistant_responses and not log_record.get("assistant_responses"):
                log_record["assistant_responses"] = all_assistant_responses
        except Exception:
            pass  # enrichment is best-effort


async def preprocess_file_attachment(
    scenario_def: Dict[str, Any],
    *,
    eds_base_url: Optional[str] = None,
    eds_auth_token: Optional[str] = None,
) -> Optional[List[Dict[str, Any]]]:
    # Collect paths: plural key first, then singular fallback
    paths: List[str] = []
    if "file_attachments" in scenario_def:
        paths = list(scenario_def["file_attachments"])
    elif "file_attachment" in scenario_def:
        paths = [scenario_def["file_attachment"]]

    if not paths:
        return None

    all_metadata: List[Dict[str, Any]] = []
    async with EDSClient(base_url=eds_base_url, auth_token=eds_auth_token) as client:
        processor = EDSFileProcessor(client)
        for file_path in paths:
            print(f"\n📂 Processing file attachment: {file_path}")
            metadata = await processor.process_file(file_path)
            print(
                "✓ File processed. Original ID: "
                f"{metadata['originalFileS3Id']}, Parsed ID: {metadata['parsedFileS3Id']}"
            )
            all_metadata.append(metadata)

    return all_metadata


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
    
    # Build UserSimulatorAgent kwargs.
    # For multi-turn/unscripted scenarios (where UserSimulatorAgent actually drives
    # the conversation), we override the framework's default system prompt with a
    # stronger one that prevents role confusion. The default prompt is too weak and
    # causes LLMs (especially smaller models) to act as the agent instead of the user.
    # For scripted scenarios, the UserSimulatorAgent is never called (the script
    # hardcodes user messages), so we leave the default prompt untouched.
    user_simulator_kwargs = {}
    is_simulator_driven = (
        "user_goal" in scenario_def
        or scenario_def.get("unscripted", False)
    )
    if is_simulator_driven:
        scenario_description = (
            scenario_def.get("user_goal")
            or scenario_def.get("description", "")
        )
        user_simulator_kwargs["system_prompt"] = f"""<role>
You are role-playing as a HUMAN USER who is testing an AI assistant called QAgent.
After role reversal, you generate messages as "assistant" — but you are the HUMAN USER, not the AI agent.
The AI agent's messages appear as "user" role in your conversation (this is due to role reversal).
</role>

<scenario>
{scenario_description}
</scenario>

<rules>
- You are the HUMAN USER. You make requests, ask questions, and give instructions.
- NEVER act as the AI agent. NEVER say things like "I found...", "Let me search...", "I'll help you...", "Here are the results...", or "Done. Meeting scheduled...".
- NEVER present data, search results, or tool outputs. That is the agent's job, not yours.
- NEVER offer to help or list your capabilities. You are the one ASKING for help.
- When the agent uses tools or performs actions, wait for the agent to present the results to you. Then respond as a user would (e.g., "thanks", "ok use the first one", "what about X?").
- Keep messages short, casual, and human-like. Few words, lowercase, no periods, like texting or talking to chatgpt.
- Follow the scenario description to guide what you ask for, but express it naturally as a human would.
- Send ONE message and STOP. Do not continue the conversation with yourself.
</rules>"""
    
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

        # Normalize reasoning for consistent HTML rendering (on by default)
        _skip = os.getenv("NORMALIZE_REASONING", "").lower() in ("false", "0", "no")
        if result.reasoning and not _skip:
            from src.test_helpers.reasoning_normalizer import normalize_reasoning
            result.reasoning = await normalize_reasoning(
                result.reasoning,
                getattr(result, "passed_criteria", None),
                getattr(result, "failed_criteria", None),
                "success" if result.success else "failure",
            )

        log_record = build_log_record(scenario_def, result)
        _enrich_from_agent(log_record, scenario_def.get("agent"))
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
