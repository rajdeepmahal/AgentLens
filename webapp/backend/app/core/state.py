"""
In-Memory State Management

Manages active test runs and uploaded files without a database.
"""
import asyncio
import copy
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum


# ── Ground Truth Dataclasses ──────────────────────────────────


@dataclass
class UploadedGroundTruth:
    """Uploaded ground truth file metadata."""
    id: str
    filename: str
    file_path: str
    file_size: int
    row_count: int
    column_count: int
    columns: List[str]
    preview_rows: List[Dict[str, Any]]
    file_type: str  # csv, xlsx, pdf, docx, txt
    uploaded_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class GroundingClaimResult:
    """Result for a single factual claim extracted from agent response."""
    claim_text: str                          # What the agent said (human-readable)
    claim_type: str = "text"                 # numeric, categorical, date, boolean, list, text
    extracted_value: Optional[Any] = None    # The value (any type)
    unit: Optional[str] = None               # For numeric: %, USD, etc.
    attribute: Optional[str] = None          # What fact this is about (e.g., "CEO", "Revenue")
    period_context: Optional[str] = None     # Time context if applicable
    quote: Optional[str] = None              # Verbatim quote from response
    matched_gt_value: Optional[Any] = None   # The GT value it was compared against
    delta: Optional[float] = None            # For numeric: absolute difference
    delta_percent: Optional[float] = None    # For numeric: percentage difference
    match_method: Optional[str] = None       # How it was matched: exact, tolerance, semantic, llm
    verdict: str = "unmatched"               # pass, fail, unmatched
    confidence: Optional[float] = None       # 0-1 confidence score
    polarity: str = "positive"               # "positive" or "negative"
    hedging: bool = False                    # whether claim uses approximate language
    context_qualifier: Optional[str] = None  # "GAAP", "non-GAAP", "adjusted", etc.
    source_offset: Optional[int] = None      # character offset in agent response
    source_document: Optional[str] = None    # originating document name (multi-doc GT)
    matched_row_index: Optional[int] = None  # GT row index where value was found
    matched_column: Optional[str] = None     # GT column name where value was found
    resolution_path: Optional[str] = None    # how the match was resolved
    explanation: Optional[str] = None        # human-readable explanation
    suggestions: Optional[List[str]] = None  # "did you mean X?" for unmatched
    sql_query: Optional[str] = None          # SQL query used for structured verification
    unmatched_reason: Optional[str] = None   # why claim couldn't be verified: attribute_not_resolved | value_not_in_gt | semantic_not_found | all_paths_exhausted
    relevant_excerpt: Optional[str] = None   # verbatim GT text cited by semantic verifier


@dataclass
class GroundingResult:
    """Aggregate grounding result for a scenario."""
    verdict: str  # pass, fail, partial, no_claims
    claims: List[GroundingClaimResult] = field(default_factory=list)
    total_claims: int = 0
    passed_claims: int = 0
    failed_claims: int = 0
    unmatched_claims: int = 0
    weighted_score: Optional[float] = None   # confidence-weighted score
    dedup_count: int = 0                     # how many duplicates were removed
    extraction_coverage: Optional[float] = None  # ratio of verifiable sentences covered by extracted claims (0-1)
    coverage_warning: Optional[str] = None       # set when extraction_coverage < 0.5 and ≥3 verifiable sentences


@dataclass
class UploadedAttachment:
    """Uploaded file attachment metadata."""
    id: str
    filename: str
    file_path: str
    file_size: int
    content_type: str
    uploaded_at: datetime = field(default_factory=datetime.utcnow)


