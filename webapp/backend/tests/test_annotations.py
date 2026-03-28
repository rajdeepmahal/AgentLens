"""
Tests for Annotations API router.

Covers:
  1. Create annotation (success, upsert, run not found, scenario not found,
     invalid criterion index, run in progress, invalid verdict, notes too long,
     missing annotator, cancelled run)
  2. Get annotations (all for run, filtered by scenario, empty, run not found)
  3. Delete annotation (success, not found)
  4. Annotation summary (with annotations, empty)
  5. Feature flag gating (403 when disabled)
"""
import os
import sqlite3
import sys
from datetime import datetime
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import (
    AppState,
    TestRun,
    RunStatus,
    ScenarioResult,
    ScenarioStatus,
    Annotation,
    app_state,
)
from app.core import annotation_store


def _clear_annotations_db():
    """Clear all annotations from the SQLite database for test isolation."""
    # Reset thread-local connection to avoid stale transaction state
    if hasattr(annotation_store._local, "conn") and annotation_store._local.conn is not None:
        try:
            annotation_store._local.conn.rollback()
            annotation_store._local.conn.close()
        except Exception:
            pass
        annotation_store._local.conn = None
    conn = sqlite3.connect(annotation_store.DB_PATH, timeout=10.0)
    try:
        conn.execute("DELETE FROM annotations")
        conn.commit()
    finally:
        conn.close()


def _insert_annotation(ann: Annotation):
    """Insert an annotation directly into SQLite for test setup."""
    annotation_store._add_annotation_sync(ann)


# Use a shared test DB path — all test files use the same path to avoid cross-file conflicts
import tempfile
_test_db = os.path.join(tempfile.gettempdir(), "agentlens_test.db")
annotation_store.DB_PATH = _test_db
annotation_store.init_db()


def _make_app():
    """Create a fresh FastAPI app with annotations + runs routers for testing."""
    from fastapi import FastAPI
    from app.api.annotations import router as ann_router
    from app.api.runs import router as runs_router

    app = FastAPI()
    # Register runs router first (same prefix as in main.py)
    app.include_router(runs_router, prefix="/api/runs")
    app.include_router(ann_router, prefix="/api/runs")
    return app


def _make_completed_run(run_id: str = "run-1") -> TestRun:
    """Create a completed TestRun with a scenario result that has judge criteria."""
    run = TestRun(
        id=run_id,
        scenario_file_id="file-1",
        scenario_file_name="test.yaml",
        environment="dev",
        llm_model="gpt-4o-mini",
        parallel_workers=3,
        status=RunStatus.COMPLETED,
        total_scenarios=1,
        passed=1,
    )
    result = ScenarioResult(
        testrail_id=100,
        scenario_name="Test Scenario",
        iteration=1,
        status=ScenarioStatus.PASSED,
        judge_criteria=[
            "Q must greet the user",
            "Q must provide accurate data",
            "Q must cite sources",
        ],
        criteria_verdicts=["pass", "fail", "needs_review"],
    )
    run.results["100_1"] = result
    return run


def _valid_annotation_request() -> dict:
    """Return a valid CreateAnnotationRequest dict."""
    return {
        "testrail_id": 100,
        "iteration": 1,
        "criterion_index": 0,
        "human_verdict": "agree",
        "notes": "Looks correct",
        "annotator_name": "Alice",
    }


# ═══════════════════════════════════════════════════════════════
# 0. FEATURE FLAG GATING
# ═══════════════════════════════════════════════════════════════


