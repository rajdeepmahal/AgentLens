"""
Ground Truth API Router

Handles ground truth file upload, listing, and deletion.
"""
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.core.config import settings
from app.core.state import app_state, UploadedGroundTruth
from app.schemas.ground_truth import (
    GroundTruthUploadResponse,
    GroundTruthFileListItem,
)
from app.services.ground_truth_parser import ground_truth_parser

router = APIRouter()

ALLOWED_DATASET_EXTS = {
    ".csv", ".xlsx", ".pdf", ".docx", ".txt",
    ".json", ".jsonl", ".html", ".htm", ".md",
    ".parquet", ".pptx", ".rtf", ".xml",
}
ALLOWED_DICTIONARY_EXTS = {".csv", ".xlsx"}


def _ensure_upload_dir() -> Path:
    upload_path = Path(settings.UPLOAD_DIR)
    upload_path.mkdir(parents=True, exist_ok=True)
    return upload_path


async def _upload_and_parse(
    file: UploadFile,
    allowed_exts: set,
    label: str,
) -> GroundTruthUploadResponse:
    """Shared upload logic for dataset and dictionary."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = Path(file.filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"{label} must be one of: {', '.join(sorted(allowed_exts))}",
        )

    content = await file.read()
    file_size = len(content)
    file_size_mb = file_size / (1024 * 1024)

    if file_size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({file_size_mb:.2f}MB) exceeds maximum ({settings.MAX_UPLOAD_SIZE_MB}MB)",
        )

    # Save file
    upload_dir = _ensure_upload_dir()
    file_id = str(uuid.uuid4())
    safe_filename = f"{file_id}_{file.filename}"
    file_path = upload_dir / safe_filename

    with open(file_path, "wb") as f:
        f.write(content)

    # Parse
    try:
        result = ground_truth_parser.parse(str(file_path), file.filename)
    except Exception as e:
        # Clean up on parse failure
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {e}")

    # Store metadata
    gt = UploadedGroundTruth(
        id=file_id,
        filename=file.filename,
        file_path=str(file_path),
        file_size=file_size,
        row_count=result.row_count,
        column_count=result.col_count,
        columns=result.columns,
        preview_rows=result.preview_rows,
        file_type=ext.lstrip("."),
    )
    await app_state.add_ground_truth(gt)

    return GroundTruthUploadResponse(
        id=gt.id,
        filename=gt.filename,
        file_type=gt.file_type,
        row_count=gt.row_count,
        column_count=gt.column_count,
        columns=gt.columns,
        preview_rows=gt.preview_rows,
        uploaded_at=gt.uploaded_at.isoformat(),
        content_mode=getattr(result, 'content_mode', None),
        quality_score=getattr(result, 'quality_score', None),
        quality_issues=getattr(result, 'quality_issues', []),
    )


@router.post("/upload/dataset", response_model=GroundTruthUploadResponse)
async def upload_dataset(file: UploadFile = File(...)):
    """Upload a ground truth dataset (CSV, XLSX, PDF, DOCX, TXT)."""
    return await _upload_and_parse(file, ALLOWED_DATASET_EXTS, "Ground truth dataset")


@router.post("/upload/dictionary", response_model=GroundTruthUploadResponse)
async def upload_dictionary(file: UploadFile = File(...)):
    """Upload a data dictionary / synonym mapping (CSV, XLSX)."""
    return await _upload_and_parse(file, ALLOWED_DICTIONARY_EXTS, "Data dictionary")


@router.get("/files", response_model=List[GroundTruthFileListItem])
async def list_files():
    """List all uploaded ground truth files."""
    files = await app_state.list_ground_truth()
    return [
        GroundTruthFileListItem(
            id=f.id,
            filename=f.filename,
            file_type=f.file_type,
            row_count=f.row_count,
            column_count=f.column_count,
            uploaded_at=f.uploaded_at.isoformat(),
        )
        for f in files
    ]


@router.get("/files/{file_id}", response_model=GroundTruthUploadResponse)
async def get_file(file_id: str):
    """Get details of a specific ground truth file."""
    gt = await app_state.get_ground_truth(file_id)
    if not gt:
        raise HTTPException(status_code=404, detail="Ground truth file not found")

    return GroundTruthUploadResponse(
        id=gt.id,
        filename=gt.filename,
        file_type=gt.file_type,
        row_count=gt.row_count,
        column_count=gt.column_count,
        columns=gt.columns,
        preview_rows=gt.preview_rows,
        uploaded_at=gt.uploaded_at.isoformat(),
        content_mode=None,  # Not re-parsed; content_mode only available at upload time
    )


@router.delete("/files/{file_id}")
async def delete_file(file_id: str):
    """Delete a ground truth file. Idempotent — returns 200 if already gone (e.g. after server restart)."""
    gt = await app_state.get_ground_truth(file_id)
    if not gt:
        return {"message": "File deleted successfully"}

    file_path = Path(gt.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete file from disk: {e}",
            )

    await app_state.delete_ground_truth(file_id)
    return {"message": "File deleted successfully"}
