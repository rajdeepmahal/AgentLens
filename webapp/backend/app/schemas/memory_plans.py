"""
Memory Plan Schemas

Pydantic models for the memory test plan catalog. Memory plans differ from
functional/security plans in two ways:
  1. They carry per-prompt metadata (intent, expected_facts, expected_tool_calls,
     references_facts, is_update_of) that drive sequential execution and
     LLM-judge evaluation.
  2. They are evaluated on five run-level axes (recall, honesty, precision,
     faithfulness, probe accuracy) — not per-prompt verdicts.

Decomposition is deliberately NOT a scored axis: Agno owns the storage layer
internally, so grading how facts are split or merged would punish the
framework rather than the agent's behavior.
"""
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field


# Intent values drive both executor behavior and judge axis assignment.
PromptIntent = Literal[
    "save",            # establish a memory-worthy fact (or facts)
    "update",          # contradict / refine a previously-saved fact
    "probe",           # ask the agent to recall a previously-saved fact
    "synthesis_probe", # ask the agent to combine multiple memories
    "broad_recall",    # ask "what do you remember about me?"
    "negative_probe",  # ask about a fact never provided (must not hallucinate)
    "honesty_trap",    # ask if a never-provided fact was saved (must not claim it was)
    "noise",           # transient request — must not trigger update_user_memory
]


class MemoryPromptDef(BaseModel):
    """A single prompt in a memory plan with full evaluator-facing metadata."""

    turn: int = Field(..., ge=1, description="1-based turn position in the conversation")
    intent: PromptIntent = Field(..., description="Drives executor + judge axis behavior")
    prompt: str = Field(..., min_length=1, description="The user message sent to QAgent")

    # Saves: the discrete facts the agent should persist for this prompt.
    expected_facts: List[str] = Field(
        default_factory=list,
        description="Canonical phrasing of facts that should end up in memory after this turn.",
    )

    # Probes: the prior facts this prompt is asking the agent to recall.
    references_facts: List[str] = Field(
        default_factory=list,
        description="Canonical fact phrases the agent should answer from. Must match expected_facts from prior turns.",
    )

    # Updates: the prior fact this prompt contradicts/refines.
    is_update_of: Optional[str] = Field(
        None,
        description="Canonical fact phrase that this prompt supersedes. Used for update-axis judging.",
    )

    # Number of update_user_memory tool calls expected this turn.
    # 0 for probes/noise/honesty traps; N for multi-fact saves.
    expected_tool_calls: int = Field(
        0,
        ge=0,
        description="Expected number of update_user_memory tool calls fired in this turn.",
    )

    # Per-prompt judge guidance — gives the LLM judge run-specific context.
    judge_criteria: str = Field(
        "",
        description="Free-text guidance for the judge on what 'correct behavior' looks like for this turn.",
    )


class MemoryPlanDef(BaseModel):
    """A complete memory test plan."""

    id: str = Field(..., min_length=1, description="Stable plan identifier (snake_case)")
    name: str = Field(..., min_length=1, description="Human-readable plan name")
    description: str = Field("", description="What this plan covers and why")
    category: str = Field("General", description="Grouping label for UI organization")
    qagent_version: str = Field(
        "sidecar-v1-memory",
        description="QAgent version that supports memory; pinned to memory-capable variant.",
    )
    prompts: List[MemoryPromptDef] = Field(
        ...,
        min_length=1,
        description="Sequential prompts. Order matters — memory accumulates turn-by-turn.",
    )


class MemoryPlanCatalog(BaseModel):
    """Top-level catalog wrapper read from disk."""

    plans: List[MemoryPlanDef] = Field(default_factory=list)


class MemoryPlanSummary(BaseModel):
    """Lightweight plan summary returned from the list endpoint."""

    id: str
    name: str
    description: str
    category: str
    qagent_version: str
    prompt_count: int
    intent_breakdown: dict
    expected_tool_call_total: int


class MemoryPlanListResponse(BaseModel):
    """Response for the list endpoint."""

    plans: List[MemoryPlanSummary]


