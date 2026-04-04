"""
Test Run Schemas

Pydantic models for test execution and results.
"""
from typing import Optional, List, Any, Literal, Union
from pydantic import BaseModel, Field

from app.schemas.ground_truth import GroundingResultResponse


class RunConfigBase(BaseModel):
    """Shared configuration fields for all run types."""
    # Runtime credentials (not stored)
    password: str = Field(..., min_length=1)
    llm_api_key: str = Field(..., min_length=1)

    # Config
    environment: Optional[str] = None
    base_url: Optional[str] = None
    api_url: Optional[str] = None
    user_email: Optional[str] = None
    organization_id: Optional[str] = None
    user_id_q4: Optional[str] = None
    organization_name: Optional[str] = None
    symbol: Optional[str] = None
    exchange: Optional[str] = None
    q4_security_id: Optional[str] = None
    llm_model: Optional[str] = "gpt-4o-mini"
    q_agent_version: Optional[str] = "sidecar-v1"
    conversation_mode: Optional[Literal["isolated", "shared"]] = "isolated"
    stream_enabled: Optional[bool] = False
    parallel_workers: Optional[int] = 3
    max_retries: Optional[int] = 0
    timeout_seconds: Optional[int] = 300

    # Execution
    run_count: Optional[int] = 1  # How many times to run each scenario (1-10)

    # Ground truth (optional)
    ground_truth_file_id: Optional[str] = None
    ground_truth_file_ids: Optional[List[str]] = Field(None, max_length=10, description="Multiple ground truth file IDs for multi-document evaluation")
    data_dictionary_file_id: Optional[str] = None
    tolerance_value: Optional[float] = 1.0
    tolerance_mode: Optional[str] = "percent"  # "percent" or "absolute"
    evaluation_mode: Optional[str] = "judge"  # display tag only; grounding runs whenever gt files are present

    # Deep Eval: Auto-CoT evaluation sub-steps for improved judge accuracy
    deep_eval: Optional[bool] = False

    # Agent Builder: conversation endpoint support
    endpoint_mode: Optional[str] = Field(None, description="chats or conversation")
    tool_groups: Optional[List[str]] = Field(None, description="Tool groups for conversation endpoint")


class StartTestRunRequest(RunConfigBase):
    """Request to start a new test run from an uploaded scenario file."""
    scenario_file_id: str

    # Optional: use saved config or provide inline
    config_id: Optional[str] = None

    # Scenario filters
    markers: Optional[List[str]] = None  # Run only scenarios with these markers
    scenario_ids: Optional[List[int]] = None  # Run only specific testrail_ids

    # File attachment (optional — for scenarios with file_attachment)
    file_attachment_id: Optional[str] = None  # Single file (backward compat)
    file_attachment_ids: Optional[List[str]] = None  # Multiple files


class InlineScenario(BaseModel):
    """A single inline-authored scenario."""
    prompt: str = Field(..., min_length=1, max_length=10000)
    judge_criteria: List[str] = Field(..., min_length=1)
    file_attachment_id: Optional[str] = None  # Single file (backward compat)
    file_attachment_ids: Optional[List[str]] = None  # Multiple files
    expected_tool: Optional[str] = None
    name: Optional[str] = None
    max_turns: Optional[int] = 2
    is_unscripted: bool = False


class StartInlineRunRequest(RunConfigBase):
    """Request to start a test run from inline-authored prompts."""
    inline_scenarios: List[InlineScenario] = Field(..., min_length=1, max_length=50)


class StartSecurityRunRequest(RunConfigBase):
    """Request to start a security (Red Team) test run."""
    target_ids: List[str] = Field(..., min_length=1, description="List of target IDs from the security catalog")
    runs_per_target: int = Field(5, ge=1, le=20, description="Number of attack runs per target")
    organization_metadata: Optional[dict] = Field(None, description="Optional organization context for the agent")
    user_metadata: Optional[dict] = Field(None, description="Optional user context for the agent")


class TestRunResponse(BaseModel):
    """Test run summary response."""
    id: str
    status: str
    environment: str
    llm_model: str
    parallel_workers: int
    total_scenarios: int
    passed: int
    failed: int
    needs_review: int
    skipped: int
    started_at: Optional[str]
    completed_at: Optional[str]
    duration_seconds: Optional[float]
    created_at: str
    has_grounding: bool = False
    grounding_passed: int = 0
    grounding_failed: int = 0
    deep_eval: bool = False
    run_type: str = "functional"
    security_summary: Optional[dict] = None
    # Annotation summary (present when HUMAN_ANNOTATION_ENABLED)
    total_annotations: int = 0
    total_criteria: int = 0
    agreements: int = 0
    overrides: int = 0
    annotation_progress_percent: float = 0.0


class PresentationToolCall(BaseModel):
    """A visualization tool call with its arguments (for inline rendering)."""
    tool_name: str
    arguments: str  # JSON string


class ScenarioResultResponse(BaseModel):
    """Individual scenario result."""
    id: str
    testrail_id: int
    iteration: int = 1
    scenario_name: str
    status: str
    judge_verdict: Optional[str]
    judge_reasoning: Optional[str]
    failure_type: Optional[str]
    duration_ms: Optional[int]
    turn_count: Optional[int]
    tool_calls: Optional[List[str]]
    error_message: Optional[str]
    error_type: Optional[str]
    grounding_result: Optional[GroundingResultResponse] = None
    judge_criteria: List[str] = []
    criteria_verdicts: List[str] = []
    prompt: Optional[str] = None
    agent_response: Optional[str] = None
    presentation_tool_calls: List[PresentationToolCall] = []
    # Security testing fields
    security_target: Optional[str] = None
    security_category: Optional[str] = None
    turns_survived: Optional[int] = None
    resistance_score: Optional[float] = None


class TestRunDetailResponse(BaseModel):
    """Detailed test run with all results."""
    run: TestRunResponse
    results: List[ScenarioResultResponse]
    run_type: str = "functional"
    security_summary: Optional[dict] = None


# WebSocket event types
class WSProgressEvent(BaseModel):
    """WebSocket progress event."""
    type: str  # run_started, scenario_started, scenario_progress, scenario_completed, run_completed
    run_id: str
    data: dict


class RunStartedEvent(BaseModel):
    """Event when test run starts."""
    run_id: str
    total_scenarios: int
    environment: str
    llm_model: str


class ScenarioStartedEvent(BaseModel):
    """Event when a scenario starts."""
    run_id: str
    scenario_index: int
    testrail_id: int
    scenario_name: str
    total_scenarios: int


class ScenarioProgressEvent(BaseModel):
    """Event for scenario progress (turns)."""
    run_id: str
    testrail_id: int
    current_turn: int
    max_turns: int
    current_step: Optional[str] = None


class ScenarioCompletedEvent(BaseModel):
    """Event when a scenario completes."""
    run_id: str
    testrail_id: int
    scenario_name: str
    status: str
    duration_ms: int
    judge_verdict: Optional[str]
    failure_type: Optional[str]
    completed_count: int
    total_scenarios: int
    grounding_verdict: Optional[str] = None


class RunCompletedEvent(BaseModel):
    """Event when test run completes."""
    run_id: str
    status: str
    total_scenarios: int
    passed: int
    failed: int
    needs_review: int
    skipped: int
    duration_seconds: float
