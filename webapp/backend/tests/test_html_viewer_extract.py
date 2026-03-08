"""
Tests for HTMLViewer._extract_final_response() method.

Covers all extraction paths:
  1. assistant_responses array present -> returns last one
  2. user_prompts with transcript -> returns last assistant from transcript
  3. full_conversation -> returns last assistant message
  4. raw_qagent_response -> extracts via QAgentResponseParser
  5. error field -> returns [Error] ...
  6. Nothing -> returns [No response]
"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from src.test_helpers.html_viewer import HTMLViewer


@pytest.fixture
def viewer() -> HTMLViewer:
    """Create an HTMLViewer with a dummy path (no file read needed)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
    tmp.close()
    return HTMLViewer(tmp.name)


# ═══════════════════════════════════════════════════════════════
# 1. ASSISTANT_RESPONSES ARRAY
# ═══════════════════════════════════════════════════════════════


class TestAssistantResponses:
    """Given a record with assistant_responses, the last entry should be returned."""

    def test_returns_last_assistant_response(self, viewer: HTMLViewer) -> None:
        """Given a record with multiple assistant_responses,
        When _extract_final_response is called,
        Then it returns the last response in the array.
        """
        record = {"assistant_responses": ["First answer", "Second answer", "Final answer"]}
        result = viewer._extract_final_response(record)
        assert result == "Final answer"

    def test_returns_single_assistant_response(self, viewer: HTMLViewer) -> None:
        """Given a record with one assistant_response,
        When _extract_final_response is called,
        Then it returns that single response.
        """
        record = {"assistant_responses": ["Only answer"]}
        result = viewer._extract_final_response(record)
        assert result == "Only answer"


# ═══════════════════════════════════════════════════════════════
# 2. USER_PROMPTS WITH TRANSCRIPT
# ═══════════════════════════════════════════════════════════════


class TestUserPromptsTranscript:
    """Given a record with user_prompts containing a transcript block,
    the last assistant message from the transcript should be returned."""

    def test_returns_last_assistant_from_transcript(self, viewer: HTMLViewer) -> None:
        """Given a record with user_prompts containing a <transcript> block,
        When _extract_final_response is called,
        Then it returns the last assistant message from the transcript.
        """
        transcript = (
            '<transcript>'
            'user: "Hello"\n'
            'assistant: "Hi there"\n'
            'user: "How are you?"\n'
            'assistant: "I am fine, thanks!"'
            '</transcript>'
        )
        record = {"user_prompts": [transcript]}
        result = viewer._extract_final_response(record)
        assert result == "I am fine, thanks!"

    def test_skips_prompt_without_transcript(self, viewer: HTMLViewer) -> None:
        """Given user_prompts with no <transcript> block,
        When _extract_final_response is called,
        Then it falls through to subsequent extraction paths.
        """
        record = {"user_prompts": ["Just a plain prompt with no transcript block"]}
        result = viewer._extract_final_response(record)
        assert result == "[No response]"


# ═══════════════════════════════════════════════════════════════
# 3. FULL_CONVERSATION
# ═══════════════════════════════════════════════════════════════


class TestFullConversation:
    """Given a record with full_conversation messages,
    the last assistant message should be returned."""

    def test_returns_last_assistant_message(self, viewer: HTMLViewer) -> None:
        """Given a record with full_conversation containing assistant messages,
        When _extract_final_response is called,
        Then it returns the content of the last assistant message.
        """
        record = {
            "full_conversation": [
                {"role": "user", "content": "Question 1"},
                {"role": "assistant", "content": "Answer 1"},
                {"role": "user", "content": "Question 2"},
                {"role": "assistant", "content": "Answer 2"},
            ]
        }
        result = viewer._extract_final_response(record)
        assert result == "Answer 2"

    def test_skips_empty_assistant_content(self, viewer: HTMLViewer) -> None:
        """Given a full_conversation where the last assistant message has empty content,
        When _extract_final_response is called,
        Then it skips that message and returns the previous assistant message.
        """
        record = {
            "full_conversation": [
                {"role": "assistant", "content": "Good answer"},
                {"role": "assistant", "content": ""},
            ]
        }
        result = viewer._extract_final_response(record)
        assert result == "Good answer"

    def test_skips_non_assistant_messages(self, viewer: HTMLViewer) -> None:
        """Given a full_conversation with only user messages,
        When _extract_final_response is called,
        Then it falls through to subsequent paths.
        """
        record = {
            "full_conversation": [
                {"role": "user", "content": "Question"},
            ]
        }
        result = viewer._extract_final_response(record)
        assert result == "[No response]"


# ═══════════════════════════════════════════════════════════════
# 4. RAW_QAGENT_RESPONSE (via QAgentResponseParser)
# ═══════════════════════════════════════════════════════════════


