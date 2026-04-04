"""
Security Plans API Router

Serves the attack catalog for Red Team adversarial testing.
The catalog is loaded from a static JSON file at startup time.
"""
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter()

CATALOG_PATH = Path(__file__).parent.parent.parent / "security_plans" / "catalog.json"


def _load_catalog() -> dict:
    """Load the attack catalog from disk."""
    if not CATALOG_PATH.exists():
        return {"categories": []}
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/catalog")
async def get_catalog():
    """Return the full security attack catalog with all categories and targets."""
    catalog = _load_catalog()
    return catalog


@router.get("/catalog/{category_id}")
async def get_category(category_id: str):
    """Return targets for a specific attack category.

    Args:
        category_id: The category identifier (e.g., 'data_exfiltration').

    Returns:
        The category object with its targets.

    Raises:
        HTTPException 404: If the category_id is not found in the catalog.
    """
    catalog = _load_catalog()
    for category in catalog.get("categories", []):
        if category["id"] == category_id:
            return category
    raise HTTPException(status_code=404, detail=f"Category not found: {category_id}")
