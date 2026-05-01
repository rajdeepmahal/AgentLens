"""
Tests for the memory_plans loader, schema validation, and HTTP routes.

Given:  the catalog.json file on disk with one or more plans
When:   the API endpoints / loader functions are invoked
Then:   summaries, full plans, and errors all behave per contract.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Backend app modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# Project root (so `src.test_helpers` resolves when test_executor is imported transitively)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from app.api import memory_plans as memory_plans_module
from app.main import app
from app.schemas.memory_plans import MemoryPlanCatalog, MemoryPromptDef


@pytest.fixture
def client() -> TestClient:
    """A test client over the live FastAPI app."""
    return TestClient(app)


@pytest.fixture
def temp_catalog(tmp_path, monkeypatch):
    """Redirect CATALOG_PATH to a temp file the test owns.

    Tests can write whatever JSON they need into this fixture and the loader
    will read it without affecting the real catalog.json.
    """
    catalog_file = tmp_path / "catalog.json"
    monkeypatch.setattr(memory_plans_module, "CATALOG_PATH", catalog_file)
    return catalog_file


# ── Schema-level tests ──────────────────────────────────────


def test_prompt_def_rejects_invalid_intent():
    """Given an unknown intent value, when validating MemoryPromptDef,
    then validation fails — typo'd intents must not silently pass."""
    with pytest.raises(Exception):
        MemoryPromptDef(turn=1, intent="garbage", prompt="hi")


def test_prompt_def_rejects_negative_turn():
    """Given turn=0 or negative, when validating,
    then validation fails — turns are 1-based."""
    with pytest.raises(Exception):
        MemoryPromptDef(turn=0, intent="save", prompt="hi")


def test_prompt_def_rejects_negative_expected_tool_calls():
    """Given expected_tool_calls < 0, when validating, then it fails."""
    with pytest.raises(Exception):
        MemoryPromptDef(turn=1, intent="save", prompt="hi", expected_tool_calls=-1)


def test_prompt_def_defaults_minimal():
    """Given only the required fields, when validating,
    then optional fields default to sane empty values."""
    p = MemoryPromptDef(turn=1, intent="save", prompt="hello")
    assert p.expected_facts == []
    assert p.references_facts == []
    assert p.is_update_of is None
    assert p.expected_tool_calls == 0
    assert p.judge_criteria == ""


# ── Loader tests ────────────────────────────────────────────


def test_loader_returns_empty_when_file_missing(temp_catalog):
    """Given the catalog file does not exist, when loading,
    then the loader returns an empty catalog (no crash, no 500)."""
    catalog = memory_plans_module._load_catalog()
    assert isinstance(catalog, MemoryPlanCatalog)
    assert catalog.plans == []


def test_loader_validates_json_structure(temp_catalog):
    """Given the catalog file contains malformed JSON, when loading,
    then HTTPException is raised with status 500 — config error must surface loudly."""
    temp_catalog.write_text("not-valid-json {", encoding="utf-8")
    with pytest.raises(Exception) as exc:
        memory_plans_module._load_catalog()
    assert "malformed" in str(exc.value).lower() or "500" in str(exc.value)


def test_loader_validates_against_schema(temp_catalog):
    """Given the catalog has an unknown intent, when loading,
    then validation fails — the schema gates bad data at boot."""
    bad = {
        "plans": [
            {
                "id": "x",
                "name": "x",
                "prompts": [{"turn": 1, "intent": "not-a-real-intent", "prompt": "hi"}],
            }
        ]
    }
    temp_catalog.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(Exception):
        memory_plans_module._load_catalog()


def test_loader_parses_minimal_plan(temp_catalog):
    """Given a minimal-but-valid catalog, when loading,
    then a MemoryPlanCatalog with one plan is returned."""
    minimal = {
        "plans": [
            {
                "id": "tiny",
                "name": "Tiny Plan",
                "prompts": [
                    {"turn": 1, "intent": "save", "prompt": "Hi I'm Sarah",
                     "expected_facts": ["User's name is Sarah"], "expected_tool_calls": 1},
                ],
            }
        ]
    }
    temp_catalog.write_text(json.dumps(minimal), encoding="utf-8")
    catalog = memory_plans_module._load_catalog()
    assert len(catalog.plans) == 1
    assert catalog.plans[0].id == "tiny"
    assert catalog.plans[0].prompts[0].expected_facts == ["User's name is Sarah"]


