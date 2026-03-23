"""Annotation Schemas — Pydantic models for human annotation API."""
from typing import Optional, Literal
from pydantic import BaseModel, Field


class CreateAnnotationRequest(BaseModel):
    """Request body for creating/updating an annotation."""
    testrail_id: int
    iteration: int = 1
    criterion_index: int = Field(..., ge=0)
    human_verdict: Literal["agree", "override_pass", "override_fail"]
    notes: Optional[str] = Field(None, max_length=2000)
    annotator_name: str = Field(..., min_length=1, max_length=100)


class AnnotationResponse(BaseModel):
    """Single annotation response."""
    id: str
    run_id: str
    testrail_id: int
    iteration: int
    criterion_index: int
    ai_verdict: str
    human_verdict: str
    notes: Optional[str]
    annotator_name: str
    created_at: str
    updated_at: str


class AnnotationSummaryResponse(BaseModel):
    """Annotation summary statistics for a run."""
    total_annotations: int = 0
    total_criteria: int = 0
    agreements: int = 0
    overrides: int = 0
    override_to_pass: int = 0
    override_to_fail: int = 0
    annotation_progress_percent: float = 0.0


class DeleteAnnotationResponse(BaseModel):
    """Response for annotation deletion."""
    message: str
    annotation_id: str