class TestFeatureFlagGating:
    """Given the HUMAN_ANNOTATION_ENABLED flag is False, all endpoints return 403."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def test_create_annotation_returns_403_when_disabled(self, client):
        """Given feature flag disabled, When POST annotation, Then 403 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", False):
            response = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 403

    def test_get_annotations_returns_403_when_disabled(self, client):
        """Given feature flag disabled, When GET annotations, Then 403 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", False):
            response = client.get("/api/runs/run-1/annotations")
        assert response.status_code == 403

    def test_delete_annotation_returns_403_when_disabled(self, client):
        """Given feature flag disabled, When DELETE annotation, Then 403 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", False):
            response = client.delete("/api/runs/run-1/annotations/ann-1")
        assert response.status_code == 403

    def test_summary_returns_403_when_disabled(self, client):
        """Given feature flag disabled, When GET summary, Then 403 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", False):
            response = client.get("/api/runs/run-1/annotations/summary")
        assert response.status_code == 403


# ═══════════════════════════════════════════════════════════════
# 1. CREATE ANNOTATION
# ═══════════════════════════════════════════════════════════════


class TestCreateAnnotation:
    """Given a completed run with results, annotations can be created."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def _seed_run(self, run_id: str = "run-1") -> None:
        """Seed app_state with a completed run."""
        from app.core.state import app_state
        run = _make_completed_run(run_id)
        app_state._runs[run_id] = run

    def test_create_annotation_success(self, client):
        """Given a completed run, When POST annotation with valid data, Then 201 returned."""
        self._seed_run()
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 201
        data = response.json()
        assert data["run_id"] == "run-1"
        assert data["testrail_id"] == 100
        assert data["iteration"] == 1
        assert data["criterion_index"] == 0
        assert data["ai_verdict"] == "pass"
        assert data["human_verdict"] == "agree"
        assert data["annotator_name"] == "Alice"
        assert data["notes"] == "Looks correct"
        assert "id" in data
        assert "created_at" in data
        assert "updated_at" in data

    def test_upsert_existing_annotation(self, client):
        """Given an existing annotation, When POST again, Then annotation is updated with 200."""
        self._seed_run()
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            # Create first
            resp1 = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
            assert resp1.status_code == 201
            original_id = resp1.json()["id"]

            # Upsert with different verdict
            updated_req = _valid_annotation_request()
            updated_req["human_verdict"] = "override_fail"
            updated_req["notes"] = "Changed my mind"
            resp2 = client.post(
                "/api/runs/run-1/annotations",
                json=updated_req,
            )

        assert resp2.status_code == 200
        data = resp2.json()
        assert data["id"] == original_id  # Same annotation ID
        assert data["human_verdict"] == "override_fail"
        assert data["notes"] == "Changed my mind"

    def test_create_annotation_run_not_found(self, client):
        """Given nonexistent run_id, When POST annotation, Then 404 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post(
                "/api/runs/nonexistent/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_annotation_scenario_not_found(self, client):
        """Given invalid testrail_id, When POST annotation, Then 404 returned."""
        self._seed_run()
        req = _valid_annotation_request()
        req["testrail_id"] = 999  # Does not exist
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 404
        assert "scenario result not found" in response.json()["detail"].lower()

    def test_create_annotation_invalid_criterion_index(self, client):
        """Given criterion_index out of bounds, When POST annotation, Then 422 returned."""
        self._seed_run()
        req = _valid_annotation_request()
        req["criterion_index"] = 10  # Out of bounds (only 3 criteria)
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 422
        assert "out of bounds" in response.json()["detail"].lower()

    def test_create_annotation_run_in_progress(self, client):
        """Given run with status running, When POST annotation, Then 400 returned."""
        from app.core.state import app_state
        run = _make_completed_run()
        run.status = RunStatus.RUNNING
        app_state._runs["run-1"] = run

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 400
        assert "running" in response.json()["detail"].lower()

    def test_create_annotation_invalid_verdict(self, client):
        """Given invalid human_verdict value, When POST annotation, Then 422 returned."""
        self._seed_run()
        req = _valid_annotation_request()
        req["human_verdict"] = "invalid_verdict"
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 422

    def test_create_annotation_notes_too_long(self, client):
        """Given notes > 2000 chars, When POST annotation, Then 422 returned."""
        self._seed_run()
        req = _valid_annotation_request()
        req["notes"] = "x" * 2001
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 422

    def test_create_annotation_empty_annotator_name_allowed(self, client):
        """Given empty annotator_name, When POST annotation, Then 201 returned (name is optional)."""
        self._seed_run()
        req = _valid_annotation_request()
        req["annotator_name"] = ""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 201
        assert response.json()["annotator_name"] == ""

    def test_create_annotation_cancelled_run(self, client):
        """Given run with status cancelled, When POST annotation, Then 400 returned."""
        from app.core.state import app_state
        run = _make_completed_run()
        run.status = RunStatus.CANCELLED
        app_state._runs["run-1"] = run

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 400

    def test_create_annotation_failed_run_allowed(self, client):
        """Given run with status failed, When POST annotation, Then 201 returned."""
        from app.core.state import app_state
        run = _make_completed_run()
        run.status = RunStatus.FAILED
        app_state._runs["run-1"] = run

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post(
                "/api/runs/run-1/annotations",
                json=_valid_annotation_request(),
            )
        assert response.status_code == 201

    def test_create_annotation_negative_criterion_index(self, client):
        """Given criterion_index < 0, When POST annotation, Then 422 returned."""
        self._seed_run()
        req = _valid_annotation_request()
        req["criterion_index"] = -1
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.post("/api/runs/run-1/annotations", json=req)
        assert response.status_code == 422


# ═══════════════════════════════════════════════════════════════
# 2. GET ANNOTATIONS
# ═══════════════════════════════════════════════════════════════


class TestGetAnnotations:
    """Given a run with annotations, they can be retrieved."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def _seed_run_with_annotations(self) -> None:
        """Seed app_state with a completed run and some annotations."""
        from app.core.state import app_state
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        # Add two annotations for the same result
        ann1 = Annotation(
            id="ann-1",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=0,
            ai_verdict="pass",
            human_verdict="agree",
            annotator_name="Alice",
        )
        ann2 = Annotation(
            id="ann-2",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=1,
            ai_verdict="fail",
            human_verdict="override_pass",
            annotator_name="Bob",
        )
        key1 = "run-1_100_1_0"
        key2 = "run-1_100_1_1"
        _insert_annotation(ann1)
        _insert_annotation(ann2)

    def test_get_all_annotations_for_run(self, client):
        """Given a run with annotations, When GET annotations, Then all returned sorted."""
        self._seed_run_with_annotations()
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/annotations")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["criterion_index"] == 0
        assert data[1]["criterion_index"] == 1

    def test_get_annotations_filtered_by_scenario(self, client):
        """Given annotations, When GET with testrail_id and iteration, Then filtered."""
        self._seed_run_with_annotations()
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get(
                "/api/runs/run-1/annotations?testrail_id=100&iteration=1"
            )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        # All annotations have testrail_id=100, iteration=1

    def test_get_annotations_filtered_no_match(self, client):
        """Given annotations, When GET with non-matching filter, Then empty list."""
        self._seed_run_with_annotations()
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get(
                "/api/runs/run-1/annotations?testrail_id=999&iteration=1"
            )
        assert response.status_code == 200
        assert response.json() == []

    def test_get_annotations_empty(self, client):
        """Given no annotations, When GET, Then empty list returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = _make_completed_run()

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/annotations")
        assert response.status_code == 200
        assert response.json() == []

    def test_get_annotations_run_not_found(self, client):
        """Given nonexistent run_id, When GET annotations, Then 404 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/nonexistent/annotations")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 3. DELETE ANNOTATION
