"""
Ground Truth Schemas

Pydantic models for ground truth upload and grounding results.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class GroundTruthUploadResponse(BaseModel):
    """Response after uploading a ground truth file."""
    id: str
    filename: str
    file_type: str
    row_count: int
    column_count: int
    columns: List[str]
    preview_rows: List[Dict[str, Any]]
    uploaded_at: str
    content_mode: Optional[str] = None
    quality_score: Optional[float] = None    # 0-100 data quality signal for structured files
    quality_issues: List[str] = []           # human-readable quality issue descriptions


class GroundTruthFileListItem(BaseModel):
    """Summary for file listing."""
    id: str
    filename: str
    file_type: str
    row_count: int
    column_count: int
    uploaded_at: str


class GroundingClaimResponse(BaseModel):
    """A single factual claim result."""
    claim_text: str
    claim_type: str  # numeric, categorical, date, boolean, list, text
    extracted_value: Optional[Any] = None
    unit: Optional[str] = None
    attribute: Optional[str] = None
    period_context: Optional[str] = None
    quote: Optional[str] = None
    matched_gt_value: Optional[Any] = None
    delta: Optional[float] = None
    delta_percent: Optional[float] = None
    match_method: Optional[str] = None
    source_document: Optional[str] = None
    verdict: str  # pass, fail, unmatched
    explanation: Optional[str] = None
    resolution_path: Optional[str] = None
    sql_query: Optional[str] = None
    unmatched_reason: Optional[str] = None
    relevant_excerpt: Optional[str] = None


class GroundingResultResponse(BaseModel):
    """Aggregate grounding result for a scenario."""
    verdict: str  # pass, fail, partial, no_claims
    claims: List[GroundingClaimResponse]
    total_claims: int
    passed_claims: int
    failed_claims: int
    unmatched_claims: int
