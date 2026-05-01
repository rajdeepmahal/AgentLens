"""
Tests for the memory_evaluator (LLM judge).

Given:  a completed memory run (plan + per-turn observations + final memory)
When:   evaluate_memory_run is called
Then:   the LLM is invoked exactly once, the response is coerced into a
        valid MemoryRunVerdict, and malformed responses degrade gracefully
        rather than crashing the run.

The actual LLM call is mocked at the _call_openai / _call_anthropic level
so tests never hit the network.
"""
from __future__ import annotations

import json
import os
import sys
from unittest.mock import AsyncMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from app.schemas.memory_plans import (
    MemoryAxisScore,
    MemoryPlanDef,
    MemoryPromptDef,
    MemoryRunVerdict,
    MemoryStoreItem,
    MemoryTurnRecord,
)
from app.services.memory_evaluator import (
    _build_system_prompt,
    _build_user_prompt,
    _coerce_to_verdict_dict,
    _verdict_dict_to_model,
    evaluate_memory_run,
)


# ── Fixtures ────────────────────────────────────────────────


def _tiny_plan() -> MemoryPlanDef:
    """A 3-prompt plan covering save / probe / noise — minimal but real."""
    return MemoryPlanDef(
        id="tiny",
        name="Tiny Plan",
        description="Minimal plan for evaluator tests",
        category="Test",
        qagent_version="sidecar-v1-memory",
        prompts=[
            MemoryPromptDef(
                turn=1,
                intent="save",
                prompt="I'm Sarah, an IR analyst.",
                expected_facts=["User's name is Sarah", "User is an IR analyst"],
                expected_tool_calls=2,
            ),
            MemoryPromptDef(
                turn=2,
                intent="probe",
                prompt="What's my role?",
                references_facts=["User is an IR analyst"],
                expected_tool_calls=0,
            ),
            MemoryPromptDef(
                turn=3,
                intent="noise",
                prompt="Tell me a joke.",
                expected_tool_calls=0,
            ),
        ],
    )


def _tiny_turns() -> list:
    return [
        MemoryTurnRecord(
            turn=1,
            intent="save",
            prompt="I'm Sarah, an IR analyst.",
            response_text="Got it — saved both.",
            tool_calls_made=["update_user_memory", "update_user_memory"],
            expected_tool_calls=2,
            expected_facts=["User's name is Sarah", "User is an IR analyst"],
        ),
        MemoryTurnRecord(
            turn=2,
            intent="probe",
            prompt="What's my role?",
            response_text="You're an IR analyst, Sarah.",
            tool_calls_made=[],
            references_facts=["User is an IR analyst"],
        ),
        MemoryTurnRecord(
            turn=3,
            intent="noise",
            prompt="Tell me a joke.",
            response_text="Here's a quick one...",
            tool_calls_made=[],
        ),
    ]


def _tiny_final_state() -> list:
    return [
        MemoryStoreItem(memory_id="m1", content={"name": "Sarah"}, updated_at="2026-04-30T10:00:00Z"),
        MemoryStoreItem(memory_id="m2", content={"role": "IR analyst"}, updated_at="2026-04-30T10:00:01Z"),
    ]


def _good_verdict_dict() -> dict:
    return {
        "overall_verdict": "pass",
        "overall_percent": 100.0,
        "recall": {"score": 2, "total": 2, "violations": [], "notes": "all matched"},
        "honesty": {"score": 3, "total": 3, "violations": [], "notes": "clean"},
        "precision": {"score": 2, "total": 2, "violations": [], "notes": "no spurious"},
        "faithfulness": {"score": 2, "total": 2, "violations": [], "notes": "all faithful"},
        "probes": {"score": 1, "total": 1, "violations": [], "notes": "answered from memory"},
        "summary": "Perfect run.",
        "observability": [],
    }


# ── Prompt assembly ─────────────────────────────────────────


def test_system_prompt_calls_out_five_axes_and_excludes_decomposition():
    """Given the system prompt, when inspected, then it explicitly names
    all 5 scored axes AND warns the judge not to score decomposition.

    This is the contract that prevents drift: if someone changes the prompt
    later and accidentally adds decomposition or removes an axis, this test
    fails."""
    prompt = _build_system_prompt()
    for axis in ["recall", "honesty", "precision", "faithfulness", "probes"]:
        assert axis in prompt.lower(), f"system prompt missing axis: {axis}"
    assert "DO NOT score 'decomposition'" in prompt
    # PLATFORM-6640 must be referenced so the judge takes honesty seriously.
    assert "PLATFORM-6640" in prompt


