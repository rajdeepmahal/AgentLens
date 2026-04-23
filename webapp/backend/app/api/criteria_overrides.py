"""
Criteria Overrides API Router

Endpoints for persisting and retrieving shared judge criteria overrides
for preloaded test plans. When a user edits criteria in the UI and clicks
"Save All", the overrides are stored in SQLite so all team members see them.
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core import criteria_store

router = APIRouter()


# ── Request / Response models ─────────────────────────────────


class OverrideItem(BaseModel):
    """A single criteria override for one prompt row."""
    prompt_hash: str = Field(..., min_length=1)
    prompt_text: str = ""
    criteria: List[str] = Field(..., min_length=1)
    expected_tool: str = ""
    updated_by: str = ""


class SaveOverridesRequest(BaseModel):
    """Batch of dirty criteria to upsert."""
    overrides: List[OverrideItem] = Field(..., min_length=1, max_length=500)


class SaveOverridesResponse(BaseModel):
    saved: int


class OverrideData(BaseModel):
    criteria: List[str]
    expected_tool: str = ""


class OverridesResponse(BaseModel):
    filename: str
    overrides: Dict[str, OverrideData]


# ── Endpoints ─────────────────────────────────────────────────


@router.get("/{filename:path}", response_model=OverridesResponse)
async def get_criteria_overrides(filename: str):
    """Get all saved criteria overrides for a test plan."""
    overrides = await criteria_store.get_overrides(filename)
    return OverridesResponse(filename=filename, overrides=overrides)


@router.put("/{filename:path}", response_model=SaveOverridesResponse)
async def save_criteria_overrides(filename: str, request: SaveOverridesRequest):
    """Save (upsert) criteria overrides for a test plan.

    Only sends the changed rows — the frontend tracks dirty state and
    includes only prompts whose criteria were actually modified.
    """
    items = [item.model_dump() for item in request.overrides]
    saved = await criteria_store.upsert_overrides(filename, items)
    return SaveOverridesResponse(saved=saved)


@router.delete("/{filename:path}/{prompt_hash}")
async def delete_criteria_override(filename: str, prompt_hash: str):
    """Revert a single prompt's criteria to CSV baseline."""
    deleted = await criteria_store.delete_override(filename, prompt_hash)
    if not deleted:
        raise HTTPException(status_code=404, detail="Override not found")
    return {"deleted": True}