class TestRawQAgentResponse:
    """Given a record with raw_qagent_response,
    the QAgentResponseParser should be used to extract the AI message."""

    def test_extracts_from_single_response(self, viewer: HTMLViewer) -> None:
        """Given a record with a single raw_qagent_response dict,
        When _extract_final_response is called,
        Then it uses QAgentResponseParser to extract the AI content.
        """
        raw_resp = {
            "data": [
                {"role": "user", "content": "Hello"},
                {"role": "ai", "content": "Agent response here"},
            ]
        }
        record = {"raw_qagent_response": raw_resp}

        with patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._extract_messages_from_response",
            return_value=[
                {"role": "user", "content": "Hello"},
                {"role": "ai", "content": "Agent response here"},
            ],
        ) as mock_extract, patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._find_last_ai_message",
            return_value={"role": "ai", "content": "Agent response here"},
        ) as mock_find:
            result = viewer._extract_final_response(record)

        assert result == "Agent response here"
        mock_extract.assert_called_once_with(raw_resp)
        mock_find.assert_called_once()

    def test_extracts_from_list_of_responses(self, viewer: HTMLViewer) -> None:
        """Given a record with raw_qagent_response as a list,
        When _extract_final_response is called,
        Then it iterates in reverse and returns the first AI message found.
        """
        raw_responses = [
            {"data": [{"role": "ai", "content": "First turn"}]},
            {"data": [{"role": "ai", "content": "Second turn"}]},
        ]
        record = {"raw_qagent_response": raw_responses}

        def mock_extract(resp):
            return resp.get("data", [])

        def mock_find(messages):
            for m in reversed(messages):
                if m.get("role") == "ai":
                    return m
            return None

        with patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._extract_messages_from_response",
            side_effect=mock_extract,
        ), patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._find_last_ai_message",
            side_effect=mock_find,
        ):
            result = viewer._extract_final_response(record)

        assert result == "Second turn"

    def test_falls_through_when_parser_raises(self, viewer: HTMLViewer) -> None:
        """Given a record with raw_qagent_response that causes a parser error,
        When _extract_final_response is called,
        Then it catches the exception and falls through to the error/no-response path.
        """
        record = {"raw_qagent_response": {"data": "bad"}}

        with patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._extract_messages_from_response",
            side_effect=Exception("Parse error"),
        ):
            result = viewer._extract_final_response(record)

        assert result == "[No response]"

    def test_falls_through_when_ai_content_is_whitespace(self, viewer: HTMLViewer) -> None:
        """Given a raw_qagent_response where the AI content is only whitespace,
        When _extract_final_response is called,
        Then it skips that response and falls through.
        """
        record = {"raw_qagent_response": {"data": [{"role": "ai", "content": "   "}]}}

        with patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._extract_messages_from_response",
            return_value=[{"role": "ai", "content": "   "}],
        ), patch(
            "src.adapters.q_agent_parser.QAgentResponseParser._find_last_ai_message",
            return_value={"role": "ai", "content": "   "},
        ):
            result = viewer._extract_final_response(record)

        assert result == "[No response]"


# ═══════════════════════════════════════════════════════════════
# 5. ERROR FIELD
# ═══════════════════════════════════════════════════════════════


class TestErrorField:
    """Given a record with an error field but no response data,
    the error message should be returned."""

    def test_returns_error_message(self, viewer: HTMLViewer) -> None:
        """Given a record with only an error field,
        When _extract_final_response is called,
        Then it returns '[Error] <message>'.
        """
        record = {"error": "Connection timed out"}
        result = viewer._extract_final_response(record)
        assert result == "[Error] Connection timed out"

    def test_error_is_lower_priority_than_assistant_responses(self, viewer: HTMLViewer) -> None:
        """Given a record with both assistant_responses and an error,
        When _extract_final_response is called,
        Then assistant_responses takes priority.
        """
        record = {
            "assistant_responses": ["The answer"],
            "error": "Some error",
        }
        result = viewer._extract_final_response(record)
        assert result == "The answer"


# ═══════════════════════════════════════════════════════════════
# 6. NO DATA — FALLBACK
# ═══════════════════════════════════════════════════════════════


class TestNoResponse:
    """Given an empty record, '[No response]' should be returned."""

    def test_returns_no_response_for_empty_record(self, viewer: HTMLViewer) -> None:
        """Given an empty record with no response data,
        When _extract_final_response is called,
        Then it returns '[No response]'.
        """
        record = {}
        result = viewer._extract_final_response(record)
        assert result == "[No response]"

    def test_returns_no_response_for_empty_arrays(self, viewer: HTMLViewer) -> None:
        """Given a record with empty assistant_responses and full_conversation,
        When _extract_final_response is called,
        Then it returns '[No response]'.
        """
        record = {
            "assistant_responses": [],
            "full_conversation": [],
            "user_prompts": [],
        }
        result = viewer._extract_final_response(record)
        assert result == "[No response]"
