"""Annotations API Router — CRUD for human annotations on criterion verdicts."""
import uuid
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.core.config import HUMAN_ANNOTATION_ENABLED
from app.core.state import app_state, RunStatus, Annotation
from app.schemas.annotations import (
    CreateAnnotationRequest,
    AnnotationResponse,
    AnnotationSummaryResponse,
    DeleteAnnotationResponse,
)

router = APIRouter()


def _check_feature_flag() -> None:
    """Raise 403 if the Human Annotation feature is not enabled."""
    if not HUMAN_ANNOTATION_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Human Annotation feature is not enabled",
        )


def _annotation_to_response(ann: Annotation) -> AnnotationResponse:
    """Convert an Annotation dataclass to its response model."""
    return AnnotationResponse(
        id=ann.id,
        run_id=ann.run_id,
        testrail_id=ann.testrail_id,
        iteration=ann.iteration,
        criterion_index=ann.criterion_index,
        ai_verdict=ann.ai_verdict,
        human_verdict=ann.human_verdict,
        notes=ann.notes,
        annotator_name=ann.annotator_name,
        created_at=ann.created_at.isoformat(),
        updated_at=ann.updated_at.isoformat(),
    )


@router.post("/{run_id}/annotations", response_model=AnnotationResponse, status_code=201)
async def create_annotation(run_id: str, request: CreateAnnotationRequest):
    """Create or update an annotation for a specific criterion (upsert)."""
    _check_feature_flag()

    # Validate run exists
    run = await app_state.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Test run not found")

    # Validate run is completed or failed
    if run.status not in (RunStatus.COMPLETED, RunStatus.FAILED):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot annotate a run with status: {run.status.value}. Run must be completed or failed.",
        )

    # Validate scenario result exists
    result = await app_state.get_scenario_result(
        run_id, request.testrail_id, request.iteration,
    )
    if not result:
        raise HTTPException(
            status_code=404,
            detail=f"Scenario result not found for testrail_id={request.testrail_id}, iteration={request.iteration}",
        )

    # Validate criterion_index is within bounds
    if not result.judge_criteria or request.criterion_index >= len(result.judge_criteria):
        raise HTTPException(
            status_code=422,
            detail=f"criterion_index {request.criterion_index} is out of bounds. "
                   f"Scenario has {len(result.judge_criteria) if result.judge_criteria else 0} criteria.",
        )

    # Determine AI verdict for this criterion
    ai_verdict = "needs_review"
    if result.criteria_verdicts and request.criterion_index < len(result.criteria_verdicts):
        ai_verdict = result.criteria_verdicts[request.criterion_index]

    # Check for existing annotation (upsert)
    existing = await app_state.get_annotation(
        run_id, request.testrail_id, request.iteration, request.criterion_index,
    )

    now = datetime.utcnow()
    is_update = existing is not None

    annotation = Annotation(
        id=existing.id if existing else str(uuid.uuid4()),
        run_id=run_id,
        testrail_id=request.testrail_id,
        iteration=request.iteration,
        criterion_index=request.criterion_index,
        ai_verdict=ai_verdict,
        human_verdict=request.human_verdict,
        notes=request.notes,
        annotator_name=request.annotator_name,
        created_at=existing.created_at if existing else now,
        updated_at=now,
    )

    await app_state.add_annotation(annotation)

    response = _annotation_to_response(annotation)
    if is_update:
        return JSONResponse(content=response.model_dump(), status_code=200)
    return response


@router.get("/{run_id}/annotations/summary", response_model=AnnotationSummaryResponse)
async def get_annotation_summary(run_id: str):
    """Get annotation summary statistics for a run."""
    _check_feature_flag()

    run = await app_state.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Test run not found")

    annotations = await app_state.get_annotations_for_run(run_id)

    # Count total criteria across all results
    total_criteria = 0
    for result in run.results.values():
        total_criteria += len(result.judge_criteria) if result.judge_criteria else 0

    total_annotations = len(annotations)
    agreements = sum(1 for a in annotations if a.human_verdict == "agree")
    override_to_pass = sum(1 for a in annotations if a.human_verdict == "override_pass")
    override_to_fail = sum(1 for a in annotations if a.human_verdict == "override_fail")
    overrides = override_to_pass + override_to_fail

    progress = (total_annotations / total_criteria * 100.0) if total_criteria > 0 else 0.0

    return AnnotationSummaryResponse(
        total_annotations=total_annotations,
        total_criteria=total_criteria,
        agreements=agreements,
        overrides=overrides,
        override_to_pass=override_to_pass,
        override_to_fail=override_to_fail,
        annotation_progress_percent=round(progress, 1),
    )


@router.get("/{run_id}/annotations", response_model=List[AnnotationResponse])
async def get_annotations(
    run_id: str,
    testrail_id: Optional[int] = None,
    iteration: Optional[int] = None,
):
    """Get annotations for a run, optionally filtered by scenario result."""
    _check_feature_flag()

    run = await app_state.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Test run not found")

    if testrail_id is not None and iteration is not None:
        annotations = await app_state.get_annotations_for_result(
            run_id, testrail_id, iteration,
        )
    else:
        annotations = await app_state.get_annotations_for_run(run_id)
        # Apply partial filters if only one is provided
        if testrail_id is not None:
            annotations = [a for a in annotations if a.testrail_id == testrail_id]
        if iteration is not None:
            annotations = [a for a in annotations if a.iteration == iteration]

    return [_annotation_to_response(a) for a in annotations]


@router.delete("/{run_id}/annotations/{annotation_id}", response_model=DeleteAnnotationResponse)
async def delete_annotation(run_id: str, annotation_id: str):
    """Delete a specific annotation."""
    _check_feature_flag()

    run = await app_state.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Test run not found")

    deleted = await app_state.delete_annotation(annotation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Annotation not found")

    return DeleteAnnotationResponse(
        message="Annotation deleted",
        annotation_id=annotation_id,
    )
