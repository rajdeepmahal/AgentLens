"""
Monkey-patch for langwatch-scenario's ``reverse_roles()`` function.

Fixes the user simulator role-confusion bug where tool-call and tool-result
messages break the role-reversal logic, causing the UserSimulatorAgent to
adopt the agent's identity instead of acting as the user.

Two fixes applied:
1. Tool messages are summarized as plain text instead of being kept raw
   or silently dropped (from upstream PR #224).
2. Consecutive same-role messages (created when multiple tool calls/results
   are all summarized as ``user``) are merged into a single message to
   preserve the alternating user/assistant pattern that LLMs expect.

Upstream PR: https://github.com/langwatch/scenario/pull/224
Remove this patch once PR #224 is merged and we upgrade past that version.
"""

from __future__ import annotations

import copy
import json
import logging
from typing import Any, Optional, Sequence

from openai.types.chat import ChatCompletionMessageParam

logger = logging.getLogger(__name__)

_PATCHED = False


# ---------------------------------------------------------------------------
# Helper utilities (from PR #224)
# ---------------------------------------------------------------------------

def _safe_attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
    """Read a value from a dict or object attribute."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _stringify_value(value: Any) -> str:
    """Convert a value to a string for tool summaries."""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value)
    except (TypeError, ValueError):
        return str(value)


def _has_tool_content(message: Any) -> bool:
    """Check if a message contains tool-related content."""
    role = _safe_attr_or_key(message, "role")
    if role == "tool":
        return True
    if _safe_attr_or_key(message, "tool_calls"):
        return True
    return False


def _summarize_tool_message(message: Any) -> Optional[str]:
    """Convert a tool message into a plain-text summary.

    Handles:
    - Tool results: {"role": "tool", ...} -> [Tool result from <name>: <content>]
    - Tool calls: {"role": "assistant", "tool_calls": [...]} -> [Called tool <name> with: <args>]
    """
    role = _safe_attr_or_key(message, "role")

    if role == "tool":
        content = _safe_attr_or_key(message, "content")
        name = _safe_attr_or_key(message, "name", "unknown tool")
        return f"[Tool result from {name}: {_stringify_value(content)}]"

    tool_calls = _safe_attr_or_key(message, "tool_calls")
    if tool_calls:
        summaries = []
        for tool_call in tool_calls:
            function = _safe_attr_or_key(tool_call, "function")
            if function:
                name = _safe_attr_or_key(function, "name", "unknown tool")
                arguments = _safe_attr_or_key(function, "arguments", "{}")
                summaries.append(f"[Called tool {name} with: {arguments}]")
        return "\n".join(summaries) if summaries else None

    return None


# ---------------------------------------------------------------------------
# Patched reverse_roles (from PR #224)
# ---------------------------------------------------------------------------

def _merge_consecutive_same_role(
    messages: list[ChatCompletionMessageParam],
) -> list[ChatCompletionMessageParam]:
    """Merge consecutive messages with the same role into a single message.

    After role reversal, tool call summaries and tool result summaries all
    become ``user`` role messages.  This creates runs like:
        [user, user, user, user, user]
    which confuses the LLM about whose turn it is.

    This helper collapses consecutive same-role messages by joining their
    ``content`` fields with newlines, preserving the alternating
    user/assistant pattern that LLMs expect.
    """
    if not messages:
        return messages

    merged: list[ChatCompletionMessageParam] = []
    for msg in messages:
        role = _safe_attr_or_key(msg, "role")
        content = _safe_attr_or_key(msg, "content")

        if (
            merged
            and _safe_attr_or_key(merged[-1], "role") == role
            and role in ("user", "assistant")
            and content
        ):
            # Merge into the previous message
            prev = merged[-1]
            prev_content = _safe_attr_or_key(prev, "content") or ""
            combined = f"{prev_content}\n{content}"
            if isinstance(prev, dict):
                prev["content"] = combined  # type: ignore[typeddict-item]
            else:
                prev.content = combined  # type: ignore
        else:
            merged.append(msg)

    return merged


def _patched_reverse_roles(
    messages: Sequence[ChatCompletionMessageParam],
) -> list[ChatCompletionMessageParam]:
    """Reverse user <-> assistant roles for the user simulator agent.

    Every message is processed individually:
    1. Tool messages (role 'tool' or containing tool_calls)
       -> summarized as plain text attributed to 'user' (the agent after reversal)
    2. User messages -> become 'assistant'
    3. Assistant messages -> become 'user'
    4. System messages -> preserved unchanged

    After reversal, consecutive same-role messages are merged to maintain
    the alternating user/assistant pattern that LLMs expect.
    """
    role_map = {
        "user": "assistant",
        "assistant": "user",
    }

    reversed_messages: list[ChatCompletionMessageParam] = []
    for message in messages:
        message = copy.deepcopy(message)

        if _has_tool_content(message):
            summary = _summarize_tool_message(message)
            if summary is None:
                continue
            reversed_messages.append({"role": "user", "content": summary})
            continue

        role = _safe_attr_or_key(message, "role")
        new_role = role_map.get(role)  # type: ignore
        if not new_role:
            reversed_messages.append(message)
            continue

        # Skip bare role-only messages with no content key at all.
        has_content_key = (
            "content" in message
            if isinstance(message, dict)
            else hasattr(message, "content")
        )
        if not has_content_key:
            continue

        if isinstance(message, dict):
            message["role"] = new_role  # type: ignore[typeddict-item]
        else:
            message.role = new_role  # type: ignore

        reversed_messages.append(message)

    return _merge_consecutive_same_role(reversed_messages)


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------

def apply() -> None:
    """Monkey-patch scenario._utils.utils.reverse_roles with the fixed version."""
    global _PATCHED
    if _PATCHED:
        return

    try:
        import scenario._utils.utils as utils_module
        import scenario._utils as utils_init

        utils_module.reverse_roles = _patched_reverse_roles  # type: ignore
        utils_init.reverse_roles = _patched_reverse_roles  # type: ignore

        # Also patch the import in user_simulator_agent if already loaded
        try:
            import scenario.user_simulator_agent as usim_module
            usim_module.reverse_roles = _patched_reverse_roles  # type: ignore
        except (ImportError, AttributeError):
            pass

        _PATCHED = True
        logger.info(
            "Applied reverse_roles patch (PR #224) to langwatch-scenario"
        )
    except ImportError:
        logger.warning(
            "Could not patch langwatch-scenario: package not installed"
        )