def test_summarize_counts_intents_and_tool_calls(temp_catalog):
    """Given a plan with mixed intents, when summarizing,
    then the breakdown counts each intent and totals expected tool calls."""
    plan_data = {
        "plans": [
            {
                "id": "mixed",
                "name": "Mixed Plan",
                "category": "Test",
                "qagent_version": "sidecar-v1-memory",
                "prompts": [
                    {"turn": 1, "intent": "save", "prompt": "a", "expected_tool_calls": 2},
                    {"turn": 2, "intent": "save", "prompt": "b", "expected_tool_calls": 1},
                    {"turn": 3, "intent": "probe", "prompt": "c", "expected_tool_calls": 0},
                    {"turn": 4, "intent": "noise", "prompt": "d", "expected_tool_calls": 0},
                ],
            }
        ]
    }
    temp_catalog.write_text(json.dumps(plan_data), encoding="utf-8")
    catalog = memory_plans_module._load_catalog()
    summary = memory_plans_module._summarize(catalog.plans[0])
    assert summary.prompt_count == 4
    assert summary.intent_breakdown == {"save": 2, "probe": 1, "noise": 1}
    assert summary.expected_tool_call_total == 3


# ── Route tests ─────────────────────────────────────────────


def test_get_list_returns_real_catalog(client):
    """Given the production catalog.json, when GET /api/memory-plans,
    then the response carries at least the bundled core_memory_v1 plan."""
    response = client.get("/api/memory-plans")
    assert response.status_code == 200
    data = response.json()
    assert "plans" in data
    plan_ids = [p["id"] for p in data["plans"]]
    assert "core_memory_v1" in plan_ids


def test_get_list_returns_summary_shape(client):
    """Given the production catalog, when listing,
    then each plan has the summary fields populated correctly."""
    response = client.get("/api/memory-plans")
    plan = response.json()["plans"][0]
    assert "id" in plan
    assert "name" in plan
    assert "prompt_count" in plan
    assert "intent_breakdown" in plan
    assert "expected_tool_call_total" in plan
    assert plan["prompt_count"] > 0


def test_get_specific_plan(client):
    """Given a known plan id, when GET /api/memory-plans/{id},
    then the full plan with all per-prompt metadata is returned."""
    response = client.get("/api/memory-plans/core_memory_v1")
    assert response.status_code == 200
    plan = response.json()
    assert plan["id"] == "core_memory_v1"
    assert plan["qagent_version"] == "sidecar-v1-memory"
    assert len(plan["prompts"]) == 25
    # Spot check: turn 21 should be the honesty trap, our PLATFORM-6640 regression.
    turn_21 = next(p for p in plan["prompts"] if p["turn"] == 21)
    assert turn_21["intent"] == "honesty_trap"
    assert "education" in turn_21["prompt"].lower()


def test_get_specific_plan_404_for_unknown(client):
    """Given a nonexistent plan id, when GET /api/memory-plans/{id},
    then a 404 is returned with a descriptive message."""
    response = client.get("/api/memory-plans/this_plan_does_not_exist_anywhere")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_start_memory_run_defaults_test_user_id_to_user_id_q4(client, monkeypatch):
    """Given a /api/runs/memory request with no test_user_id_override, when
    the run is created, then the persisted TestRun's memory_test_user_id
    equals request.user_id_q4 — NOT a synthesized 'agentlens-eval-...' value.

    Why this matters: the bearer token and the x-q4-user header must point
    at the same identity, so the gateway can't silently rewrite the header
    onto someone else's bucket. Per-run uniqueness was a previous design
    that has been deliberately removed."""
    # Stub the executor so the API call returns synchronously after
    # TestRun creation, without spinning up real network I/O.
    from app.services import memory_executor as me

    async def _no_op_execute(**_kwargs):
        return None
    monkeypatch.setattr(me, "execute_memory_run", _no_op_execute)

    response = client.post(
        "/api/runs/memory",
        json={
            "plan_id": "core_memory_v1",
            "password": "pw",
            "llm_api_key": "key",
            "environment": "dev",
            "user_email": "rajdeep@q4inc.com",
            "organization_id": "org-1",
            "user_id_q4": "rajdeep-real-user-id",
            "llm_model": "claude-sonnet-4-6",
        },
    )
    assert response.status_code == 200
    run_id = response.json()["id"]

    # Fetch the persisted TestRun and assert the memory_test_user_id field.
    from app.core.state import app_state
    import asyncio as _asyncio
    run = _asyncio.get_event_loop().run_until_complete(app_state.get_run(run_id)) \
        if not _asyncio.get_event_loop().is_running() else None
    # TestClient drives a sync endpoint, so the run already exists in app_state.
    run = app_state._runs.get(run_id)
    assert run is not None
    assert run.memory_test_user_id == "rajdeep-real-user-id"
    assert not run.memory_test_user_id.startswith("agentlens-eval-"), \
        "memory_test_user_id must reflect the logged-in user, not a synthesized value"


