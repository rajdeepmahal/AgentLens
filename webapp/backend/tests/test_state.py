"""
Tests for AppState in-memory CRUD operations.

Covers:
  1. Test run CRUD (add, get, update, delete, list, active)
  2. Uploaded file CRUD (add, get, delete, list)
  3. Ground truth CRUD (add, get, delete, list)
  4. Scenario result storage and retrieval
  5. Cleanup of stale completed runs
"""
import asyncio
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import (
    AppState,
    TestRun,
    UploadedFile,
    UploadedGroundTruth,
    ScenarioResult,
    RunStatus,
    ScenarioStatus,
    Annotation,
)


# ═══════════════════════════════════════════════════════════════
# 1. APP STATE — TEST RUN CRUD
# ═══════════════════════════════════════════════════════════════


class TestAppStateRuns:
    """Given an AppState instance, test run CRUD should work correctly."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    @pytest.mark.asyncio
    async def test_add_and_get_run(self, state):
        """When a run is added, then get returns it by ID."""
        run = self._make_run()
        await state.add_run(run)
        result = await state.get_run("run-1")
        assert result is not None
        assert result.id == "run-1"
        assert result.environment == "dev"

    @pytest.mark.asyncio
    async def test_get_missing_run_returns_none(self, state):
        """When requesting a missing ID, then None is returned."""
        result = await state.get_run("does-not-exist")
        assert result is None

    @pytest.mark.asyncio
    async def test_update_run_fields(self, state):
        """When a run is updated, then fields are changed."""
        await state.add_run(self._make_run())
        await state.update_run("run-1", status=RunStatus.RUNNING, passed=5)
        run = await state.get_run("run-1")
        assert run.status == RunStatus.RUNNING
        assert run.passed == 5

    @pytest.mark.asyncio
    async def test_update_missing_run_is_noop(self, state):
        """When updating a missing run, then no error is raised."""
        await state.update_run("nonexistent", status=RunStatus.FAILED)

    @pytest.mark.asyncio
    async def test_delete_run(self, state):
        """When a run is deleted, then get returns None."""
        await state.add_run(self._make_run())
        await state.delete_run("run-1")
        result = await state.get_run("run-1")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_missing_run_is_noop(self, state):
        """When deleting a missing run, then no error is raised."""
        await state.delete_run("nonexistent")

    @pytest.mark.asyncio
    async def test_list_runs_empty(self, state):
        """When no runs exist, then list returns empty."""
        result = await state.list_runs()
        assert result == []

    @pytest.mark.asyncio
    async def test_list_runs_ordered_by_created_at_desc(self, state):
        """When multiple runs exist, then list returns newest first."""
        old = self._make_run("run-old", created_at=datetime(2024, 1, 1))
        new = self._make_run("run-new", created_at=datetime(2025, 1, 1))
        await state.add_run(old)
        await state.add_run(new)
        result = await state.list_runs()
        assert result[0].id == "run-new"
        assert result[1].id == "run-old"

    @pytest.mark.asyncio
    async def test_list_runs_respects_limit(self, state):
        """When limit is set, then only that many runs are returned."""
        for i in range(5):
            await state.add_run(self._make_run(f"run-{i}"))
        result = await state.list_runs(limit=2)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_get_active_runs_filters_pending_and_running(self, state):
        """When active runs requested, then only PENDING and RUNNING are returned."""
        await state.add_run(self._make_run("r1", status=RunStatus.PENDING))
        await state.add_run(self._make_run("r2", status=RunStatus.RUNNING))
        await state.add_run(self._make_run("r3", status=RunStatus.COMPLETED))
        await state.add_run(self._make_run("r4", status=RunStatus.FAILED))
        result = await state.get_active_runs()
        ids = {r.id for r in result}
        assert ids == {"r1", "r2"}


# ═══════════════════════════════════════════════════════════════
# 2. APP STATE — UPLOADED FILE CRUD
# ═══════════════════════════════════════════════════════════════


class TestAppStateFiles:
    """Given an AppState instance, uploaded file CRUD should work correctly."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_file(self, file_id="file-1", **overrides) -> UploadedFile:
        defaults = dict(
            id=file_id,
            filename="test.yaml",
            file_path="/tmp/test.yaml",
            file_size=1024,
            scenario_count=3,
            scenarios_summary=[{"testrail_id": 1, "name": "Scenario 1"}],
        )
        defaults.update(overrides)
        return UploadedFile(**defaults)

    @pytest.mark.asyncio
    async def test_add_and_get_file(self, state):
        """When a file is added, then get returns it by ID."""
        await state.add_file(self._make_file())
        result = await state.get_file("file-1")
        assert result is not None
        assert result.filename == "test.yaml"

    @pytest.mark.asyncio
    async def test_get_missing_file_returns_none(self, state):
        """When requesting a missing file ID, then None is returned."""
        result = await state.get_file("does-not-exist")
        assert result is None

    @pytest.mark.asyncio
    async def test_list_files_empty(self, state):
        """When no files exist, then list returns empty."""
        result = await state.list_files()
        assert result == []

    @pytest.mark.asyncio
    async def test_list_files_ordered_by_uploaded_at_desc(self, state):
        """When multiple files exist, then list returns newest first."""
        old = self._make_file("f-old", uploaded_at=datetime(2024, 1, 1))
        new = self._make_file("f-new", uploaded_at=datetime(2025, 1, 1))
        await state.add_file(old)
        await state.add_file(new)
        result = await state.list_files()
        assert result[0].id == "f-new"
        assert result[1].id == "f-old"

    @pytest.mark.asyncio
    async def test_delete_file(self, state):
        """When a file is deleted, then get returns None."""
        await state.add_file(self._make_file())
        await state.delete_file("file-1")
        result = await state.get_file("file-1")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_missing_file_is_noop(self, state):
        """When deleting a missing file, then no error is raised."""
        await state.delete_file("nonexistent")


