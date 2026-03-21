"""
Tests for the CoT (Chain-of-Thought) evaluation step generator service.

Given: A list of judge criteria and LLM configuration
When: generate_cot_steps is called
Then: Returns a mapping of criterion text -> evaluation sub-steps
"""
import json
import os
import sys
from unittest.mock import AsyncMock, patch, MagicMock

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.cot_generator import generate_cot_steps


# ── Fixtures ──


SAMPLE_CRITERIA = [
    "Q must provide the PE ratio",
    "Q must list at least 5 shareholders",
]

VALID_RESPONSE = json.dumps({
    "0": [
        "Check if a PE ratio value is present in the response",
        "Verify the PE ratio is a numeric value",
        "Confirm the PE ratio is sourced from tool response data",
    ],
    "1": [
        "Count the number of shareholders listed",
        "Verify at least 5 are present",
        "Check that shareholders are identified by name",
    ],
})


# ── Happy path tests ──


@pytest.mark.asyncio
async def test_generate_cot_steps_openai_success():
    """Given valid criteria and OpenAI model, when called, then returns correct mapping."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "choices": [{"message": {"content": VALID_RESPONSE}}]
    }

    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = VALID_RESPONSE
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )

    assert len(result) == 2
    assert "Q must provide the PE ratio" in result
    assert "Q must list at least 5 shareholders" in result
    assert len(result["Q must provide the PE ratio"]) == 3
    assert len(result["Q must list at least 5 shareholders"]) == 3


@pytest.mark.asyncio
async def test_generate_cot_steps_anthropic_success():
    """Given valid criteria and Anthropic model, when called, then returns correct mapping."""
    with patch("app.services.cot_generator._call_anthropic", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = VALID_RESPONSE
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-ant-test",
            llm_model="claude-haiku-4-5-20251001",
        )

    assert len(result) == 2
    assert len(result["Q must provide the PE ratio"]) == 3


# ── Edge cases ──


@pytest.mark.asyncio
async def test_generate_cot_steps_empty_criteria():
    """Given empty criteria list, when called, then returns empty dict without LLM call."""
    result = await generate_cot_steps(
        criteria=[],
        llm_api_key="sk-test",
        llm_model="gpt-4o-mini",
    )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_unknown_model():
    """Given an unknown model, when called, then returns empty dict gracefully."""
    result = await generate_cot_steps(
        criteria=SAMPLE_CRITERIA,
        llm_api_key="sk-test",
        llm_model="unknown-model-xyz",
    )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_caps_at_5_steps():
    """Given LLM returns more than 5 steps per criterion, when parsed, then caps at 5."""
    response = json.dumps({
        "0": ["Step 1", "Step 2", "Step 3", "Step 4", "Step 5", "Step 6", "Step 7"],
    })
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = response
        result = await generate_cot_steps(
            criteria=["Q must do something"],
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert len(result["Q must do something"]) == 5


@pytest.mark.asyncio
async def test_generate_cot_steps_partial_response():
    """Given LLM returns steps for only some criteria, when parsed, then maps only those."""
    response = json.dumps({
        "0": ["Step 1", "Step 2"],
        # Missing "1"
    })
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = response
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert len(result) == 1
    assert "Q must provide the PE ratio" in result
    assert "Q must list at least 5 shareholders" not in result


# ── Error handling / graceful degradation ──


@pytest.mark.asyncio
async def test_generate_cot_steps_llm_api_error():
    """Given LLM API returns an error, when called, then returns empty dict."""
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.side_effect = httpx.HTTPStatusError(
            "429 Too Many Requests",
            request=MagicMock(),
            response=MagicMock(status_code=429),
        )
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_malformed_json():
    """Given LLM returns invalid JSON, when called, then returns empty dict."""
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = "not valid json {{"
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_non_dict_response():
    """Given LLM returns a non-dict JSON value, when called, then returns empty dict."""
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = json.dumps(["not", "a", "dict"])
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_timeout():
    """Given LLM call times out, when called, then returns empty dict."""
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.side_effect = Exception("Connection timeout")
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert result == {}


@pytest.mark.asyncio
async def test_generate_cot_steps_empty_steps_list():
    """Given LLM returns empty steps for a criterion, when parsed, then skips it."""
    response = json.dumps({
        "0": [],
        "1": ["Step 1"],
    })
    with patch("app.services.cot_generator._call_openai", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = response
        result = await generate_cot_steps(
            criteria=SAMPLE_CRITERIA,
            llm_api_key="sk-test",
            llm_model="gpt-4o-mini",
        )
    assert len(result) == 1
    assert "Q must list at least 5 shareholders" in result


# ── Integration with scenario runner criteria format ──


@pytest.mark.asyncio
async def test_cot_steps_map_used_in_criteria_str():
    """Given a cot_steps_map, when building criteria_str, then sub-steps are included."""
    criteria_list = ["Q must provide the PE ratio", "Q must include a chart"]
    cot_steps_map = {
        "Q must provide the PE ratio": [
            "Check for numeric PE value",
            "Verify sourced from tool data",
        ],
    }

    # Replicate the scenario_runner criteria_str building logic
    criteria_parts = []
    for idx, criterion in enumerate(criteria_list):
        parts = [f"{idx + 1}. {criterion}"]
        steps = cot_steps_map.get(criterion, [])
        if steps:
            parts.append("   Evaluation sub-steps:")
            for step in steps:
                parts.append(f"   - {step}")
        criteria_parts.append("\n".join(parts))
    criteria_str = "\n\n".join(criteria_parts)

    assert "Evaluation sub-steps:" in criteria_str
    assert "   - Check for numeric PE value" in criteria_str
    assert "   - Verify sourced from tool data" in criteria_str
    # Second criterion has no sub-steps
    assert "Q must include a chart" in criteria_str
    assert criteria_str.count("Evaluation sub-steps:") == 1