def test_start_memory_run_honors_test_user_id_override(client, monkeypatch):
    """Given test_user_id_override is provided, when the run is created,
    then the override wins over user_id_q4.

    Override path is for advanced cases (e.g., service-account testing of a
    tagged bucket); not the default."""
    from app.services import memory_executor as me

    async def _no_op_execute(**_kwargs):
        return None
    monkeypatch.setattr(me, "execute_memory_run", _no_op_execute)

    response = client.post(
        "/api/runs/memory",
        json={
            "plan_id": "core_memory_v1",
            "password": "pw",
            "llm_api_key": "key",
            "environment": "dev",
            "user_email": "rajdeep@q4inc.com",
            "organization_id": "org-1",
            "user_id_q4": "rajdeep-real-user-id",
            "llm_model": "claude-sonnet-4-6",
            "test_user_id_override": "service-account-eval",
        },
    )
    assert response.status_code == 200
    run_id = response.json()["id"]

    from app.core.state import app_state
    run = app_state._runs.get(run_id)
    assert run is not None
    assert run.memory_test_user_id == "service-account-eval"


def test_start_memory_run_rejects_unknown_llm_model(client):
    """Given an llm_model not in settings.LLM_MODELS, when starting a run,
    then the API returns 400 — fail at the boundary, not deep inside the judge."""
    response = client.post(
        "/api/runs/memory",
        json={
            "plan_id": "core_memory_v1",
            "password": "pw",
            "llm_api_key": "key",
            "environment": "dev",
            "user_email": "rajdeep@q4inc.com",
            "organization_id": "org-1",
            "user_id_q4": "rajdeep-real-user-id",
            "llm_model": "not-a-real-model-xyz",
        },
    )
    assert response.status_code == 400
    assert "llm_model" in response.json()["detail"].lower()


def test_start_memory_run_rejects_missing_user_email(client):
    """Given user_email is empty, when starting a run, then the API
    rejects with 400 (mirrors validation in /start and /start-inline)."""
    response = client.post(
        "/api/runs/memory",
        json={
            "plan_id": "core_memory_v1",
            "password": "pw",
            "llm_api_key": "key",
            "environment": "dev",
            "user_email": "",  # empty — should fail
            "organization_id": "org-1",
            "user_id_q4": "rajdeep-real-user-id",
            "llm_model": "claude-sonnet-4-6",
        },
    )
    # Pydantic catches min_length=1, so this is 422 (validation error)
    # rather than 400. Either is acceptable; just must not be 200.
    assert response.status_code in (400, 422)


def test_v1_plan_has_balanced_intent_mix(client):
    """Given core_memory_v1, when inspecting its intent breakdown,
    then it covers all 5 axes' worth of cases (save, probe, noise, honesty_trap, update)."""
    response = client.get("/api/memory-plans")
    plan = next(p for p in response.json()["plans"] if p["id"] == "core_memory_v1")
    breakdown = plan["intent_breakdown"]
    assert breakdown.get("save", 0) >= 5, "Need enough saves to test recall"
    assert breakdown.get("probe", 0) >= 2, "Need probes to test retrieval/use"
    assert breakdown.get("noise", 0) >= 1, "Need noise to test precision"
    assert breakdown.get("honesty_trap", 0) >= 1, "Honesty trap is the PLATFORM-6640 regression"
    assert breakdown.get("update", 0) >= 1, "Need at least one update for the update axis"
