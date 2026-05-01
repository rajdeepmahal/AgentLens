"""
Tests for the per-turn tool-call extractor.

Given:  a single raw QAgent API response (chats or conversation shape)
When:   extract_tool_call_names is called
Then:   it returns the names of update_user_memory (and any other) tools
        fired in that turn, in order, including duplicates.

The QAgentResponseParser is the source of truth for the response shapes,
so these tests build minimal-but-realistic raw payloads matching that
parser's expectations and verify the extractor surfaces the right names.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from app.services.memory_tool_calls import extract_tool_call_names


def _build_chats_response(tool_calls: list) -> dict:
    """Build a /chats-shaped response with a metadata.toolCallHistory list.

    Real shape (from src/adapters/q_agent_parser.extract_tool_calls_from_history):
      toolCallHistory is a list of entries; AI entries carry a 'toolCalls'
      array, each item having 'id' and 'function: {name, arguments}'.
    """
    if not tool_calls:
        history: list = []
    else:
        ai_entry = {
            "role": "ai",
            "toolCalls": [
                {
                    "id": f"tc_{i}",
                    "function": {"name": tc, "arguments": "{}"},
                }
                for i, tc in enumerate(tool_calls)
            ],
        }
        tool_entries = [
            {"role": "tool", "toolCallId": f"tc_{i}", "content": "ok"}
            for i in range(len(tool_calls))
        ]
        history = [ai_entry] + tool_entries

    return {
        "messages": [
            {"role": "human", "content": "user prompt"},
            {
                "role": "ai",
                "content": "agent reply",
                "metadata": {"toolCallHistory": history},
            },
        ],
    }


def test_returns_empty_for_none():
    """Given None as input, when extracting, then an empty list is returned."""
    assert extract_tool_call_names(None) == []


def test_returns_empty_for_no_tools():
    """Given a chats response with no tool calls, when extracting,
    then an empty list is returned (no false positives)."""
    raw = _build_chats_response([])
    assert extract_tool_call_names(raw) == []


def test_extracts_single_update_user_memory():
    """Given one update_user_memory call, when extracting,
    then exactly one entry is returned."""
    raw = _build_chats_response(["update_user_memory"])
    assert extract_tool_call_names(raw) == ["update_user_memory"]


def test_preserves_duplicates_for_multi_fact_save():
    """Given three update_user_memory calls in one turn, when extracting,
    then all three are returned in order — duplicates are NOT collapsed.

    This matters: the count of update_user_memory invocations in a single
    turn is the signal the judge uses for save-axis precision."""
    raw = _build_chats_response(
        ["update_user_memory", "update_user_memory", "update_user_memory"]
    )
    assert extract_tool_call_names(raw) == [
        "update_user_memory",
        "update_user_memory",
        "update_user_memory",
    ]


def test_preserves_order_with_other_tools():
    """Given a mix of tools, when extracting,
    then names are returned in their original order (not sorted/deduped)."""
    raw = _build_chats_response(
        ["financial_data", "update_user_memory", "presentation_chart"]
    )
    assert extract_tool_call_names(raw) == [
        "financial_data",
        "update_user_memory",
        "presentation_chart",
    ]


def test_returns_empty_on_malformed_response():
    """Given a structurally-broken response, when extracting,
    then [] is returned and no exception escapes — single bad turn must
    not abort the whole run."""
    # No 'messages' key, no 'metadata' — parser will degrade gracefully.
    bad = {"something_else": "garbage"}
    assert extract_tool_call_names(bad) == []


def test_returns_empty_when_no_ai_message():
    """Given a response with only a user message, when extracting,
    then [] is returned (no AI turn to inspect)."""
    raw = {"messages": [{"role": "human", "content": "hi"}]}
    assert extract_tool_call_names(raw) == []


def test_handles_conversation_endpoint_shape():
    """Given a /conversation-shaped response with inline toolCalls, when
    extracting with endpoint_mode='conversation', then names are surfaced.

    The /conversation endpoint puts toolCalls inline on assistant messages
    rather than in metadata.toolCallHistory."""
    # Mirror what extract_conversation_response would yield: assistant
    # messages carry tool_calls in OpenAI shape, and tool messages carry
    # the response. Build the response shape that parser walks.
    raw = {
        "messages": [
            {"role": "human", "content": "save these"},
            {
                "role": "ai",
                "content": "",
                "tool_calls": [
                    {
                        "id": "tc_0",
                        "type": "function",
                        "function": {
                            "name": "update_user_memory",
                            "arguments": '{"fact": "x"}',
                        },
                    },
                    {
                        "id": "tc_1",
                        "type": "function",
                        "function": {
                            "name": "update_user_memory",
                            "arguments": '{"fact": "y"}',
                        },
                    },
                ],
            },
            {"role": "tool", "tool_call_id": "tc_0", "content": "ok"},
            {"role": "tool", "tool_call_id": "tc_1", "content": "ok"},
            {"role": "ai", "content": "saved both"},
        ],
    }
    names = extract_tool_call_names(raw, endpoint_mode="conversation")
    # Conversation parser may surface tool_calls on the assistant turn.
    # We just need to verify both update_user_memory hits were captured.
    assert names.count("update_user_memory") >= 2