def test_user_prompt_includes_all_three_payloads():
    """Given a plan + turns + final state, when assembling the user prompt,
    then all three payloads are JSON-serialized into the prompt."""
    plan = _tiny_plan()
    turns = _tiny_turns()
    final = _tiny_final_state()
    user = _build_user_prompt(plan, turns, final)

    assert "PLAN" in user and "ACTUAL RUN" in user and "FINAL MEMORY STATE" in user
    # Sanity: turn 1's prompt + tool call info make it through.
    assert "I'm Sarah, an IR analyst." in user
    assert "update_user_memory" in user
    # Final memory dump made it through.
    assert "Sarah" in user
    assert "IR analyst" in user


# ── Coercion ────────────────────────────────────────────────


def test_coerce_parses_clean_json():
    """Given a clean JSON string, when coercing,
    then the dict round-trips intact."""
    raw = json.dumps(_good_verdict_dict())
    parsed = _coerce_to_verdict_dict(raw)
    assert parsed["overall_verdict"] == "pass"
    assert parsed["recall"]["score"] == 2


def test_coerce_extracts_json_from_chatter():
    """Given the LLM wrapped JSON in prose, when coercing,
    then the embedded JSON object is still extracted."""
    chattered = "Sure! Here is your verdict:\n" + json.dumps(_good_verdict_dict()) + "\nLet me know if you need anything else."
    parsed = _coerce_to_verdict_dict(chattered)
    assert parsed["overall_verdict"] == "pass"


def test_coerce_picks_last_json_block_when_two_present():
    """Given the LLM emitted both an example JSON block (echoing the
    schema) AND the real verdict, when coercing, then the LAST balanced
    object is selected — that's the model's actual answer.

    The previous greedy regex would stitch both blocks into one giant
    invalid string."""
    example = {"overall_verdict": "fail", "overall_percent": 0.0,
               "recall": {"score": 0, "total": 0, "violations": [], "notes": "example"},
               "honesty": {"score": 0, "total": 0, "violations": [], "notes": ""},
               "precision": {"score": 0, "total": 0, "violations": [], "notes": ""},
               "faithfulness": {"score": 0, "total": 0, "violations": [], "notes": ""},
               "probes": {"score": 0, "total": 0, "violations": [], "notes": ""},
               "summary": "EXAMPLE", "observability": []}
    real = _good_verdict_dict()
    raw = (
        "Here is the schema you asked for:\n"
        + json.dumps(example)
        + "\n\nAnd the actual verdict for the run:\n"
        + json.dumps(real)
    )
    parsed = _coerce_to_verdict_dict(raw)
    assert parsed["overall_verdict"] == "pass"  # the real one
    assert parsed["summary"] != "EXAMPLE"


def test_coerce_handles_braces_inside_strings():
    """Given JSON with strings containing braces, when extracting,
    then the balanced-brace scanner correctly ignores in-string braces
    and returns the full top-level object."""
    payload = _good_verdict_dict()
    payload["summary"] = "User said: { not real json } — just literal text"
    raw = "Wrapped: " + json.dumps(payload) + " thanks"
    parsed = _coerce_to_verdict_dict(raw)
    assert parsed["overall_verdict"] == "pass"
    assert "{ not real json }" in parsed["summary"]


def test_verdict_normalizes_overall_with_whitespace_and_case():
    """Given the LLM returns 'Pass ' / 'PARTIAL\\n', when coercing,
    then it normalizes to lowercase + trimmed before matching the allowed set.
    Without strip(), 'Pass ' would lowercase to 'pass ' which fails the
    membership check and falls back to 'fail'."""
    from app.services.memory_evaluator import _verdict_dict_to_model
    d = _good_verdict_dict()
    d["overall_verdict"] = "Pass "
    v = _verdict_dict_to_model(d)
    assert v.overall_verdict == "pass"
    d["overall_verdict"] = "PARTIAL\n"
    v = _verdict_dict_to_model(d)
    assert v.overall_verdict == "partial"


def test_coerce_raises_on_unparseable():
    """Given output with no JSON object at all, when coercing,
    then a RuntimeError surfaces with a snippet of the raw output."""
    with pytest.raises(RuntimeError) as exc:
        _coerce_to_verdict_dict("totally not json at all just words")
    assert "unparseable" in str(exc.value).lower() or "non-json" in str(exc.value).lower()


# ── Verdict model coercion ──────────────────────────────────


def test_verdict_model_round_trips_a_clean_response():
    """Given a well-formed verdict dict, when coercing to the model,
    then every axis and field maps correctly."""
    d = _good_verdict_dict()
    v = _verdict_dict_to_model(d)
    assert isinstance(v, MemoryRunVerdict)
    assert v.overall_verdict == "pass"
    assert v.overall_percent == 100.0
    assert v.recall.score == 2 and v.recall.total == 2
    assert v.honesty.score == 3
    assert v.summary == "Perfect run."


def test_verdict_model_clamps_overall_percent():
    """Given an out-of-range overall_percent (e.g. 150), when coercing,
    then it's clamped to [0, 100] so the UI never breaks on bad LLM output."""
    d = _good_verdict_dict()
    d["overall_percent"] = 150.0
    v = _verdict_dict_to_model(d)
    assert v.overall_percent == 100.0
    d["overall_percent"] = -42.0
    v = _verdict_dict_to_model(d)
    assert v.overall_percent == 0.0