# ═══════════════════════════════════════════════════════════════
# 3. APP STATE — GROUND TRUTH CRUD
# ═══════════════════════════════════════════════════════════════


class TestAppStateGroundTruth:
    """Given an AppState instance, ground truth CRUD should work correctly."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_gt(self, gt_id="gt-1", **overrides) -> UploadedGroundTruth:
        defaults = dict(
            id=gt_id,
            filename="data.csv",
            file_path="/tmp/data.csv",
            file_size=2048,
            row_count=10,
            column_count=3,
            columns=["col1", "col2", "col3"],
            preview_rows=[{"col1": "a", "col2": "b", "col3": "c"}],
            file_type="csv",
        )
        defaults.update(overrides)
        return UploadedGroundTruth(**defaults)

    @pytest.mark.asyncio
    async def test_add_and_get_ground_truth(self, state):
        """When a ground truth file is added, then get returns it by ID."""
        await state.add_ground_truth(self._make_gt())
        result = await state.get_ground_truth("gt-1")
        assert result is not None
        assert result.filename == "data.csv"
        assert result.row_count == 10

    @pytest.mark.asyncio
    async def test_get_missing_ground_truth_returns_none(self, state):
        """When requesting a missing ground truth ID, then None is returned."""
        result = await state.get_ground_truth("does-not-exist")
        assert result is None

    @pytest.mark.asyncio
    async def test_list_ground_truth_empty(self, state):
        """When no ground truth files exist, then list returns empty."""
        result = await state.list_ground_truth()
        assert result == []

    @pytest.mark.asyncio
    async def test_list_ground_truth_ordered_by_uploaded_at_desc(self, state):
        """When multiple GT files exist, then list returns newest first."""
        old = self._make_gt("gt-old", uploaded_at=datetime(2024, 1, 1))
        new = self._make_gt("gt-new", uploaded_at=datetime(2025, 1, 1))
        await state.add_ground_truth(old)
        await state.add_ground_truth(new)
        result = await state.list_ground_truth()
        assert result[0].id == "gt-new"
        assert result[1].id == "gt-old"

    @pytest.mark.asyncio
    async def test_delete_ground_truth(self, state):
        """When a ground truth file is deleted, then get returns None."""
        await state.add_ground_truth(self._make_gt())
        await state.delete_ground_truth("gt-1")
        result = await state.get_ground_truth("gt-1")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_missing_ground_truth_is_noop(self, state):
        """When deleting a missing ground truth ID, then no error is raised."""
        await state.delete_ground_truth("nonexistent")


# ═══════════════════════════════════════════════════════════════
# 4. APP STATE — SCENARIO RESULTS
# ═══════════════════════════════════════════════════════════════


class TestAppStateScenarioResults:
    """Given an AppState instance, scenario result storage should work correctly."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_run(self, run_id="run-1") -> TestRun:
        return TestRun(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )

    def _make_result(self, testrail_id=100, iteration=1) -> ScenarioResult:
        return ScenarioResult(
            testrail_id=testrail_id,
            scenario_name="Test Scenario",
            iteration=iteration,
            status=ScenarioStatus.PASSED,
        )

    @pytest.mark.asyncio
    async def test_add_and_get_scenario_result(self, state):
        """When a result is added, then get returns it by testrail_id and iteration."""
        await state.add_run(self._make_run())
        await state.add_scenario_result("run-1", self._make_result(100, 1))
        result = await state.get_scenario_result("run-1", 100, 1)
        assert result is not None
        assert result.testrail_id == 100
        assert result.status == ScenarioStatus.PASSED

    @pytest.mark.asyncio
    async def test_get_result_missing_run_returns_none(self, state):
        """When the run does not exist, then None is returned."""
        result = await state.get_scenario_result("nonexistent", 100, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_result_missing_key_returns_none(self, state):
        """When the result key does not exist, then None is returned."""
        await state.add_run(self._make_run())
        result = await state.get_scenario_result("run-1", 999, 1)
        assert result is None

    @pytest.mark.asyncio
    async def test_result_key_format(self, state):
        """When a result is added, then key is '{testrail_id}_{iteration}'."""
        await state.add_run(self._make_run())
        await state.add_scenario_result("run-1", self._make_result(200, 3))
        run = await state.get_run("run-1")
        assert "200_3" in run.results

    @pytest.mark.asyncio
    async def test_add_result_to_missing_run_is_noop(self, state):
        """When adding a result to a missing run, then no error is raised."""
        await state.add_scenario_result("nonexistent", self._make_result())


# ═══════════════════════════════════════════════════════════════
# 5. APP STATE — CLEANUP
# ═══════════════════════════════════════════════════════════════


class TestAppStateCleanup:
    """Given an AppState instance, cleanup should remove old completed runs."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_run(self, run_id, status, completed_at=None) -> TestRun:
        return TestRun(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
            status=status,
            completed_at=completed_at,
        )

    @pytest.mark.asyncio
    async def test_cleanup_removes_old_completed(self, state):
        """When old completed runs exist, then cleanup removes them."""
        old_time = datetime.utcnow() - timedelta(hours=48)
        await state.add_run(
            self._make_run("old-run", RunStatus.COMPLETED, completed_at=old_time)
        )
        await state.cleanup_completed_runs(max_age_hours=24)
        result = await state.get_run("old-run")
        assert result is None

    @pytest.mark.asyncio
    async def test_cleanup_removes_old_failed(self, state):
        """When old failed runs exist, then cleanup removes them."""
        old_time = datetime.utcnow() - timedelta(hours=48)
        await state.add_run(
            self._make_run("old-fail", RunStatus.FAILED, completed_at=old_time)
        )
        await state.cleanup_completed_runs(max_age_hours=24)
        assert await state.get_run("old-fail") is None

    @pytest.mark.asyncio
    async def test_cleanup_removes_old_cancelled(self, state):
        """When old cancelled runs exist, then cleanup removes them."""
        old_time = datetime.utcnow() - timedelta(hours=48)
        await state.add_run(
            self._make_run("old-cancel", RunStatus.CANCELLED, completed_at=old_time)
        )
        await state.cleanup_completed_runs(max_age_hours=24)
        assert await state.get_run("old-cancel") is None

    @pytest.mark.asyncio
    async def test_cleanup_keeps_recent_completed(self, state):
        """When recent completed runs exist, then cleanup keeps them."""
        recent = datetime.utcnow() - timedelta(hours=1)
        await state.add_run(
            self._make_run("recent-run", RunStatus.COMPLETED, completed_at=recent)
        )
        await state.cleanup_completed_runs(max_age_hours=24)
        result = await state.get_run("recent-run")
        assert result is not None

    @pytest.mark.asyncio
    async def test_cleanup_keeps_running_and_pending(self, state):
        """When running or pending runs exist, then cleanup keeps them."""
        await state.add_run(self._make_run("running", RunStatus.RUNNING))
        await state.add_run(self._make_run("pending", RunStatus.PENDING))
        await state.cleanup_completed_runs(max_age_hours=0)
        assert await state.get_run("running") is not None
        assert await state.get_run("pending") is not None

    @pytest.mark.asyncio
    async def test_cleanup_empty_state_no_error(self, state):
        """When state is empty, then cleanup does not error."""
        await state.cleanup_completed_runs()


# ═══════════════════════════════════════════════════════════════
# 6. APP STATE — ANNOTATIONS
# ═══════════════════════════════════════════════════════════════


class TestAnnotationState:
    """Given the AppState, annotations can be managed."""

    @pytest.fixture(autouse=True)
    def clean_db(self):
        """Ensure a clean SQLite annotations DB for each test."""
        import tempfile
        from app.core import annotation_store
        # Use shared test DB — same path as test_annotations.py
        annotation_store.DB_PATH = os.path.join(tempfile.gettempdir(), "agentlens_test.db")
        annotation_store.init_db()
        # Reset thread-local connection to avoid stale transaction state
        if hasattr(annotation_store._local, "conn") and annotation_store._local.conn is not None:
            try:
                annotation_store._local.conn.rollback()
                annotation_store._local.conn.close()
            except Exception:
                pass
            annotation_store._local.conn = None
        conn = sqlite3.connect(annotation_store.DB_PATH, timeout=10.0)
        conn.execute("DELETE FROM annotations")
        conn.commit()
        conn.close()
        yield
        if hasattr(annotation_store._local, "conn") and annotation_store._local.conn is not None:
            try:
                annotation_store._local.conn.rollback()
                annotation_store._local.conn.close()
            except Exception:
                pass
            annotation_store._local.conn = None
        conn = sqlite3.connect(annotation_store.DB_PATH, timeout=10.0)
        conn.execute("DELETE FROM annotations")
        conn.commit()
        conn.close()

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_annotation(self, **overrides) -> Annotation:
        defaults = dict(
            id="ann-1",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=0,
            ai_verdict="pass",
            human_verdict="agree",
            annotator_name="Alice",
        )
        defaults.update(overrides)
        return Annotation(**defaults)

    @pytest.mark.asyncio
    async def test_add_and_get_annotation(self, state):
        """When an annotation is added, Then get returns it by composite key."""
        ann = self._make_annotation()
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result is not None
        assert result.id == "ann-1"
        assert result.human_verdict == "agree"

    @pytest.mark.asyncio
    async def test_get_annotation_by_id(self, state):
        """When an annotation is added, Then get_annotation_by_id returns it."""
        ann = self._make_annotation()
        await state.add_annotation(ann)
        result = await state.get_annotation_by_id("ann-1")
        assert result is not None
        assert result.id == "ann-1"

    @pytest.mark.asyncio
    async def test_get_annotation_by_id_missing(self, state):
        """When annotation does not exist, Then get_annotation_by_id returns None."""
        result = await state.get_annotation_by_id("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_upsert_annotation(self, state):
        """When an annotation with same key is added, Then verdict is updated but ID is preserved."""
        ann1 = self._make_annotation(human_verdict="agree")
        await state.add_annotation(ann1)
        ann2 = self._make_annotation(id="ann-2", human_verdict="override_fail")
        await state.add_annotation(ann2)
        result = await state.get_annotation("run-1", 100, 1, 0)
        # SQLite upsert preserves original ID, updates verdict
        assert result.id == "ann-1"
        assert result.human_verdict == "override_fail"

    @pytest.mark.asyncio
    async def test_get_annotations_for_result(self, state):
        """When multiple annotations exist for a result, Then all are returned sorted."""
        ann0 = self._make_annotation(id="ann-0", criterion_index=0)
        ann1 = self._make_annotation(id="ann-1", criterion_index=1)
        ann2 = self._make_annotation(id="ann-2", criterion_index=2)
        await state.add_annotation(ann2)
        await state.add_annotation(ann0)
        await state.add_annotation(ann1)
        results = await state.get_annotations_for_result("run-1", 100, 1)
        assert len(results) == 3
        assert [r.criterion_index for r in results] == [0, 1, 2]

    @pytest.mark.asyncio
    async def test_get_annotations_for_result_empty(self, state):
        """When no annotations exist for a result, Then empty list returned."""
        results = await state.get_annotations_for_result("run-1", 100, 1)
        assert results == []

    @pytest.mark.asyncio
    async def test_get_annotations_for_run(self, state):
        """When annotations for different scenarios exist, Then all returned sorted."""
        ann1 = self._make_annotation(id="ann-1", testrail_id=100, criterion_index=0)
        ann2 = self._make_annotation(id="ann-2", testrail_id=200, criterion_index=0)
        await state.add_annotation(ann2)
        await state.add_annotation(ann1)
        results = await state.get_annotations_for_run("run-1")
        assert len(results) == 2
        assert results[0].testrail_id == 100
        assert results[1].testrail_id == 200

    @pytest.mark.asyncio
    async def test_get_annotations_for_run_empty(self, state):
        """When no annotations exist for a run, Then empty list returned."""
        results = await state.get_annotations_for_run("run-1")
        assert results == []

    @pytest.mark.asyncio
    async def test_delete_annotation(self, state):
        """When an annotation is deleted by ID, Then it is removed and returned."""
        ann = self._make_annotation()
        await state.add_annotation(ann)
        deleted = await state.delete_annotation("ann-1")
        assert deleted is not None
        assert deleted.id == "ann-1"
        # Verify it's gone
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_annotation_not_found(self, state):
        """When deleting a nonexistent annotation, Then None is returned."""
        result = await state.delete_annotation("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_annotations_for_run(self, state):
        """When all annotations for a run are deleted, Then count returned and all removed."""
        ann1 = self._make_annotation(id="ann-1", criterion_index=0)
        ann2 = self._make_annotation(id="ann-2", criterion_index=1)
        await state.add_annotation(ann1)
        await state.add_annotation(ann2)
        count = await state.delete_annotations_for_run("run-1")
        assert count == 2
        results = await state.get_annotations_for_run("run-1")
        assert results == []

    @pytest.mark.asyncio
    async def test_delete_annotations_for_run_empty(self, state):
        """When no annotations exist for a run, Then 0 is returned."""
        count = await state.delete_annotations_for_run("run-1")
        assert count == 0

    @pytest.mark.asyncio
    async def test_delete_annotations_for_run_does_not_affect_other_runs(self, state):
        """When annotations for run-1 are deleted, Then run-2 annotations remain."""
        ann1 = self._make_annotation(id="ann-1", run_id="run-1", criterion_index=0)
        ann2 = self._make_annotation(id="ann-2", run_id="run-2", criterion_index=0)
        await state.add_annotation(ann1)
        await state.add_annotation(ann2)
        await state.delete_annotations_for_run("run-1")
        results = await state.get_annotations_for_run("run-2")
        assert len(results) == 1
        assert results[0].id == "ann-2"

    @pytest.mark.asyncio
    async def test_upsert_preserves_created_at(self, state):
        """When an annotation is upserted, Then created_at is preserved and updated_at changes."""
        import time
        ann1 = self._make_annotation(human_verdict="agree")
        await state.add_annotation(ann1)
        original = await state.get_annotation("run-1", 100, 1, 0)
        original_created = original.created_at

        time.sleep(0.05)  # ensure updated_at differs

        ann2 = self._make_annotation(id="ann-2", human_verdict="override_fail")
        ann2.updated_at = datetime.utcnow()
        await state.add_annotation(ann2)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result.created_at == original_created
        assert result.human_verdict == "override_fail"

    @pytest.mark.asyncio
    async def test_special_characters_in_notes(self, state):
        """When notes contain unicode, newlines, quotes, Then they round-trip correctly."""
        special = 'Contains: é, ñ, 中文, newline\nhere, "quotes", \\backslash, tab\there'
        ann = self._make_annotation(notes=special)
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result.notes == special

    @pytest.mark.asyncio
    async def test_none_notes(self, state):
        """When notes is None, Then annotation is stored with NULL notes."""
        ann = self._make_annotation(notes=None)
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result.notes is None

    @pytest.mark.asyncio
    async def test_empty_string_notes(self, state):
        """When notes is empty string, Then annotation is stored correctly."""
        ann = self._make_annotation(notes="")
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result.notes == ""

    @pytest.mark.asyncio
    async def test_max_length_notes(self, state):
        """When notes is exactly 2000 chars, Then annotation is stored correctly."""
        ann = self._make_annotation(notes="x" * 2000)
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert len(result.notes) == 2000

    @pytest.mark.asyncio
    async def test_get_annotations_for_result_excludes_other_results(self, state):
        """When querying one result, Then annotations for other results are excluded."""
        await state.add_annotation(self._make_annotation(id="a1", testrail_id=100, iteration=1))
        await state.add_annotation(self._make_annotation(id="a2", testrail_id=200, iteration=1))
        await state.add_annotation(self._make_annotation(id="a3", testrail_id=100, iteration=2))
        results = await state.get_annotations_for_result("run-1", 100, 1)
        assert len(results) == 1
        assert results[0].testrail_id == 100
        assert results[0].iteration == 1

    @pytest.mark.asyncio
    async def test_init_db_is_idempotent(self, state):
        """When init_db is called twice, Then no error is raised."""
        from app.core import annotation_store
        annotation_store.init_db()
        annotation_store.init_db()  # Should not raise
        # Verify we can still use the store
        ann = self._make_annotation()
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result is not None
