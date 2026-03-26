"""
File Attachments API Router

Handles file attachment upload and deletion for scenarios that require files (e.g., PDF analysis).
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.core.config import settings
from app.core.state import app_state, UploadedAttachment

router = APIRouter()


def _ensure_attachments_dir() -> Path:
    upload_path = Path(settings.UPLOAD_DIR) / "attachments"
    upload_path.mkdir(parents=True, exist_ok=True)
    return upload_path


@router.post("/upload")
async def upload_attachment(file: UploadFile = File(...)):
    """Upload a file attachment for scenario execution."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    content = await file.read()
    file_size = len(content)
    file_size_mb = file_size / (1024 * 1024)

    if file_size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"File size ({file_size_mb:.2f}MB) exceeds maximum ({settings.MAX_UPLOAD_SIZE_MB}MB)",
        )

    # Save file
    attachments_dir = _ensure_attachments_dir()
    file_id = str(uuid.uuid4())
    safe_filename = f"{file_id}_{file.filename}"
    file_path = attachments_dir / safe_filename

    with open(file_path, "wb") as f:
        f.write(content)

    # Store metadata
    attachment = UploadedAttachment(
        id=file_id,
        filename=file.filename,
        file_path=str(file_path),
        file_size=file_size,
        content_type=file.content_type or "application/octet-stream",
    )
    await app_state.add_attachment(attachment)

    return {
        "id": attachment.id,
        "filename": attachment.filename,
        "file_size": attachment.file_size,
        "content_type": attachment.content_type,
    }


@router.delete("/files/{file_id}")
async def delete_attachment(file_id: str):
    """Delete a file attachment."""
    attachment = await app_state.get_attachment(file_id)
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    file_path = Path(attachment.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete file from disk: {e}",
            )

    await app_state.remove_attachment(file_id)
    return {"message": "Attachment deleted successfully"}