# ═══════════════════════════════════════════════════════════════


class TestDeleteAnnotation:
    """Given an existing annotation, it can be deleted."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def test_delete_annotation_success(self, client):
        """Given an annotation, When DELETE, Then 200 and annotation is removed."""
        from app.core.state import app_state
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        ann = Annotation(
            id="ann-to-delete",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=0,
            ai_verdict="pass",
            human_verdict="agree",
            annotator_name="Alice",
        )
        _insert_annotation(ann)

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.delete("/api/runs/run-1/annotations/ann-to-delete")
        assert response.status_code == 200
        data = response.json()
        assert data["annotation_id"] == "ann-to-delete"
        assert "deleted" in data["message"].lower()

        # Verify it's gone
        assert annotation_store._get_annotation_sync("run-1", 100, 1, 0) is None

    def test_delete_annotation_not_found(self, client):
        """Given nonexistent annotation_id, When DELETE, Then 404 returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = _make_completed_run()

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.delete("/api/runs/run-1/annotations/nonexistent")
        assert response.status_code == 404

    def test_delete_annotation_run_not_found(self, client):
        """Given nonexistent run_id, When DELETE annotation, Then 404 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.delete("/api/runs/nonexistent/annotations/ann-1")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 4. ANNOTATION SUMMARY
# ═══════════════════════════════════════════════════════════════


class TestAnnotationSummary:
    """Given a run, annotation summary statistics can be computed."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def test_summary_with_annotations(self, client):
        """Given a run with mixed annotations, When GET summary, Then correct stats."""
        from app.core.state import app_state
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        # 3 criteria total. Add 2 annotations: 1 agree, 1 override_pass
        ann1 = Annotation(
            id="ann-1", run_id="run-1", testrail_id=100, iteration=1,
            criterion_index=0, ai_verdict="pass", human_verdict="agree",
            annotator_name="Alice",
        )
        ann2 = Annotation(
            id="ann-2", run_id="run-1", testrail_id=100, iteration=1,
            criterion_index=1, ai_verdict="fail", human_verdict="override_pass",
            annotator_name="Bob",
        )
        _insert_annotation(ann1)
        _insert_annotation(ann2)

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/annotations/summary")
        assert response.status_code == 200
        data = response.json()
        assert data["total_annotations"] == 2
        assert data["total_criteria"] == 3
        assert data["agreements"] == 1
        assert data["overrides"] == 1
        assert data["override_to_pass"] == 1
        assert data["override_to_fail"] == 0
        # 2 / 3 = 66.7%
        assert data["annotation_progress_percent"] == 66.7

    def test_summary_empty(self, client):
        """Given a run with no annotations, When GET summary, Then zeros returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = _make_completed_run()

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/annotations/summary")
        assert response.status_code == 200
        data = response.json()
        assert data["total_annotations"] == 0
        assert data["total_criteria"] == 3  # 3 criteria exist, just no annotations
        assert data["agreements"] == 0
        assert data["overrides"] == 0
        assert data["annotation_progress_percent"] == 0.0

    def test_summary_run_not_found(self, client):
        """Given nonexistent run_id, When GET summary, Then 404 returned."""
        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/nonexistent/annotations/summary")
        assert response.status_code == 404

    def test_summary_all_criteria_annotated(self, client):
        """Given all criteria annotated, When GET summary, Then 100% progress."""
        from app.core.state import app_state
        app_state._runs["run-1"] = _make_completed_run()

        # Annotate all 3 criteria
        for i in range(3):
            ann = Annotation(
                id=f"ann-{i}", run_id="run-1", testrail_id=100, iteration=1,
                criterion_index=i, ai_verdict="pass", human_verdict="agree",
                annotator_name="Alice",
            )
            _insert_annotation(ann)

        with patch("app.api.annotations.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/annotations/summary")
        assert response.status_code == 200
        data = response.json()
        assert data["annotation_progress_percent"] == 100.0
        assert data["total_annotations"] == 3
        assert data["agreements"] == 3


# ═══════════════════════════════════════════════════════════════
# 5. APP STATE — ANNOTATION CRUD
# ═══════════════════════════════════════════════════════════════


class TestAppStateAnnotations:
    """Given an AppState instance, annotation CRUD should work correctly."""

    @pytest.fixture(autouse=True)
    def clean_db(self):
        _clear_annotations_db()
        yield
        _clear_annotations_db()

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    def _make_annotation(
        self,
        ann_id: str = "ann-1",
        run_id: str = "run-1",
        testrail_id: int = 100,
        iteration: int = 1,
        criterion_index: int = 0,
        human_verdict: str = "agree",
    ) -> Annotation:
        return Annotation(
            id=ann_id,
            run_id=run_id,
            testrail_id=testrail_id,
            iteration=iteration,
            criterion_index=criterion_index,
            ai_verdict="pass",
            human_verdict=human_verdict,
            annotator_name="Tester",
        )

    @pytest.mark.asyncio
    async def test_add_and_get_annotation(self, state):
        """When an annotation is added, then get returns it by composite key."""
        ann = self._make_annotation()
        await state.add_annotation(ann)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result is not None
        assert result.id == "ann-1"
        assert result.human_verdict == "agree"

    @pytest.mark.asyncio
    async def test_get_missing_annotation_returns_none(self, state):
        """When requesting a missing annotation, then None is returned."""
        result = await state.get_annotation("run-1", 999, 1, 0)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_annotation_by_id(self, state):
        """When searching by UUID, then the correct annotation is returned."""
        ann = self._make_annotation("ann-uuid")
        await state.add_annotation(ann)
        result = await state.get_annotation_by_id("ann-uuid")
        assert result is not None
        assert result.id == "ann-uuid"

    @pytest.mark.asyncio
    async def test_get_annotation_by_id_missing(self, state):
        """When UUID doesn't exist, then None is returned."""
        result = await state.get_annotation_by_id("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_upsert_replaces_existing(self, state):
        """When adding annotation with same composite key, then it replaces the previous."""
        ann1 = self._make_annotation("ann-1", human_verdict="agree")
        ann2 = self._make_annotation("ann-1", human_verdict="override_fail")
        await state.add_annotation(ann1)
        await state.add_annotation(ann2)
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result.human_verdict == "override_fail"

    @pytest.mark.asyncio
    async def test_get_annotations_for_result(self, state):
        """When multiple annotations exist for a result, then all returned sorted by criterion_index."""
        await state.add_annotation(self._make_annotation("a1", criterion_index=2))
        await state.add_annotation(self._make_annotation("a2", criterion_index=0))
        await state.add_annotation(self._make_annotation("a3", criterion_index=1))
        results = await state.get_annotations_for_result("run-1", 100, 1)
        assert len(results) == 3
        assert [a.criterion_index for a in results] == [0, 1, 2]

    @pytest.mark.asyncio
    async def test_get_annotations_for_result_empty(self, state):
        """When no annotations exist for a result, then empty list returned."""
        results = await state.get_annotations_for_result("run-1", 999, 1)
        assert results == []

    @pytest.mark.asyncio
    async def test_get_annotations_for_run(self, state):
        """When annotations span multiple results, then all for that run returned sorted."""
        await state.add_annotation(self._make_annotation("a1", testrail_id=200, criterion_index=0))
        await state.add_annotation(self._make_annotation("a2", testrail_id=100, criterion_index=1))
        await state.add_annotation(self._make_annotation("a3", testrail_id=100, criterion_index=0))
        results = await state.get_annotations_for_run("run-1")
        assert len(results) == 3
        assert results[0].testrail_id == 100 and results[0].criterion_index == 0
        assert results[1].testrail_id == 100 and results[1].criterion_index == 1
        assert results[2].testrail_id == 200 and results[2].criterion_index == 0

    @pytest.mark.asyncio
    async def test_get_annotations_for_run_empty(self, state):
        """When no annotations exist for a run, then empty list returned."""
        results = await state.get_annotations_for_run("nonexistent")
        assert results == []

    @pytest.mark.asyncio
    async def test_delete_annotation(self, state):
        """When an annotation is deleted by UUID, then it is removed and returned."""
        ann = self._make_annotation("ann-del")
        await state.add_annotation(ann)
        deleted = await state.delete_annotation("ann-del")
        assert deleted is not None
        assert deleted.id == "ann-del"
        result = await state.get_annotation("run-1", 100, 1, 0)
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_annotation_returns_none_if_missing(self, state):
        """When deleting nonexistent annotation, then None returned."""
        result = await state.delete_annotation("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_annotations_for_run(self, state):
        """When all annotations for a run are deleted, then count returned and others preserved."""
        await state.add_annotation(self._make_annotation("a1", run_id="run-1", criterion_index=0))
        await state.add_annotation(self._make_annotation("a2", run_id="run-1", criterion_index=1))
        await state.add_annotation(self._make_annotation("a3", run_id="run-2", criterion_index=0))
        count = await state.delete_annotations_for_run("run-1")
        assert count == 2
        remaining = await state.get_annotations_for_run("run-2")
        assert len(remaining) == 1

    @pytest.mark.asyncio
    async def test_delete_annotations_for_run_empty(self, state):
        """When no annotations exist for a run, then 0 returned."""
        count = await state.delete_annotations_for_run("nonexistent")
        assert count == 0


# ═══════════════════════════════════════════════════════════════
# 6. CSV EXPORT WITH ANNOTATIONS
# ═══════════════════════════════════════════════════════════════

import csv
import io


class TestCSVExportWithAnnotations:
    """Given a run with annotations, CSV export includes annotation columns."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        return TestClient(_make_app())

    @pytest.fixture(autouse=True)
    def reset_state(self):
        app_state._runs.clear()
        _clear_annotations_db()
        yield
        app_state._runs.clear()
        _clear_annotations_db()

    def _parse_csv(self, response_text: str) -> list:
        """Parse CSV response text into rows."""
        reader = csv.reader(io.StringIO(response_text))
        return list(reader)

    def test_csv_export_with_annotations_enabled(self, client):
        """Given annotations exist and flag is on,
        When CSV export is requested,
        Then annotation columns are present in the header and data rows."""
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        # Add annotation for criterion 0
        ann = Annotation(
            id="ann-csv-1",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=0,
            ai_verdict="pass",
            human_verdict="agree",
            notes="Looks correct",
            annotator_name="Alice",
            updated_at=datetime(2026, 1, 15, 10, 0, 0),
        )
        _insert_annotation(ann)

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        header = rows[0]

        # Verify annotation-specific columns exist
        assert "Criterion" in header
        assert "AI Verdict" in header
        assert "Human Verdict" in header
        assert "Annotation Notes" in header
        assert "Annotator" in header
        assert "Annotated At" in header
        assert "Criterion Index" in header

        # Verify annotated row has values
        human_verdict_idx = header.index("Human Verdict")
        notes_idx = header.index("Annotation Notes")
        annotator_idx = header.index("Annotator")
        assert rows[1][human_verdict_idx] == "agree"
        assert rows[1][notes_idx] == "Looks correct"
        assert rows[1][annotator_idx] == "Alice"

    def test_csv_export_one_row_per_criterion(self, client):
        """Given a scenario with 3 criteria,
        When CSV export is requested with annotations enabled,
        Then 3 rows are produced for that scenario."""
        run = _make_completed_run()  # has 3 criteria
        app_state._runs["run-1"] = run

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        # 1 header + 3 criterion rows
        assert len(rows) == 4

        header = rows[0]
        criterion_idx = header.index("Criterion")
        ai_verdict_idx = header.index("AI Verdict")

        assert rows[1][criterion_idx] == "Q must greet the user"
        assert rows[1][ai_verdict_idx] == "pass"
        assert rows[2][criterion_idx] == "Q must provide accurate data"
        assert rows[2][ai_verdict_idx] == "fail"
        assert rows[3][criterion_idx] == "Q must cite sources"
        assert rows[3][ai_verdict_idx] == "needs_review"

    def test_csv_export_unannotated_criteria(self, client):
        """Given unannotated criteria,
        When CSV export is requested with annotations enabled,
        Then human verdict columns are empty."""
        run = _make_completed_run()
        app_state._runs["run-1"] = run
        # No annotations added

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        header = rows[0]
        human_verdict_idx = header.index("Human Verdict")
        notes_idx = header.index("Annotation Notes")
        annotator_idx = header.index("Annotator")
        annotated_at_idx = header.index("Annotated At")

        for data_row in rows[1:]:
            assert data_row[human_verdict_idx] == ""
            assert data_row[notes_idx] == ""
            assert data_row[annotator_idx] == ""
            assert data_row[annotated_at_idx] == ""

    def test_csv_export_flag_off(self, client):
        """Given flag is off,
        When CSV export is requested,
        Then original format with no annotation columns is returned."""
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", False):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        header = rows[0]

        # Original columns present
        assert "Scenario ID" in header
        assert "Prompt" in header
        assert "Judge Reasoning" in header

        # Annotation columns absent
        assert "Criterion" not in header
        assert "AI Verdict" not in header
        assert "Human Verdict" not in header

        # One row per scenario (not per criterion)
        assert len(rows) == 2  # header + 1 scenario row

    def test_csv_export_mixed_annotated_and_unannotated(self, client):
        """Given a scenario with 3 criteria where only 1 is annotated,
        When CSV export is requested,
        Then annotated criterion has values and others have empty annotation fields."""
        run = _make_completed_run()  # 3 criteria: pass, fail, needs_review
        app_state._runs["run-1"] = run

        # Only annotate criterion 1 (the "fail" one)
        ann = Annotation(
            id="ann-mix-1",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=1,
            ai_verdict="fail",
            human_verdict="override_pass",
            notes="Actually correct after review",
            annotator_name="Bob",
            updated_at=datetime(2026, 1, 15, 12, 0, 0),
        )
        _insert_annotation(ann)

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        assert len(rows) == 4  # header + 3 criteria rows

        header = rows[0]
        human_verdict_idx = header.index("Human Verdict")
        notes_idx = header.index("Annotation Notes")

        # Row 1 (criterion 0) — not annotated
        assert rows[1][human_verdict_idx] == ""
        assert rows[1][notes_idx] == ""

        # Row 2 (criterion 1) — annotated
        assert rows[2][human_verdict_idx] == "override_pass"
        assert rows[2][notes_idx] == "Actually correct after review"

        # Row 3 (criterion 2) — not annotated
        assert rows[3][human_verdict_idx] == ""
        assert rows[3][notes_idx] == ""

    def test_csv_export_no_criteria_with_flag_on(self, client):
        """Given a scenario with no criteria and flag is on,
        When CSV export is requested,
        Then one row is produced with empty criterion columns."""
        run = _make_completed_run()
        # Override the result to have no criteria
        run.results["100_1"].judge_criteria = []
        run.results["100_1"].criteria_verdicts = []
        app_state._runs["run-1"] = run

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        assert len(rows) == 2  # header + 1 row with empty criterion fields
        header = rows[0]
        criterion_idx = header.index("Criterion")
        assert rows[1][criterion_idx] == ""

    def test_csv_export_notes_with_special_characters(self, client):
        """Given annotation notes containing commas and newlines,
        When CSV export is requested,
        Then CSV escaping handles special characters correctly."""
        run = _make_completed_run()
        app_state._runs["run-1"] = run

        ann = Annotation(
            id="ann-special",
            run_id="run-1",
            testrail_id=100,
            iteration=1,
            criterion_index=0,
            ai_verdict="pass",
            human_verdict="agree",
            notes="Contains, commas and\nnewlines in notes",
            annotator_name="Alice",
            updated_at=datetime(2026, 1, 15, 10, 0, 0),
        )
        _insert_annotation(ann)

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        header = rows[0]
        notes_idx = header.index("Annotation Notes")
        assert rows[1][notes_idx] == "Contains, commas and\nnewlines in notes"

    def test_csv_export_multiple_scenarios_with_annotations(self, client):
        """Given two scenarios each with criteria and annotations,
        When CSV export is requested,
        Then rows are ordered by scenario ID, iteration, then criterion index."""
        run = _make_completed_run()
        # Add a second scenario result
        result2 = ScenarioResult(
            testrail_id=200,
            scenario_name="Second Scenario",
            iteration=1,
            status=ScenarioStatus.FAILED,
            judge_criteria=["Q must explain clearly"],
            criteria_verdicts=["fail"],
        )
        run.results["200_1"] = result2
        app_state._runs["run-1"] = run

        # Annotate one criterion on each scenario
        ann1 = Annotation(
            id="ann-m1", run_id="run-1", testrail_id=100, iteration=1,
            criterion_index=0, ai_verdict="pass", human_verdict="agree",
            annotator_name="Alice", updated_at=datetime(2026, 1, 15, 10, 0, 0),
        )
        ann2 = Annotation(
            id="ann-m2", run_id="run-1", testrail_id=200, iteration=1,
            criterion_index=0, ai_verdict="fail", human_verdict="override_pass",
            annotator_name="Bob", updated_at=datetime(2026, 1, 15, 11, 0, 0),
        )
        _insert_annotation(ann1)
        _insert_annotation(ann2)

        with patch("app.api.runs.HUMAN_ANNOTATION_ENABLED", True):
            response = client.get("/api/runs/run-1/export/csv")

        assert response.status_code == 200
        rows = self._parse_csv(response.text)
        # header + 3 criteria for scenario 100 + 1 criterion for scenario 200
        assert len(rows) == 5

        header = rows[0]
        scenario_id_idx = header.index("Scenario ID")
        criterion_idx = header.index("Criterion")

        # Verify ordering: scenario 100 first (3 rows), then 200 (1 row)
        assert rows[1][scenario_id_idx] == "100"
        assert rows[1][criterion_idx] == "Q must greet the user"
        assert rows[2][scenario_id_idx] == "100"
        assert rows[3][scenario_id_idx] == "100"
        assert rows[4][scenario_id_idx] == "200"
        assert rows[4][criterion_idx] == "Q must explain clearly"
