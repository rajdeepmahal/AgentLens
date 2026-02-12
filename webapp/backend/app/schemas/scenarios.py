"""
Scenario Schemas

Pydantic models for scenario file upload and validation.
"""
from typing import List, Optional, Any
from pydantic import BaseModel, Field


class ScenarioSummary(BaseModel):
    """Summary of a single scenario."""
    testrail_id: int
    name: str
    description: str
    markers: List[str]
    max_turns: int
    is_unscripted: bool = False
    has_file_attachment: bool = False


class ValidationError(BaseModel):
    """Single validation error."""
    scenario_index: int
    scenario_name: Optional[str] = None
    field: Optional[str] = None
    message: str
    line_number: Optional[int] = None


class ValidationWarning(BaseModel):
    """Single validation warning."""
    scenario_index: Optional[int] = None
    scenario_name: Optional[str] = None
    message: str


class ValidationResult(BaseModel):
    """Result of YAML validation."""
    valid: bool
    scenario_count: int = 0
    errors: List[ValidationError] = []
    warnings: List[ValidationWarning] = []
    scenarios: List[ScenarioSummary] = []


class ScenarioFileResponse(BaseModel):
    """Response after successful file upload."""
    id: str
    filename: str
    scenario_count: int
    scenarios: List[ScenarioSummary]
    uploaded_at: str


class ScenarioFileListItem(BaseModel):
    """Item in scenario file list."""
    id: str
    filename: str
    scenario_count: int
    uploaded_at: str
