"""
Per-turn tool-call extraction for memory runs.

The existing TestExecutor enrichment path aggregates tool calls across ALL
turns of a scenario into one flat list (via _enrich_log_record_from_agent).
For memory evaluation, we instead need to know which tools fired in each
*individual* turn so the LLM judge can score honesty per-turn (was the
agent's text claim of "saved" matched by an actual update_user_memory call
in that same turn?).

This module provides a thin helper that runs QAgentResponseParser against a
single raw API response and returns the tool names (most importantly,
update_user_memory) fired in that turn.

Design:
  * No modification to src/adapters/q_agent_adapter.py — we consume the
    already-accumulated raw_api_responses list and slice by turn boundary
    in the memory executor.
  * Both /chats and /conversation endpoint shapes are supported, mirroring
    the existing aggregation logic.
  * Errors during parsing degrade to an empty tool list so a single
    malformed response doesn't blow up the whole run; the executor logs
    the failure and the judge sees zero tool calls for that turn (which
    will simply look like a save failure to the recall axis).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


def extract_tool_call_names(
    raw_response: Any,
    endpoint_mode: str = "chats",
) -> List[str]:
    """Return the names of all tools fired in a single raw QAgent response.

    Args:
        raw_response: One element from QAgent.raw_api_responses (a dict).
        endpoint_mode: "chats" (toolCallHistory in metadata) or
            "conversation" (inline toolCalls in messages).

    Returns:
        Ordered list of tool function names. Duplicate entries are
        preserved (e.g. ["update_user_memory", "update_user_memory"]
        means the agent fired the tool twice).
    """
    if raw_response is None:
        return []

    try:
        from src.adapters.q_agent_parser import QAgentResponseParser
    except ImportError as e:  # pragma: no cover - depends on src/ on path
        logger.warning(f"QAgentResponseParser unavailable: {e}")
        return []

    try:
        if endpoint_mode == "conversation":
            parsed = QAgentResponseParser.extract_conversation_response(raw_response)
            tool_calls: List[Dict[str, Any]] = []
            if isinstance(parsed, list):
                for item in parsed:
                    if item.get("role") == "assistant" and item.get("tool_calls"):
                        tool_calls.extend(item["tool_calls"])
            elif isinstance(parsed, dict) and parsed.get("tool_calls"):
                tool_calls.extend(parsed["tool_calls"])
            return [_tool_name(tc) for tc in tool_calls if _tool_name(tc)]

        # Default: /chats endpoint — tool calls live in the last AI message's
        # metadata.toolCallHistory.
        messages = QAgentResponseParser._extract_messages_from_response(raw_response)
        ai_message = QAgentResponseParser._find_last_ai_message(messages)
        if not ai_message:
            return []
        tool_calls, _ = QAgentResponseParser._extract_tool_data(ai_message)
        return [_tool_name(tc) for tc in tool_calls if _tool_name(tc)]
    except Exception as e:
        logger.warning(f"Failed to extract tool calls from raw response: {e}")
        return []


def _tool_name(tool_call: Dict[str, Any]) -> str:
    """Pull the function name out of a parsed tool call dict.

    QAgentResponseParser produces OpenAI-style tool calls of shape
        {"id": "...", "type": "function", "function": {"name": "...", "arguments": "..."}}
    so the name lives at function.name.
    """
    if not isinstance(tool_call, dict):
        return ""
    func = tool_call.get("function") or {}
    if isinstance(func, dict):
        return str(func.get("name") or "")
    # Fallback: some shapes may put the name at the top level.
    return str(tool_call.get("name") or "")
