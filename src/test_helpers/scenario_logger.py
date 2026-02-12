"""
Scenario result logger for JSONL output.

Writes one JSON object per scenario run, suitable for parallel test runs.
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
) -> Dict[str, Any]:
    messages = list(_iter_messages(getattr(result, "messages", []) or []))
    tool_calls = _extract_tool_calls(messages)
    tool_results = _extract_tool_results(messages)

    # Extract raw QAgent API response if available and clean it from messages
    raw_qagent_response = None
    cleaned_messages = []
    for msg in messages:
        if isinstance(msg, dict):
            # Extract raw response if present
            if "_raw_qagent_response" in msg:
                raw_qagent_response = msg["_raw_qagent_response"]
            # Create cleaned copy without the raw response field
            cleaned_msg = {k: v for k, v in msg.items() if k != "_raw_qagent_response"}
            cleaned_messages.append(cleaned_msg)
        else:
            cleaned_messages.append(msg)

    errors = _extract_agent_errors(messages)
    # Clean prompt for display: use scenario definition so PROMPT column shows the actual user query,
    # not the raw first "user" message (which may be a full transcript from the framework).
    user_query_display = scenario_def.get("user_query")
    if user_query_display is None and scenario_def.get("user_queries"):
        user_queries = scenario_def["user_queries"]
        user_query_display = user_queries[0] if user_queries else None

    record = {
        "timestamp": _now_iso(),
        "testrail_id": str(scenario_def.get("testrail_id", "")),
        "name": scenario_def.get("name"),
        "description": scenario_def.get("description"),
        "user_query": user_query_display,
        "status": "PASSED" if getattr(result, "success", False) else "FAILED",
        "reasoning": getattr(result, "reasoning", None),
        "passed_criteria": getattr(result, "passed_criteria", None),
        "failed_criteria": getattr(result, "failed_criteria", None),
        "user_prompts": _extract_text_by_role(messages, "user"),
        "assistant_responses": _extract_text_by_role(messages, "assistant"),
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "message_count": len(cleaned_messages),
        "full_conversation": cleaned_messages,  # Use cleaned messages (no _raw_qagent_response nested)
    }
    
    # Add raw QAgent response at top level if captured
    if raw_qagent_response:
        record["raw_qagent_response"] = raw_qagent_response
    
    if errors:
        record["q_agent_error"] = errors[0]
    return record


def append_jsonl(record: Dict[str, Any], config: Optional[ScenarioLogConfig] = None) -> Path:
    """
    Append a scenario result record to the JSONL log file.
    
    Args:
        record: The scenario result record to append
        config: Optional log configuration (defaults to standard config)
        
    Returns:
        Path to the JSONL file
    """
    config = config or build_log_config()
    config.output_dir.mkdir(parents=True, exist_ok=True)
    
    output_path = config.output_dir / f"scenario-results.{config.worker_id}.jsonl"
    with output_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=True) + "\n")
    
    return output_path


def merge_worker_logs(
    output_dir: Optional[Path] = None,
    generate_html: bool = True,
) -> Optional[Path]:
    """
    Merge worker JSONL logs into a single file and optionally generate HTML viewer.
    
    Args:
        output_dir: Directory containing worker log files (defaults to logs/scenario-jsonl)
        generate_html: Whether to generate HTML viewer after merging (default: True)
        
    Returns:
        Path to the merged JSONL file, or None if no worker files found
    """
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

    # Generate HTML viewer from merged JSONL
    if generate_html:
        from src.test_helpers.html_viewer import generate_html_viewer
        generate_html_viewer(merged_path)

    return merged_path
