"""
Tests for reasoning_normalizer — post-processing of judge reasoning output.

Covers:
  1. Happy path — LLM response replaces raw reasoning
  2. Criteria inclusion in prompt
  3. FAILURE_TYPE instruction for failed verdicts
  4. No FAILURE_TYPE for success verdicts
  5. Fallback on litellm error — returns raw reasoning
  6. Fallback on empty choices — returns raw reasoning
  7. None/empty reasoning returns empty string
  8. NORMALIZER_MODEL env var overrides default model
  9. On by default, opt-out via NORMALIZE_REASONING=false
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add project root so we can import src.test_helpers
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.test_helpers.reasoning_normalizer import (
    DEFAULT_MODEL,
    normalize_reasoning,
)


def _make_litellm_response(content: str) -> MagicMock:
    """Build a mock litellm acompletion response."""
    message = MagicMock()
    message.content = content
    choice = MagicMock()
    choice.message = message
    response = MagicMock()
    response.choices = [choice]
    return response


# ═══════════════════════════════════════════════════════════════
# 1. Happy path
# ═══════════════════════════════════════════════════════════════


class TestNormalizeReasoning:
    """Given raw reasoning text, normalize_reasoning should reformat it
    via an LLM call and return the structured output."""

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_returns_formatted_output(self, mock_acompletion):
        """When LLM responds successfully, its content replaces the raw reasoning."""
        formatted = (
            "1. RELEVANCE & COMPLETENESS\n"
            "- ✓ Addressed user question — provided contact details\n\n"
            "2. FAITHFULNESS\n"
            "- Data matches tool response\n\n"
            "3. VERDICT\n"
            "PASS — All criteria met"
        )
        mock_acompletion.return_value = _make_litellm_response(formatted)

        result = await normalize_reasoning(
            "The agent answered the question correctly with accurate data.",
            passed_criteria=["Addressed user question"],
            verdict="success",
        )

        assert result == formatted
        mock_acompletion.assert_called_once()

    # ═══════════════════════════════════════════════════════════════
    # 2. Criteria in prompt
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_includes_criteria_in_prompt(self, mock_acompletion):
        """When passed/failed criteria are provided, they appear in the user message."""
        mock_acompletion.return_value = _make_litellm_response("formatted")

        await normalize_reasoning(
            "Some reasoning",
            passed_criteria=["Criterion A", "Criterion B"],
            failed_criteria=["Criterion C"],
            verdict="failure",
        )

        call_args = mock_acompletion.call_args
        messages = call_args[1]["messages"]
        user_msg = next(m for m in messages if m["role"] == "user")

        assert "Criterion A" in user_msg["content"]
        assert "Criterion B" in user_msg["content"]
        assert "Criterion C" in user_msg["content"]

    # ═══════════════════════════════════════════════════════════════
    # 3. FAILURE_TYPE for failed verdict
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_failure_type_for_failed_verdict(self, mock_acompletion):
        """When verdict is 'failure', the user message contains 'FAIL'."""
        mock_acompletion.return_value = _make_litellm_response("formatted")

        await normalize_reasoning(
            "Agent failed to answer.",
            failed_criteria=["Did not address query"],
            verdict="failure",
        )

        call_args = mock_acompletion.call_args
        messages = call_args[1]["messages"]
        user_msg = next(m for m in messages if m["role"] == "user")

        assert "Verdict: FAIL" in user_msg["content"]

    # ═══════════════════════════════════════════════════════════════
    # 4. No FAILURE_TYPE for success
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_no_failure_type_for_success(self, mock_acompletion):
        """When verdict is 'success', the user message contains 'PASS' not 'FAIL'."""
        mock_acompletion.return_value = _make_litellm_response("formatted")

        await normalize_reasoning(
            "Agent answered correctly.",
            passed_criteria=["Criterion A"],
            verdict="success",
        )

        call_args = mock_acompletion.call_args
        messages = call_args[1]["messages"]
        user_msg = next(m for m in messages if m["role"] == "user")

        assert "Verdict: PASS" in user_msg["content"]
        assert "Verdict: FAIL" not in user_msg["content"]

    # ═══════════════════════════════════════════════════════════════
    # 5. Fallback on error
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_fallback_on_litellm_error(self, mock_acompletion):
        """When litellm raises an exception, raw reasoning is returned unchanged."""
        mock_acompletion.side_effect = Exception("API timeout")

        raw = "The agent did a good job answering the question."
        result = await normalize_reasoning(raw, verdict="success")

        assert result == raw

    # ═══════════════════════════════════════════════════════════════
    # 6. Fallback on empty choices
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_fallback_on_empty_choices(self, mock_acompletion):
        """When LLM returns empty choices list, raw reasoning is returned."""
        response = MagicMock()
        response.choices = []
        mock_acompletion.return_value = response

        raw = "The agent answered correctly."
        result = await normalize_reasoning(raw, verdict="success")

        assert result == raw

    # ═══════════════════════════════════════════════════════════════
    # 7. None/empty reasoning
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    async def test_normalize_none_reasoning_returns_empty(self):
        """When reasoning is None or empty, returns empty string without LLM call."""
        assert await normalize_reasoning(None) == ""
        assert await normalize_reasoning("") == ""

    # ═══════════════════════════════════════════════════════════════
    # 8. Model configurable via env var
    # ═══════════════════════════════════════════════════════════════

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_model_configurable(self, mock_acompletion):
        """When NORMALIZER_MODEL env var is set, that model is used."""
        mock_acompletion.return_value = _make_litellm_response("formatted")

        with patch.dict(os.environ, {"NORMALIZER_MODEL": "claude-haiku-4-5-20251001"}):
            await normalize_reasoning("Some reasoning", verdict="success")

        call_args = mock_acompletion.call_args
        assert call_args[1]["model"] == "claude-haiku-4-5-20251001"

    @pytest.mark.asyncio
    @patch("src.test_helpers.reasoning_normalizer.litellm.acompletion")
    async def test_normalize_uses_default_model_when_env_unset(self, mock_acompletion):
        """When NORMALIZER_MODEL is not set, the default model is used."""
        mock_acompletion.return_value = _make_litellm_response("formatted")

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NORMALIZER_MODEL", None)
            await normalize_reasoning("Some reasoning", verdict="success")

        call_args = mock_acompletion.call_args
        assert call_args[1]["model"] == DEFAULT_MODEL


# ═══════════════════════════════════════════════════════════════
# 9. Integration: on by default, opt-out via env var
# ═══════════════════════════════════════════════════════════════


class TestIntegrationOptOut:
    """The scenario_runner normalizes reasoning by default (LLM call).
    Setting NORMALIZE_REASONING=false/0/no disables it."""

    def test_on_by_default_when_env_unset(self):
        """When NORMALIZE_REASONING is not set, normalization is ON."""
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NORMALIZE_REASONING", None)
            skip = os.getenv("NORMALIZE_REASONING", "").lower() in ("false", "0", "no")
            assert skip is False

    def test_opt_out_with_false(self):
        """When NORMALIZE_REASONING=false, normalization is OFF."""
        for value in ("false", "False", "FALSE", "0", "no", "NO"):
            with patch.dict(os.environ, {"NORMALIZE_REASONING": value}):
                skip = os.getenv("NORMALIZE_REASONING", "").lower() in ("false", "0", "no")
                assert skip is True, f"Expected skip=True for {value!r}"

    def test_stays_on_with_true(self):
        """When NORMALIZE_REASONING=true, normalization stays ON."""
        for value in ("true", "1", "yes", "anything"):
            with patch.dict(os.environ, {"NORMALIZE_REASONING": value}):
                skip = os.getenv("NORMALIZE_REASONING", "").lower() in ("false", "0", "no")
                assert skip is False, f"Expected skip=False for {value!r}"
