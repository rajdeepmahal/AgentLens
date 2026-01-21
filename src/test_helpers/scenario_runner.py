"""
Scenario runner helpers for langwatch scenario tests.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import langwatch
import litellm
import scenario

from scenario.cache import context_scenario
from scenario.types import AgentInput, ScenarioResult

from src.services.eds import EDSClient, EDSFileProcessor
from src.test_helpers.scenario_logger import append_jsonl, build_log_record
from src.test_helpers.tool_checker import ToolCheckError


INTENT_SYSTEM_PROMPT = (
    "You are evaluating only whether the user's goal was achieved. "
    "Ignore sourcing, grounding, safety, or policy constraints. "
    "Do not penalize missing tool citations or lack of explicit traceability."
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
    intent_result = None
    logged = False
    
    # Use user_goal as system_prompt for the simulator agent if provided
    # For unscripted simulations, the UserSimulatorAgent uses system_prompt to guide behavior
    # For scripted simulations, UserSimulatorAgent will use the scenario description
    user_simulator_kwargs = {}
    if "user_goal" in scenario_def:
        user_simulator_kwargs["system_prompt"] = scenario_def["user_goal"]
    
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
                scenario.JudgeAgent(criteria=scenario_def["judge_criteria"]),
            ],
            max_turns=max_turns,
        )

        intent_result = await evaluate_intent(scenario_def, result, set_id=set_id)
        if intent_result is not None:
            if not isinstance(intent_result, ScenarioResult):
                assert False, (
                    "Intent judge did not return a verdict: "
                    f"{type(intent_result).__name__}"
                )
            if not intent_result.success:
                failed_criteria = getattr(intent_result, "failed_criteria", None)
                print(
                    "Intent judge reasoning: "
                    f"{intent_result.reasoning or 'Unknown error'}"
                )
                assert False, (
                    "Scenario failed intent criteria. Reasoning: "
                    f"{intent_result.reasoning or 'Unknown error'}\n"
                    f"Failed criteria: {failed_criteria}\n"
                )

        log_record = build_log_record(
            scenario_def, result, intent_result=intent_result
        )
        if not result.success:
            log_record["error"] = result.reasoning or "Unknown error"
            log_record["error_type"] = "judge"
            log_record["error_hint"] = (
                "Judge evaluation failed. Review the judge criteria and agent response."
            )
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
            fallback_result = result or SimpleNamespace(
                success=False,
                reasoning=error_message,
                passed_criteria=None,
                failed_criteria=None,
                messages=[],
            )
            log_record = build_log_record(
                scenario_def, fallback_result, intent_result=intent_result
            )
            log_record["error"] = error_message
            log_record["tool_checker_error"] = error_message
            
            # Determine error_type based on whether messages were exchanged
            # If no messages, likely an infrastructure issue (timeout, auth, network)
            if log_record.get("message_count", 0) == 0:
                log_record["error_type"] = "infrastructure"
                log_record["error_hint"] = (
                    "No messages exchanged - likely API timeout, authentication failure, "
                    "or network error. Check QAgent API connectivity and credentials."
                )
            else:
                log_record["error_type"] = "tool_check"
                log_record["error_hint"] = (
                    "Agent responded but did not call the expected tool. "
                    "Review the conversation to understand why."
                )
            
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
            log_record = build_log_record(
                scenario_def, fallback_result, intent_result=intent_result
            )
            log_record["error"] = error_message
            log_record["error_type"] = "judge"
            log_record["error_hint"] = (
                "Judge evaluation failed. Review the judge criteria and agent response."
            )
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
            log_record = build_log_record(
                scenario_def, fallback_result, intent_result=intent_result
            )
            log_record["error"] = f"{type(exc).__name__}: {exc}"
            log_record["error_type"] = "infrastructure"
            log_record["error_hint"] = (
                f"Unexpected error: {type(exc).__name__}. "
                "This is likely an infrastructure or framework issue."
            )
            append_jsonl(log_record)
        raise


async def evaluate_intent(
    scenario_def: Dict[str, Any],
    result: Any,
    set_id: str,
) -> Optional[ScenarioResult]:
    intent_criteria = scenario_def.get("intent_criteria") or []
    if not intent_criteria:
        return None

    intent_judge = scenario.JudgeAgent(
        criteria=intent_criteria,
        system_prompt=INTENT_SYSTEM_PROMPT,
    )
    max_turns = scenario_def.get("max_turns", 2)
    intent_state = SimpleNamespace(
        description=scenario_def["description"],
        current_turn=max_turns,
        config=SimpleNamespace(max_turns=max_turns),
    )
    token = context_scenario.set(SimpleNamespace(config=SimpleNamespace(cache_key=None)))
    try:
        async with langwatch.trace(
            name="Intent Judge",
            metadata={
                "labels": ["scenario", "intent_judge"],
                "scenario.name": scenario_def.get("name"),
                "scenario.testrail_id": str(scenario_def.get("testrail_id", "")),
                "scenario.set_id": set_id,
            },
        ) as intent_trace:
            intent_trace.autotrack_litellm_calls(litellm)
            intent_messages = _strip_system_messages(getattr(result, "messages", []))
            intent_result = await intent_judge.call(
                AgentInput(
                    thread_id="intent-judge",
                    messages=intent_messages,
                    new_messages=[],
                    judgment_request=True,
                    scenario_state=intent_state,
                )
            )
            intent_status = (
                "PASSED" if getattr(intent_result, "success", False) else "FAILED"
            )
            intent_payload = {
                "status": intent_status,
                "reasoning": getattr(intent_result, "reasoning", None),
                "passed_criteria": getattr(intent_result, "passed_criteria", None),
                "failed_criteria": getattr(intent_result, "failed_criteria", None),
            }
            intent_trace.update(
                input={
                    "type": "text",
                    "value": f"Intent criteria: {intent_criteria}",
                },
                output={
                    "type": "json",
                    "value": intent_payload,
                },
            )
    finally:
        context_scenario.reset(token)

    return intent_result


def _strip_system_messages(messages: List[Any]) -> List[Any]:
    filtered: List[Any] = []
    for msg in messages:
        role = getattr(msg, "role", None)
        if role is None and isinstance(msg, dict):
            role = msg.get("role")
        if role == "system":
            continue
        filtered.append(msg)
    return filtered
