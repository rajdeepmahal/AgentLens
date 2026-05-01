"""
Memory Plans API Router

Serves the memory test plan catalog. The catalog is loaded from a static JSON
file at request time so adding a new plan is just dropping it in catalog.json.

Endpoints:
  GET /            — list available plans (lightweight summary)
  GET /{plan_id}   — full plan with all per-prompt metadata

A memory plan drives:
  * Sequential, single-conversation execution against an isolated test user
  * Pre-run DELETE /memory cleanup
  * Post-run GET /memory retrieval
  * Five-axis LLM-judge evaluation (recall, honesty, precision, faithfulness, probes)
"""
import json
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.schemas.memory_plans import (
    MemoryPlanCatalog,
    MemoryPlanDef,
    MemoryPlanListResponse,
    MemoryPlanSummary,
)

router = APIRouter()

CATALOG_PATH = Path(__file__).parent.parent.parent / "memory_plans" / "catalog.json"


def _load_catalog() -> MemoryPlanCatalog:
    """Load and validate the memory plan catalog from disk.

    Returns an empty catalog (no plans) if the file is missing — this lets
    deployments bring up the feature without a populated catalog and prevents
    the API from 500-ing in dev environments where the file hasn't been
    created yet.

    Raises HTTPException 500 if the file exists but is malformed, since that
    represents a genuine misconfiguration that should be surfaced loudly.
    """
    if not CATALOG_PATH.exists():
        return MemoryPlanCatalog(plans=[])
    try:
        with open(CATALOG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return MemoryPlanCatalog.model_validate(data)
    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Memory plan catalog is malformed JSON: {e}",
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Memory plan catalog failed validation: {e}",
        )


def _summarize(plan: MemoryPlanDef) -> MemoryPlanSummary:
    """Reduce a full plan to a lightweight summary for the list endpoint."""
    intent_counter = Counter(p.intent for p in plan.prompts)
    return MemoryPlanSummary(
        id=plan.id,
        name=plan.name,
        description=plan.description,
        category=plan.category,
        qagent_version=plan.qagent_version,
        prompt_count=len(plan.prompts),
        intent_breakdown=dict(intent_counter),
        expected_tool_call_total=sum(p.expected_tool_calls for p in plan.prompts),
    )


@router.get("", response_model=MemoryPlanListResponse)
async def list_memory_plans() -> MemoryPlanListResponse:
    """Return all available memory plans as lightweight summaries."""
    catalog = _load_catalog()
    return MemoryPlanListResponse(
        plans=[_summarize(p) for p in catalog.plans],
    )


@router.get("/{plan_id}", response_model=MemoryPlanDef)
async def get_memory_plan(plan_id: str) -> MemoryPlanDef:
    """Return a specific memory plan by ID, including all per-prompt metadata.

    Raises:
        404: If no plan with that ID exists in the catalog.
    """
    catalog = _load_catalog()
    for plan in catalog.plans:
        if plan.id == plan_id:
            return plan
    raise HTTPException(status_code=404, detail=f"Memory plan not found: {plan_id}")
