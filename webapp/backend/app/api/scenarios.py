"""
Scenarios API Router

Handles scenario file upload, validation, and management.
"""
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.core.config import settings
from app.core.state import app_state, UploadedFile
from app.schemas.scenarios import (
    ValidationResult,
    ScenarioFileResponse,
    ScenarioFileListItem,
)
from app.services.yaml_validator import yaml_validator
from app.services.csv_validator import csv_validator

router = APIRouter()


def _ensure_upload_dir():
    """Ensure upload directory exists."""
    upload_path = Path(settings.UPLOAD_DIR)
    upload_path.mkdir(parents=True, exist_ok=True)
    return upload_path


@router.post("/validate", response_model=ValidationResult)
async def validate_scenario_file(file: UploadFile = File(...)):
    """
    Validate a scenario YAML file without saving it.
    
    Returns detailed validation results including errors, warnings,
    and a summary of all scenarios if valid.
    """
    # Check file extension
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    
    is_csv = file.filename.endswith(".csv")
    is_yaml = file.filename.endswith((".yaml", ".yml"))

    if not is_csv and not is_yaml:
        raise HTTPException(
            status_code=400,
            detail="File must be a YAML (.yaml, .yml) or CSV (.csv) file"
        )

    # Check file size
    content = await file.read()
    file_size_mb = len(content) / (1024 * 1024)

    if file_size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({file_size_mb:.2f}MB) exceeds maximum allowed ({settings.MAX_UPLOAD_SIZE_MB}MB)"
        )

    # Decode content
    try:
        content_str = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="File must be UTF-8 encoded"
        )

    # Validate
    if is_csv:
        result, _ = csv_validator.validate(content_str)
    else:
        result = yaml_validator.validate(content_str)

    return result


@router.post("/upload", response_model=ScenarioFileResponse)
async def upload_scenario_file(
    file: UploadFile = File(...),
):
    """
    Upload and save a scenario YAML file.
    
    The file is validated before saving. If validation fails,
    returns 400 with validation errors.
    """
    # Check file extension
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    
    is_csv = file.filename.endswith(".csv")
    is_yaml = file.filename.endswith((".yaml", ".yml"))

    if not is_csv and not is_yaml:
        raise HTTPException(
            status_code=400,
            detail="File must be a YAML (.yaml, .yml) or CSV (.csv) file"
        )

    # Read and check size
    content = await file.read()
    file_size = len(content)
    file_size_mb = file_size / (1024 * 1024)

    if file_size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({file_size_mb:.2f}MB) exceeds maximum allowed ({settings.MAX_UPLOAD_SIZE_MB}MB)"
        )

    # Decode content
    try:
        content_str = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="File must be UTF-8 encoded"
        )

    # Validate (and convert CSV to YAML)
    if is_csv:
        validation_result, yaml_content = csv_validator.validate(content_str)
    else:
        validation_result = yaml_validator.validate(content_str)
        yaml_content = content_str

    if not validation_result.valid:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Validation failed",
                "errors": [e.model_dump() for e in validation_result.errors],
                "warnings": [w.model_dump() for w in validation_result.warnings],
            }
        )

    # Save file as YAML (CSV is converted, YAML is saved as-is)
    upload_dir = _ensure_upload_dir()
    file_id = str(uuid.uuid4())
    # Always save as .yaml so the test executor can read it
    save_filename = file.filename.rsplit(".", 1)[0] + ".yaml" if is_csv else file.filename
    safe_filename = f"{file_id}_{save_filename}"
    file_path = upload_dir / safe_filename

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)
    
    # Store in memory
    saved_size = file_path.stat().st_size
    uploaded_file = UploadedFile(
        id=file_id,
        filename=save_filename if is_csv else file.filename,
        file_path=str(file_path),
        file_size=saved_size,
        scenario_count=validation_result.scenario_count,
        scenarios_summary=[s.model_dump() for s in validation_result.scenarios],
    )
    
    await app_state.add_file(uploaded_file)
    
    return ScenarioFileResponse(
        id=uploaded_file.id,
        filename=uploaded_file.filename,
        scenario_count=uploaded_file.scenario_count,
        scenarios=validation_result.scenarios,
        uploaded_at=uploaded_file.uploaded_at.isoformat(),
    )


@router.get("/files", response_model=List[ScenarioFileListItem])
async def list_scenario_files():
    """List all uploaded scenario files."""
    files = await app_state.list_files()
    
    return [
        ScenarioFileListItem(
            id=f.id,
            filename=f.filename,
            scenario_count=f.scenario_count,
            uploaded_at=f.uploaded_at.isoformat(),
        )
        for f in files
    ]


@router.get("/files/{file_id}", response_model=ScenarioFileResponse)
async def get_scenario_file(file_id: str):
    """Get details of a specific scenario file."""
    scenario_file = await app_state.get_file(file_id)
    
    if not scenario_file:
        raise HTTPException(status_code=404, detail="Scenario file not found")
    
    # Reconstruct scenarios from summary
    from app.schemas.scenarios import ScenarioSummary
    scenarios = [
        ScenarioSummary(**s) for s in (scenario_file.scenarios_summary or [])
    ]
    
    return ScenarioFileResponse(
        id=scenario_file.id,
        filename=scenario_file.filename,
        scenario_count=scenario_file.scenario_count,
        scenarios=scenarios,
        uploaded_at=scenario_file.uploaded_at.isoformat(),
    )


@router.delete("/files/{file_id}")
async def delete_scenario_file(file_id: str):
    """Delete a scenario file."""
    scenario_file = await app_state.get_file(file_id)
    
    if not scenario_file:
        raise HTTPException(status_code=404, detail="Scenario file not found")
    
    # Delete physical file
    file_path = Path(scenario_file.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete file from disk: {e}",
            )

    # Remove from state
    await app_state.delete_file(file_id)

    return {"message": "File deleted successfully"}