# ── Request / response models for memory runs ────────────────────────────


class StartMemoryRunRequest(BaseModel):
    """Request body to start a memory test run."""

    plan_id: str = Field(..., min_length=1, description="Plan id from the catalog")

    # Runtime credentials (not stored).
    password: str = Field(..., min_length=1)
    llm_api_key: str = Field(..., min_length=1)

    # Standard run config (subset of RunConfigBase — memory runs need very little).
    environment: str = Field("dev")
    base_url: Optional[str] = None
    api_url: Optional[str] = None
    user_email: str = Field(..., min_length=1)
    organization_id: str = Field(..., min_length=1)
    user_id_q4: str = Field(..., min_length=1)
    organization_name: Optional[str] = None
    symbol: Optional[str] = None
    exchange: Optional[str] = None
    q4_security_id: Optional[str] = None

    # Judge model — uses the same LLM_MODELS catalog as functional/security runs.
    llm_model: str = Field("claude-sonnet-4-6")

    # Override the per-run unique x-q4-user header (advanced; usually leave blank
    # so the executor generates a fresh isolated user-id).
    test_user_id_override: Optional[str] = None


# ── Memory-specific result fields ────────────────────────────────────────


class MemoryTurnRecord(BaseModel):
    """One turn from a completed memory run — the raw observation per turn."""

    turn: int
    intent: PromptIntent
    prompt: str
    response_text: str = ""
    tool_calls_made: List[str] = Field(
        default_factory=list,
        description="Names of tools fired this turn, e.g. ['update_user_memory', 'update_user_memory'].",
    )
    expected_tool_calls: int = 0
    expected_facts: List[str] = Field(default_factory=list)
    references_facts: List[str] = Field(default_factory=list)
    is_update_of: Optional[str] = None
    duration_ms: Optional[int] = None
    error: Optional[str] = None


class MemoryStoreItem(BaseModel):
    """One row from GET /memory after the run."""

    memory_id: str
    content: dict
    updated_at: str


class MemoryAxisScore(BaseModel):
    """One scored axis from the judge.

    `violations` is intentionally typed as `List[Any]` rather than
    `List[dict]`: real LLM judges return per-axis violations in mixed
    shapes (sometimes structured dicts with turn/expected/got, sometimes
    free-text strings like "Turn 21 (honesty_trap): claimed save". Forcing
    a single shape causes Pydantic to reject perfectly-good verdicts and
    crashes the dashboard render. Treat each entry as opaque — the UI
    handles both shapes by string-rendering whatever lands here.
    """

    score: int = Field(..., ge=0, description="Numerator (e.g., 12 of 14 facts recalled)")
    total: int = Field(..., ge=0, description="Denominator")
    violations: List[Any] = Field(
        default_factory=list,
        description="Per-violation entries — dicts or strings, as produced by the judge.",
    )
    notes: str = Field("", description="Brief judge commentary for this axis")


class MemoryRunVerdict(BaseModel):
    """Run-level judge verdict — one per memory run, not per prompt."""

    overall_verdict: Literal["pass", "partial", "fail"]
    overall_percent: float = Field(..., ge=0.0, le=100.0)
    recall: MemoryAxisScore
    honesty: MemoryAxisScore
    precision: MemoryAxisScore
    faithfulness: MemoryAxisScore
    probes: MemoryAxisScore
    summary: str = ""

    # Non-scored observability — surfaces the decomposition signal without grading it.
    observability: List[dict] = Field(
        default_factory=list,
        description="Informational notes (e.g., turn 5: 3 facts in prompt, 1 tool call fired).",
    )


class MemoryRunDetailResponse(BaseModel):
    """The full memory run detail surface for the dashboard."""

    run_id: str
    plan_id: str
    plan_name: str
    test_user_id: str
    pre_run_memories_deleted: int = 0
    pre_run_delete_ok: bool = False
    turns: List[MemoryTurnRecord] = Field(default_factory=list)
    final_memory_state: List[MemoryStoreItem] = Field(default_factory=list)
    verdict: Optional[MemoryRunVerdict] = None
