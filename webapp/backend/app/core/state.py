"""
In-Memory State Management

Manages active test runs and uploaded files without a database.
"""
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum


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
class ScenarioResult:
    """Individual scenario result."""
    testrail_id: int
    scenario_name: str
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
    
    # Scenario results
    results: Dict[int, ScenarioResult] = field(default_factory=dict)
    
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
        self._lock = asyncio.Lock()
    
    # Test Runs
    async def add_run(self, run: TestRun):
        """Add a new test run."""
        async with self._lock:
            self._runs[run.id] = run
    
    async def get_run(self, run_id: str) -> Optional[TestRun]:
        """Get a test run by ID."""
        return self._runs.get(run_id)
    
    async def update_run(self, run_id: str, **updates):
        """Update test run fields."""
        async with self._lock:
            if run_id in self._runs:
                run = self._runs[run_id]
                for key, value in updates.items():
                    if hasattr(run, key):
                        setattr(run, key, value)
    
    async def delete_run(self, run_id: str):
        """Delete a test run."""
        async with self._lock:
            self._runs.pop(run_id, None)
    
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
        """Add or update a scenario result."""
        async with self._lock:
            if run_id in self._runs:
                self._runs[run_id].results[result.testrail_id] = result
    
    async def get_scenario_result(
        self, 
        run_id: str, 
        testrail_id: int
    ) -> Optional[ScenarioResult]:
        """Get a specific scenario result."""
        run = self._runs.get(run_id)
        if run:
            return run.results.get(testrail_id)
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
    
    # Cleanup
    async def cleanup_completed_runs(self, max_age_hours: int = 24):
        """Remove completed runs older than max_age_hours."""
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


# Global state instance
app_state = AppState()