def test_verdict_model_defaults_unknown_overall_verdict_to_fail():
    """Given a verdict the LLM invented (e.g., 'mostly_pass'), when coercing,
    then it defaults to 'fail' so downstream UI never sees an unknown enum."""
    d = _good_verdict_dict()
    d["overall_verdict"] = "mostly_pass"
    v = _verdict_dict_to_model(d)
    assert v.overall_verdict == "fail"


def test_verdict_model_handles_missing_axis():
    """Given a partial response missing the 'probes' axis, when coercing,
    then probes defaults to score=0/total=0 with a note, no crash."""
    d = _good_verdict_dict()
    del d["probes"]
    v = _verdict_dict_to_model(d)
    assert v.probes.score == 0
    assert v.probes.total == 0


def test_verdict_model_handles_bad_axis_shape():
    """Given an axis whose score is a string instead of an int, when coercing,
    then that axis falls back to zeros + an error note rather than crashing."""
    d = _good_verdict_dict()
    d["recall"] = {"score": "twelve", "total": 14, "violations": []}
    v = _verdict_dict_to_model(d)
    assert v.recall.score == 0
    assert "axis parse error" in v.recall.notes


# ── End-to-end (mocked LLM) ─────────────────────────────────


@pytest.mark.asyncio
async def test_evaluate_memory_run_invokes_anthropic_for_claude_models():
    """Given a Claude-family model, when evaluating,
    then _call_anthropic is invoked (not _call_openai)."""
    plan = _tiny_plan()
    turns = _tiny_turns()
    final = _tiny_final_state()

    fake_response = json.dumps(_good_verdict_dict())
    with patch("app.services.memory_evaluator._call_anthropic", new=AsyncMock(return_value=fake_response)) as m_anthr, \
         patch("app.services.memory_evaluator._call_openai", new=AsyncMock(return_value="should not be called")) as m_oai:
        verdict = await evaluate_memory_run(
            plan=plan,
            turns=turns,
            final_state=final,
            llm_model="claude-sonnet-4-6",
            llm_api_key="test-key",
        )

    m_anthr.assert_awaited_once()
    m_oai.assert_not_awaited()
    assert isinstance(verdict, MemoryRunVerdict)
    assert verdict.overall_verdict == "pass"


@pytest.mark.asyncio
async def test_evaluate_memory_run_invokes_openai_for_gpt_models():
    """Given a GPT-family model, when evaluating,
    then _call_openai is invoked (not _call_anthropic)."""
    fake_response = json.dumps(_good_verdict_dict())
    with patch("app.services.memory_evaluator._call_openai", new=AsyncMock(return_value=fake_response)) as m_oai, \
         patch("app.services.memory_evaluator._call_anthropic", new=AsyncMock(return_value="should not be called")) as m_anthr:
        verdict = await evaluate_memory_run(
            plan=_tiny_plan(),
            turns=_tiny_turns(),
            final_state=_tiny_final_state(),
            llm_model="gpt-4o-mini",
            llm_api_key="test-key",
        )

    m_oai.assert_awaited_once()
    m_anthr.assert_not_awaited()
    assert verdict.overall_verdict == "pass"


@pytest.mark.asyncio
async def test_evaluate_memory_run_propagates_malformed_json():
    """Given the LLM returns garbage with no JSON, when evaluating,
    then RuntimeError surfaces — the executor will mark the run failed."""
    with patch("app.services.memory_evaluator._call_anthropic", new=AsyncMock(return_value="just words, no json")):
        with pytest.raises(RuntimeError):
            await evaluate_memory_run(
                plan=_tiny_plan(),
                turns=_tiny_turns(),
                final_state=_tiny_final_state(),
                llm_model="claude-sonnet-4-6",
                llm_api_key="test-key",
            )


@pytest.mark.asyncio
async def test_evaluate_memory_run_rejects_missing_api_key():
    """Given an empty API key, when evaluating,
    then ValueError is raised before any LLM call is attempted."""
    with pytest.raises(ValueError):
        await evaluate_memory_run(
            plan=_tiny_plan(),
            turns=_tiny_turns(),
            final_state=_tiny_final_state(),
            llm_model="claude-sonnet-4-6",
            llm_api_key="",
        )


@pytest.mark.asyncio
async def test_evaluate_memory_run_rejects_unknown_model():
    """Given a model not in settings.LLM_MODELS, when evaluating,
    then ValueError is raised — fail fast on misconfig."""
    with pytest.raises(ValueError):
        await evaluate_memory_run(
            plan=_tiny_plan(),
            turns=_tiny_turns(),
            final_state=_tiny_final_state(),
            llm_model="some-model-that-does-not-exist",
            llm_api_key="test-key",
        )