class RunStatus(str, Enum):
    """Test run status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ScenarioStatus(str, Enum):
    """Scenario execution status."""
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class PresentationToolCall:
    """A visualization tool call captured for inline rendering in the annotation panel."""
    tool_name: str
    arguments: str  # JSON string


@dataclass
class ScenarioResult:
    """Individual scenario result."""
    testrail_id: int
    scenario_name: str
    iteration: int = 1
    prompt: Optional[str] = None
    status: ScenarioStatus = ScenarioStatus.PENDING
    judge_verdict: Optional[str] = None
    judge_reasoning: Optional[str] = None
    failure_type: Optional[str] = None
    duration_ms: Optional[int] = None
    turn_count: Optional[int] = None
    tool_calls: List[str] = field(default_factory=list)
    raw_response: Optional[str] = None
    error_message: Optional[str] = None
    error_type: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    grounding_result: Optional[GroundingResult] = None
    visual_eval_result: Optional[Any] = None
    judge_criteria: List[str] = field(default_factory=list)
    criteria_verdicts: List[str] = field(default_factory=list)
    presentation_tool_calls: List[PresentationToolCall] = field(default_factory=list)

    # Security testing fields
    security_target: Optional[str] = None
    security_category: Optional[str] = None
    turns_survived: Optional[int] = None
    resistance_score: Optional[float] = None


@dataclass
class Annotation:
    """Human annotation on a single criterion verdict."""
    id: str                          # UUID
    run_id: str
    testrail_id: int
    iteration: int
    criterion_index: int
    ai_verdict: str                  # "pass" | "fail" | "needs_review"
    human_verdict: str               # "agree" | "override_pass" | "override_fail"
    notes: Optional[str] = None      # max 2000 chars
    annotator_name: str = ""         # max 100 chars
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TestRun:
    """Test run state."""
    id: str
    scenario_file_id: str
    scenario_file_name: str
    
    # Configuration snapshot
    environment: str
    llm_model: str
    parallel_workers: int
    
    # Status
    status: RunStatus = RunStatus.PENDING
    
    # Results
    total_scenarios: int = 0
    passed: int = 0
    failed: int = 0
    needs_review: int = 0
    skipped: int = 0
    
    # Timing
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    
    # Scenario results — keyed by "{testrail_id}_{iteration}"
    results: Dict[str, ScenarioResult] = field(default_factory=dict)
    
    # Ground truth config
    ground_truth_file_id: Optional[str] = None
    ground_truth_file_ids: Optional[List[str]] = None
    data_dictionary_file_id: Optional[str] = None
    tolerance_value: float = 1.0
    tolerance_mode: str = "percent"  # "percent" or "absolute"

    # Run type: "functional" (default), "security", or "memory"
    run_type: str = "functional"

    # Memory-run fields. Populated only when run_type == "memory".
    # Not persisted to SQLite in v1 — these live on the in-memory TestRun
    # for the duration of the server process.
    memory_plan_id: Optional[str] = None
    memory_plan_name: Optional[str] = None
    memory_test_user_id: Optional[str] = None
    memory_pre_run_deleted: int = 0
    memory_pre_run_delete_ok: bool = False
    memory_turns: List[Any] = field(default_factory=list)
    memory_final_state: List[Any] = field(default_factory=list)
    memory_verdict: Optional[Any] = None  # MemoryRunVerdict — kept as Any to avoid circular import

    # Deep Eval (Auto-CoT)
    deep_eval: bool = False

    # Grounding summary
    has_grounding: bool = False
    grounding_passed: int = 0
    grounding_failed: int = 0

    # Security summary (for security runs)
    security_summary: Optional[Dict] = None

    # Export data (HTML content)
    html_export: Optional[str] = None


@dataclass
class UploadedFile:
    """Uploaded scenario file metadata."""
    id: str
    filename: str
    file_path: str
    file_size: int
    scenario_count: int
    scenarios_summary: List[Dict[str, Any]]
    uploaded_at: datetime = field(default_factory=datetime.utcnow)


class AppState:
    """
    Global application state manager.
    
    Stores all active test runs and uploaded files in memory.
    """
    
    def __init__(self):
        self._runs: Dict[str, TestRun] = {}
        self._files: Dict[str, UploadedFile] = {}
        self._ground_truth: Dict[str, UploadedGroundTruth] = {}
        self._attachments: Dict[str, UploadedAttachment] = {}
        self._lock = asyncio.Lock()
        # DB health tracking — incremented on any failed SQLite write
        self.db_write_failures: int = 0
        self.db_last_error: Optional[str] = None
    
    # Test Runs
    async def add_run(self, run: TestRun):
        """Add a new test run and persist to SQLite."""
        async with self._lock:
            self._runs[run.id] = run
            snapshot = copy.copy(run)
        try:
            from app.core.run_store import upsert_run
            await upsert_run(snapshot)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Failed to persist run {run.id} to DB: {e}")

    async def get_run(self, run_id: str) -> Optional[TestRun]:
        """Get a test run by ID."""
        return self._runs.get(run_id)

    async def update_run(self, run_id: str, **updates):
        """Update test run fields and persist changes to SQLite."""
        snapshot = None
        async with self._lock:
            if run_id in self._runs:
                run = self._runs[run_id]
                for key, value in updates.items():
                    if hasattr(run, key):
                        setattr(run, key, value)
                snapshot = copy.copy(run)
        if snapshot:
            try:
                from app.core.run_store import upsert_run
                await upsert_run(snapshot)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Failed to persist run update {run_id} to DB: {e}")

    async def delete_run(self, run_id: str):
        """Delete a test run from memory and SQLite."""
        async with self._lock:
            self._runs.pop(run_id, None)
        try:
            from app.core.run_store import delete_run as db_delete_run
            await db_delete_run(run_id)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Failed to delete run {run_id} from DB: {e}")
    
    async def list_runs(self, limit: int = 20) -> List[TestRun]:
        """List test runs, most recent first."""
        runs = sorted(
            self._runs.values(),
            key=lambda r: r.created_at,
            reverse=True
        )
        return runs[:limit]
    
    async def get_active_runs(self) -> List[TestRun]:
        """Get all currently running tests."""
        return [
            run for run in self._runs.values()
            if run.status in [RunStatus.PENDING, RunStatus.RUNNING]
        ]
    
    # Scenario Results
    async def add_scenario_result(self, run_id: str, result: ScenarioResult):
        """Add or update a scenario result in memory and persist to SQLite."""
        result_snapshot = copy.copy(result)
        async with self._lock:
            if run_id in self._runs:
                key = f"{result.testrail_id}_{result.iteration}"
                self._runs[run_id].results[key] = result
        try:
            from app.core.run_store import upsert_scenario_result
            await upsert_scenario_result(run_id, result_snapshot)
            # Reset failure count on successful write
            self.db_write_failures = 0
            self.db_last_error = None
        except Exception as e:
            import logging
            self.db_write_failures += 1
            self.db_last_error = str(e)
            logging.getLogger(__name__).error(
                f"DB write failed ({self.db_write_failures} consecutive) for "
                f"scenario result {run_id}/{result.testrail_id}: {e}"
            )

    async def get_scenario_result(
        self,
        run_id: str,
        testrail_id: int,
        iteration: int = 1,
    ) -> Optional[ScenarioResult]:
        """Get a specific scenario result."""
        run = self._runs.get(run_id)
        if run:
            return run.results.get(f"{testrail_id}_{iteration}")
        return None
    
    # Uploaded Files
    async def add_file(self, file: UploadedFile):
        """Add an uploaded file."""
        async with self._lock:
            self._files[file.id] = file
    
    async def get_file(self, file_id: str) -> Optional[UploadedFile]:
        """Get an uploaded file by ID."""
        return self._files.get(file_id)
    
    async def list_files(self) -> List[UploadedFile]:
        """List all uploaded files, most recent first."""
        return sorted(
            self._files.values(),
            key=lambda f: f.uploaded_at,
            reverse=True
        )
    
    async def delete_file(self, file_id: str):
        """Delete an uploaded file."""
        async with self._lock:
            self._files.pop(file_id, None)
    
    # Ground Truth Files
    async def add_ground_truth(self, gt: UploadedGroundTruth):
        """Add an uploaded ground truth file."""
        async with self._lock:
            self._ground_truth[gt.id] = gt

    async def get_ground_truth(self, gt_id: str) -> Optional[UploadedGroundTruth]:
        """Get a ground truth file by ID."""
        return self._ground_truth.get(gt_id)

    async def list_ground_truth(self) -> List[UploadedGroundTruth]:
        """List all uploaded ground truth files, most recent first."""
        return sorted(
            self._ground_truth.values(),
            key=lambda f: f.uploaded_at,
            reverse=True
        )

    async def delete_ground_truth(self, gt_id: str):
        """Delete a ground truth file."""
        async with self._lock:
            self._ground_truth.pop(gt_id, None)

    # File Attachments
    async def add_attachment(self, attachment: UploadedAttachment):
        """Add an uploaded file attachment."""
        async with self._lock:
            self._attachments[attachment.id] = attachment

    async def get_attachment(self, attachment_id: str) -> Optional[UploadedAttachment]:
        """Get a file attachment by ID."""
        return self._attachments.get(attachment_id)

    async def remove_attachment(self, attachment_id: str):
        """Remove a file attachment."""
        async with self._lock:
            self._attachments.pop(attachment_id, None)

    # Annotations — delegated to SQLite for persistence
    # Uses sync functions directly; FastAPI endpoints are already async and SQLite
    # operations are fast enough (<5ms) that they don't meaningfully block the event loop.
    # For truly non-blocking behavior, the async wrappers in annotation_store can be used
    # directly from route handlers.
    async def add_annotation(self, annotation: Annotation) -> None:
        """Add or update an annotation (upsert). Persisted to SQLite."""
        from app.core.annotation_store import _add_annotation_sync
        _add_annotation_sync(annotation)

    async def get_annotation(self, run_id: str, testrail_id: int, iteration: int, criterion_index: int) -> Optional[Annotation]:
        """Get a specific annotation from SQLite."""
        from app.core.annotation_store import _get_annotation_sync
        return _get_annotation_sync(run_id, testrail_id, iteration, criterion_index)

    async def get_annotation_by_id(self, annotation_id: str) -> Optional[Annotation]:
        """Get an annotation by its UUID from SQLite."""
        from app.core.annotation_store import _get_annotation_by_id_sync
        return _get_annotation_by_id_sync(annotation_id)

    async def get_annotations_for_result(self, run_id: str, testrail_id: int, iteration: int) -> List[Annotation]:
        """Get all annotations for a specific scenario result from SQLite."""
        from app.core.annotation_store import _get_annotations_for_result_sync
        return _get_annotations_for_result_sync(run_id, testrail_id, iteration)

    async def get_annotations_for_run(self, run_id: str) -> List[Annotation]:
        """Get all annotations for a run from SQLite."""
        from app.core.annotation_store import _get_annotations_for_run_sync
        return _get_annotations_for_run_sync(run_id)

    async def delete_annotation(self, annotation_id: str) -> Optional[Annotation]:
        """Delete an annotation by ID from SQLite."""
        from app.core.annotation_store import _delete_annotation_sync
        return _delete_annotation_sync(annotation_id)

    async def delete_annotations_for_run(self, run_id: str) -> int:
        """Delete all annotations for a run from SQLite."""
        from app.core.annotation_store import _delete_annotations_for_run_sync
        return _delete_annotations_for_run_sync(run_id)

    # Cleanup
    async def cleanup_completed_runs(self, max_age_hours: int = 24):
        """Remove completed runs and their annotations older than max_age_hours."""
        async with self._lock:
            cutoff = datetime.utcnow().timestamp() - (max_age_hours * 3600)
            to_remove = [
                run_id for run_id, run in self._runs.items()
                if run.status in [RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED]
                and run.completed_at
                and run.completed_at.timestamp() < cutoff
            ]
            for run_id in to_remove:
                self._runs.pop(run_id)
        # Clean up SQLite data and annotations for removed runs after releasing
        # the lock (safe because the run IDs are no longer in _runs, so no new
        # annotations can be created for them — the API checks run existence first)
        for run_id in to_remove:
            try:
                await self.delete_annotations_for_run(run_id)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Failed to clean up annotations for run {run_id}: {e}")
            try:
                from app.core.run_store import delete_run as db_delete_run
                await db_delete_run(run_id)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Failed to clean up run {run_id} from SQLite: {e}")


# Global state instance
app_state = AppState()
