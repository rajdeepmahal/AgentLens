"""
Test Plans API Router

Dynamically serves test plan CSVs from the test_plans/ directory.
No hardcoded catalog — the backend scans the directory at request time,
so adding a new plan = dropping a CSV file. No code change or redeploy.
"""
import csv
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.core.criteria_store import get_overrides, prompt_hash

router = APIRouter()

TEMPLATE_PATH = Path(__file__).parent.parent / "static" / "agentlens-template.csv"

TEST_PLANS_DIR = Path(os.environ.get(
    "TEST_PLANS_DIR",
    str(Path(__file__).parent.parent.parent / "test_plans"),
))

# Category is derived from a metadata comment in the CSV or from subdirectories.
# For now, we use a simple convention: files can be placed in subdirectories
# to define categories, or all live flat with category derived from filename prefix.
# Default category for flat files:
DEFAULT_CATEGORY = "General"

# Optional: map filename prefixes to categories for better organization
_CATEGORY_PREFIXES = {
    "GIC-": "GIC Fundamentals",
    "Ratio_Prompts_": "Ratio Analysis",
    "Ratio-": "Ratio Analysis",
    "ratios-": "Ratio Analysis",
    "golden-": "General",
    "basicmetrics": "General",
    "Simone-": "Simone Prompts",
}


def _derive_category(filename: str, subdir: str | None) -> str:
    """Derive a human-readable category from the file path."""
    if subdir:
        return subdir.replace("-", " ").replace("_", " ").strip().title()
    for prefix, category in _CATEGORY_PREFIXES.items():
        if filename.startswith(prefix):
            return category
    return DEFAULT_CATEGORY


def _clean_name(filename: str) -> str:
    """Derive a human-readable plan name from the filename."""
    name = filename.replace(".csv", "")
    # Remove common prefixes that are redundant with category
    for prefix in ["GIC-Fundamentals-", "Ratio_Prompts_", "Ratio-", "ratios-"]:
        if name.startswith(prefix):
            name = name[len(prefix):]
            break
    cleaned = name.replace("-", " ").replace("_", " ").strip()
    # Capitalize each word, but preserve words that are already all-uppercase (acronyms like PE, EBITDA)
    words = []
    for word in cleaned.split():
        if word.isupper() and len(word) > 1:
            words.append(word)  # keep acronyms as-is
        else:
            words.append(word.capitalize())
    return " ".join(words)


def _count_prompts(filepath: Path) -> int:
    """Count non-empty prompts in a CSV without loading all data."""
    count = 0
    try:
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("Prompt", "").strip():
                    count += 1
    except Exception:
        pass
    return count


@router.get("/template.csv")
async def download_template():
    """Download a CSV template with the correct column headers and example rows."""
    if not TEMPLATE_PATH.exists():
        raise HTTPException(status_code=404, detail="Template file not found")
    return FileResponse(
        path=str(TEMPLATE_PATH),
        filename="agentlens-template.csv",
        media_type="text/csv",
    )


@router.get("")
async def list_test_plans():
    """List all available test plans by scanning the test_plans directory.

    Returns a list of plans with name, filename, category, and prompt count.
    Supports both flat files and subdirectory-based organization.
    """
    if not TEST_PLANS_DIR.exists():
        return {"plans": []}

    plans = []

    # Scan flat CSV files
    for filepath in sorted(TEST_PLANS_DIR.glob("*.csv")):
        plans.append({
            "id": filepath.stem.lower().replace("-", "_").replace(" ", "_"),
            "name": _clean_name(filepath.name),
            "filename": filepath.name,
            "category": _derive_category(filepath.name, None),
            "promptCount": _count_prompts(filepath),
        })

    # Scan subdirectories for categorized plans
    for subdir in sorted(TEST_PLANS_DIR.iterdir()):
        if not subdir.is_dir() or subdir.name.startswith("."):
            continue
        for filepath in sorted(subdir.glob("*.csv")):
            plans.append({
                "id": filepath.stem.lower().replace("-", "_").replace(" ", "_"),
                "name": _clean_name(filepath.name),
                "filename": f"{subdir.name}/{filepath.name}",
                "category": _derive_category(filepath.name, subdir.name),
                "promptCount": _count_prompts(filepath),
            })

    return {"plans": plans}


@router.get("/{filename:path}")
async def get_test_plan(filename: str):
    """Load a test plan CSV and return its prompts with criteria.

    Supports both flat filenames and subdirectory paths (e.g., "fundamentals/golden-prompts.csv").
    Merges any saved criteria overrides from the database on top of the CSV
    baseline so all users see the latest shared criteria.
    """
    # Sanitize to prevent path traversal (including symlink attacks)
    safe_path = Path(filename)
    if ".." in safe_path.parts:
        raise HTTPException(status_code=400, detail="Invalid filename")
    filepath = (TEST_PLANS_DIR / safe_path).resolve()
    if not filepath.is_relative_to(TEST_PLANS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid filename")
    if not filepath.exists() or not filepath.suffix == ".csv":
        raise HTTPException(status_code=404, detail=f"Test plan not found: {filename}")

    # Fetch saved overrides from DB (prompt_hash → [criteria])
    overrides = await get_overrides(filename)

    prompts = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            prompt_text = row.get("Prompt", "").strip()
            if not prompt_text:
                continue
            # CSV baseline criteria
            criteria = []
            for i in range(1, 5):
                c = row.get(f"Judge-Criteria-{i}", "").strip()
                if c:
                    criteria.append(c)
            if not criteria:
                criteria = [""]

            # Merge DB override if one exists for this prompt
            ph = prompt_hash(prompt_text)
            has_override = ph in overrides
            override_tool = ""
            if has_override:
                override = overrides[ph]
                criteria = override["criteria"]
                override_tool = override.get("expected_tool", "")

            max_turns_raw = row.get("Max-Turns", "").strip()
            unscripted_raw = row.get("Unscripted", "").strip().lower()
            expected_tool = override_tool if has_override and override_tool else row.get("Expected-Tool", "").strip()
            prompt_entry: dict = {
                "prompt": prompt_text,
                "criteria": criteria,
                "expectedTool": expected_tool,
                "hasOverride": has_override,
            }
            if max_turns_raw and max_turns_raw.isdigit() and int(max_turns_raw) > 0:
                prompt_entry["maxTurns"] = int(max_turns_raw)
            file_path_raw = row.get("FilePath", "").strip()
            if file_path_raw and file_path_raw.lower() not in ("", "n", "no", "false", "0"):
                prompt_entry["requiresAttachment"] = True
            if unscripted_raw in ("true", "yes", "y", "1"):
                prompt_entry["isUnscripted"] = True
            prompts.append(prompt_entry)

    return {"filename": filename, "prompts": prompts}
