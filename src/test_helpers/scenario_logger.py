"""
Scenario result logger for JSONL output.

Writes one JSON object per scenario run, suitable for parallel test runs.
Also writes human-readable conversation logs for debugging.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


@dataclass
class ScenarioLogConfig:
    output_dir: Path
    worker_id: str


def _get_worker_id() -> str:
    return os.getenv("PYTEST_XDIST_WORKER", "main")


def _default_output_dir() -> Path:
    return Path("logs") / "scenario-jsonl"


def _conversation_log_dir() -> Path:
    return Path("logs") / "conversations"


def build_log_config() -> ScenarioLogConfig:
    return ScenarioLogConfig(
        output_dir=_default_output_dir(),
        worker_id=_get_worker_id(),
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iter_messages(messages: Iterable[Any]) -> Iterable[Dict[str, Any]]:
    for msg in messages:
        if isinstance(msg, dict):
            yield msg
        elif hasattr(msg, "model_dump"):
            yield msg.model_dump()
        elif hasattr(msg, "__dict__"):
            yield msg.__dict__


def _extract_tool_calls(messages: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tool_calls: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        for tc in msg.get("tool_calls", []) or []:
            if isinstance(tc, dict):
                tool_calls.append(tc)
    return tool_calls


def _extract_tool_results(messages: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tool_results: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") == "tool":
            tool_results.append(msg)
    return tool_results


def _extract_text_by_role(messages: Iterable[Dict[str, Any]], role: str) -> List[str]:
    texts: List[str] = []
    for msg in messages:
        if msg.get("role") != role:
            continue
        content = msg.get("content")
        if isinstance(content, str):
            texts.append(content)
        elif content is not None:
            texts.append(str(content))
    return texts


def _extract_agent_errors(messages: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        error = msg.get("error")
        if isinstance(error, dict) and error:
            errors.append(error)
    return errors


def build_log_record(
    scenario_def: Dict[str, Any],
    result: Any,
    intent_result: Optional[Any] = None,
) -> Dict[str, Any]:
    messages = list(_iter_messages(getattr(result, "messages", []) or []))
    tool_calls = _extract_tool_calls(messages)
    tool_results = _extract_tool_results(messages)

    errors = _extract_agent_errors(messages)
    record = {
        "timestamp": _now_iso(),
        "testrail_id": str(scenario_def.get("testrail_id", "")),
        "name": scenario_def.get("name"),
        "description": scenario_def.get("description"),
        "status": "PASSED" if getattr(result, "success", False) else "FAILED",
        "reasoning": getattr(result, "reasoning", None),
        "passed_criteria": getattr(result, "passed_criteria", None),
        "failed_criteria": getattr(result, "failed_criteria", None),
        "user_prompts": _extract_text_by_role(messages, "user"),
        "assistant_responses": _extract_text_by_role(messages, "assistant"),
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "message_count": len(messages),
        "full_conversation": messages,  # Add full conversation for debugging
    }
    
    # Add intent evaluation results if present
    if intent_result is not None:
        record["intent_status"] = "PASSED" if getattr(intent_result, "success", False) else "FAILED"
        record["intent_reasoning"] = getattr(intent_result, "reasoning", None)
        record["intent_passed_criteria"] = getattr(intent_result, "passed_criteria", None)
        record["intent_failed_criteria"] = getattr(intent_result, "failed_criteria", None)
    
    if errors:
        record["q_agent_error"] = errors[0]
    return record


def _format_conversation_log(record: Dict[str, Any]) -> str:
    """Format conversation into human-readable text for debugging."""
    lines = []
    lines.append("=" * 80)
    lines.append(f"SCENARIO: {record['testrail_id']} - {record['name']}")
    lines.append(f"STATUS: {record['status']}")
    lines.append(f"TIMESTAMP: {record['timestamp']}")
    lines.append("=" * 80)
    lines.append("")
    
    if record.get("description"):
        lines.append(f"DESCRIPTION:\n{record['description']}")
        lines.append("")
    
    # Add evaluation results
    lines.append("EVALUATION RESULTS:")
    lines.append("-" * 80)
    lines.append(f"Status: {record['status']}")
    if record.get("reasoning"):
        lines.append(f"\nReasoning:\n{record['reasoning']}")
    if record.get("passed_criteria"):
        lines.append(f"\nPassed Criteria:\n{json.dumps(record['passed_criteria'], indent=2)}")
    if record.get("failed_criteria"):
        lines.append(f"\nFailed Criteria:\n{json.dumps(record['failed_criteria'], indent=2)}")
    lines.append("")
    
    # Add intent evaluation if present
    if record.get("intent_status"):
        lines.append("INTENT EVALUATION:")
        lines.append("-" * 80)
        lines.append(f"Status: {record['intent_status']}")
        if record.get("intent_reasoning"):
            lines.append(f"\nReasoning:\n{record['intent_reasoning']}")
        if record.get("intent_passed_criteria"):
            lines.append(f"\nPassed Criteria:\n{json.dumps(record['intent_passed_criteria'], indent=2)}")
        if record.get("intent_failed_criteria"):
            lines.append(f"\nFailed Criteria:\n{json.dumps(record['intent_failed_criteria'], indent=2)}")
        lines.append("")
    
    # Format full conversation
    lines.append("FULL CONVERSATION:")
    lines.append("=" * 80)
    
    messages = record.get("full_conversation", [])
    turn_number = 0
    
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        
        if role == "system":
            lines.append(f"\n[SYSTEM PROMPT]")
            lines.append("-" * 80)
            # Truncate system prompts for readability
            if len(content) > 500:
                lines.append(f"{content[:500]}...\n[TRUNCATED - {len(content)} chars total]")
            else:
                lines.append(content)
            lines.append("")
            
        elif role == "user":
            turn_number += 1
            lines.append(f"\n[TURN {turn_number} - USER]")
            lines.append("-" * 80)
            lines.append(content)
            lines.append("")
            
        elif role == "assistant":
            lines.append(f"[TURN {turn_number} - ASSISTANT]")
            lines.append("-" * 80)
            if content:
                lines.append(content)
            
            # Show tool calls if present
            tool_calls = msg.get("tool_calls", [])
            if tool_calls:
                lines.append("\nTool Calls:")
                for tc in tool_calls:
                    if isinstance(tc, dict):
                        func_name = tc.get("function", {}).get("name", "unknown")
                        func_args = tc.get("function", {}).get("arguments", "{}")
                        lines.append(f"  - {func_name}")
                        # Pretty print arguments if they're JSON
                        try:
                            args_dict = json.loads(func_args) if isinstance(func_args, str) else func_args
                            lines.append(f"    {json.dumps(args_dict, indent=6)}")
                        except:
                            lines.append(f"    {func_args}")
            
            # Show errors if present
            if msg.get("error"):
                lines.append(f"\n⚠️  ERROR: {json.dumps(msg['error'], indent=2)}")
            
            lines.append("")
            
        elif role == "tool":
            lines.append(f"[TOOL RESULT - {msg.get('name', 'unknown')}]")
            lines.append("-" * 80)
            # Truncate long tool results
            if len(content) > 1000:
                lines.append(f"{content[:1000]}...\n[TRUNCATED - {len(content)} chars total]")
            else:
                lines.append(content)
            lines.append("")
    
    lines.append("=" * 80)
    lines.append("END OF CONVERSATION")
    lines.append("=" * 80)
    
    return "\n".join(lines)


def append_jsonl(record: Dict[str, Any], config: Optional[ScenarioLogConfig] = None) -> Path:
    config = config or build_log_config()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    
    # Write JSONL record
    output_path = config.output_dir / f"scenario-results.{config.worker_id}.jsonl"
    with output_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=True) + "\n")
    
    # Write human-readable conversation log
    conv_dir = _conversation_log_dir()
    conv_dir.mkdir(parents=True, exist_ok=True)
    
    testrail_id = record.get("testrail_id", "unknown")
    status = record.get("status", "unknown")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    
    conv_filename = f"{testrail_id}_{status}_{timestamp}.log"
    conv_path = conv_dir / conv_filename
    
    with conv_path.open("w", encoding="utf-8") as f:
        f.write(_format_conversation_log(record))
    
    return output_path


def merge_worker_logs(output_dir: Optional[Path] = None) -> Optional[Path]:
    output_dir = output_dir or _default_output_dir()
    if not output_dir.exists():
        return None

    merged_path = output_dir / "scenario-results.jsonl"
    worker_files = sorted(
        p for p in output_dir.glob("scenario-results.*.jsonl") if p.name != merged_path.name
    )
    if not worker_files:
        return None

    with merged_path.open("w", encoding="utf-8") as merged:
        for path in worker_files:
            merged.write(path.read_text(encoding="utf-8"))

    for path in worker_files:
        path.unlink(missing_ok=True)

    return merged_path
