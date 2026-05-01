"""
IR Chat Plans API Router

Serves IR Chat test plan CSVs and validates uploaded IR Chat CSV files.
Plans are scanned from test_plans/ir-chat/ at request time.
"""
import csv
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

from app.services.ir_chat_csv_parser import ir_chat_csv_parser

router = APIRouter()

IR_CHAT_PLANS_DIR = Path(os.environ.get(
    "TEST_PLANS_DIR",
    str(Path(__file__).parent.parent.parent / "test_plans"),
)) / "ir-chat"

TEMPLATE_PATH = Path(__file__).parent.parent / "static" / "ir-chat-template.csv"


def _count_questions(filepath: Path) -> int:
    count = 0
    try:
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("Question", "").strip():
                    count += 1
    except Exception:
        pass
    return count


def _clean_name(filename: str) -> str:
    name = filename.replace(".csv", "").replace("-", " ").replace("_", " ").strip()
    return " ".join(w.capitalize() for w in name.split())


@router.get("/template.csv")
async def download_template():
    """Download a CSV template with IR Chat column headers and example rows."""
    if not TEMPLATE_PATH.exists():
        raise HTTPException(status_code=404, detail="IR Chat CSV template not found")
    return FileResponse(
        path=str(TEMPLATE_PATH),
        filename="ir-chat-template.csv",
        media_type="text/csv",
    )


@router.get("")
async def list_ir_chat_plans():
    """List all available IR Chat test plans from test_plans/ir-chat/."""
    if not IR_CHAT_PLANS_DIR.exists():
        return {"plans": []}

    plans = []
    for filepath in sorted(IR_CHAT_PLANS_DIR.glob("*.csv")):
        plans.append({
            "id": filepath.stem.lower().replace("-", "_").replace(" ", "_"),
            "name": _clean_name(filepath.name),
            "filename": filepath.name,
            "questionCount": _count_questions(filepath),
        })

    return {"plans": plans}


@router.get("/{filename}")
async def get_ir_chat_plan(filename: str):
    """Load an IR Chat test plan CSV and return parsed rows."""
    safe = Path(filename)
    if ".." in safe.parts or "/" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    filepath = (IR_CHAT_PLANS_DIR / safe).resolve()
    if not filepath.is_relative_to(IR_CHAT_PLANS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not filepath.exists() or filepath.suffix != ".csv":
        raise HTTPException(status_code=404, detail=f"IR Chat plan not found: {filename}")

    content = filepath.read_text(encoding="utf-8-sig")
    result = ir_chat_csv_parser.parse(content)

    if not result.valid:
        raise HTTPException(status_code=422, detail={"errors": result.errors})

    return {
        "filename": filename,
        "row_count": len(result.rows),
        "rows": [
            {
                "id": r.id,
                "category": r.category,
                "question": r.question,
                "expected_behavior": r.expected_behavior,
                "pass_criteria": r.pass_criteria,
                "hard_gate": r.hard_gate,
                "expected_source_type": r.expected_source_type,
            }
            for r in result.rows
        ],
    }


@router.post("/validate")
async def validate_ir_chat_csv(file: UploadFile = File(...)):
    """Validate an uploaded IR Chat CSV and return parsed rows or validation errors."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a .csv")

    raw = await file.read()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded")

    result = ir_chat_csv_parser.parse(content)

    if not result.valid:
        return {"valid": False, "errors": result.errors, "rows": []}

    return {
        "valid": True,
        "errors": [],
        "warnings": result.warnings,
        "row_count": len(result.rows),
        "rows": [
            {
                "id": r.id,
                "category": r.category,
                "question": r.question,
                "expected_behavior": r.expected_behavior,
                "pass_criteria": r.pass_criteria,
                "hard_gate": r.hard_gate,
                "expected_source_type": r.expected_source_type,
            }
            for r in result.rows
        ],
    }
