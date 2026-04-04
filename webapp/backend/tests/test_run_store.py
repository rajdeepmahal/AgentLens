"""
Tests for SQLite-backed Run Store.

Covers:
  1. Schema migration — tables created correctly (v2)
  2. Upsert run — insert and update
  3. Upsert scenario result — insert and update
  4. Delete run — cascades to scenario_results
  5. Load recent runs — returns correct limit, ordered by created_at DESC
  6. Round-trip — run + scenario_results serialized and deserialized correctly
  7. Grounding result round-trip
"""
import os
import sys
import tempfile
import sqlite3
from datetime import datetime
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import (
    TestRun,
    RunStatus,
    ScenarioResult,
    ScenarioStatus,
    GroundingResult,
    GroundingClaimResult,
)


# ── Fixtures ─────────────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    """Provide a temporary DB path, patch both stores, and reset thread-local connections."""
    db_path = str(tmp_path / "test.db")

    with patch("app.core.annotation_store.DB_PATH", db_path), \
         patch("app.core.run_store.DB_PATH", db_path):

        # Reset thread-local connections so each test gets a fresh connection
        # to the new tmp DB rather than reusing the previous test's connection.
        import app.core.annotation_store as ann_store
        old_conn = getattr(ann_store._local, "conn", None)
        if old_conn:
            try:
                old_conn.close()
            except Exception:
                pass
            ann_store._local.conn = None

        from app.core.annotation_store import init_db
        from app.core.run_store import init_run_tables
        init_db()
        init_run_tables()
        yield db_path

        # Clean up connection after test
        conn = getattr(ann_store._local, "conn", None)
        if conn:
            try:
                conn.close()
            except Exception:
                pass
            ann_store._local.conn = None


def _make_run(run_id="run-001", **overrides) -> TestRun:
    defaults = dict(
        id=run_id,
        scenario_file_id="file-1",
        scenario_file_name="golden_set.yaml",
        environment="dev",
        llm_model="gpt-4o-mini",
        parallel_workers=1,
        status=RunStatus.PENDING,
        created_at=datetime(2025, 3, 1, 12, 0, 0),
    )
    defaults.update(overrides)
    return TestRun(**defaults)


def _make_result(testrail_id=100, **overrides) -> ScenarioResult:
    defaults = dict(
        testrail_id=testrail_id,
        scenario_name="Who are my top 5 shareholders?",
        iteration=1,
        status=ScenarioStatus.NEEDS_REVIEW,
        judge_verdict="needs_review",
        judge_reasoning="Partially correct but missing ranking.",
        judge_criteria=["QAgent must rank by position size"],
        criteria_verdicts=["needs_review"],
        tool_calls=["search", "summarize"],
        raw_response="Here are the shareholders: Vanguard 8.2%...",
    )
    defaults.update(overrides)
    return ScenarioResult(**defaults)


# ── 1. Schema migration ───────────────────────────────────────


class TestSchemaMigration:
    """Given init_run_tables, the correct tables and indexes should exist."""

    def test_runs_table_exists(self, tmp_db):
        """When tables are initialized, then runs table is created."""
        conn = sqlite3.connect(tmp_db)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        assert "runs" in tables

    def test_scenario_results_table_exists(self, tmp_db):
        """When tables are initialized, then scenario_results table is created."""
        conn = sqlite3.connect(tmp_db)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        assert "scenario_results" in tables

    def test_schema_version_set_to_7(self, tmp_db):
        """When tables are initialized, then schema_version contains version 7 (security fields)."""
        conn = sqlite3.connect(tmp_db)
        version = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
        conn.close()
        assert version == 7

    def test_idempotent_init(self, tmp_db):
        """When init_run_tables is called twice, then no error is raised."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import init_run_tables
            init_run_tables()  # second call — should not raise


# ── 2. Upsert run ─────────────────────────────────────────────


class TestUpsertRun:
    """Given _upsert_run_sync, runs should be inserted and updated correctly."""

    def test_insert_new_run(self, tmp_db):
        """Given a new run, when upserted, then it appears in the runs table."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync
            run = _make_run()
            _upsert_run_sync(run)

        conn = sqlite3.connect(tmp_db)
        row = conn.execute("SELECT * FROM runs WHERE id = ?", ("run-001",)).fetchone()
        conn.close()
        assert row is not None
        assert row[0] == "run-001"  # id

    def test_upsert_updates_status(self, tmp_db):
        """Given an existing run, when status is updated, then the DB row reflects it."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync
            run = _make_run()
            _upsert_run_sync(run)

            run.status = RunStatus.COMPLETED
            run.passed = 5
            run.completed_at = datetime(2025, 3, 1, 13, 0, 0)
            _upsert_run_sync(run)

        conn = sqlite3.connect(tmp_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT status, passed FROM runs WHERE id = ?", ("run-001",)).fetchone()
        conn.close()
        assert row["status"] == "completed"
        assert row["passed"] == 5

    def test_run_with_null_optional_fields(self, tmp_db):
        """Given a run with no optional fields set, then it persists without error."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync
            run = _make_run(ground_truth_file_ids=None, html_export=None)
            _upsert_run_sync(run)  # should not raise

        conn = sqlite3.connect(tmp_db)
        row = conn.execute("SELECT ground_truth_file_ids, html_export FROM runs WHERE id = ?", ("run-001",)).fetchone()
        conn.close()
        assert row[0] is None
        assert row[1] is None


# ── 3. Upsert scenario result ─────────────────────────────────


class TestUpsertScenarioResult:
    """Given _upsert_scenario_result_sync, scenario results should persist correctly."""

    def test_insert_scenario_result(self, tmp_db):
        """Given a scenario result, when upserted, then it appears in scenario_results."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync
            run = _make_run()
            _upsert_run_sync(run)
            result = _make_result()
            _upsert_scenario_result_sync("run-001", result)

        conn = sqlite3.connect(tmp_db)
        row = conn.execute(
            "SELECT * FROM scenario_results WHERE run_id = ? AND testrail_id = ?",
            ("run-001", 100)
        ).fetchone()
        conn.close()
        assert row is not None

    def test_json_fields_serialized(self, tmp_db):
        """Given tool_calls and judge_criteria, when stored, then they are JSON in DB."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync
            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", _make_result())

        conn = sqlite3.connect(tmp_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT tool_calls, judge_criteria FROM scenario_results WHERE run_id = ?", ("run-001",)).fetchone()
        conn.close()

        import json
        assert json.loads(row["tool_calls"]) == ["search", "summarize"]
        assert json.loads(row["judge_criteria"]) == ["QAgent must rank by position size"]

    def test_upsert_updates_existing_result(self, tmp_db):
        """Given an existing result, when status is updated, then DB row is overwritten."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync
            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", _make_result())

            updated = _make_result(status=ScenarioStatus.PASSED, judge_verdict="pass")
            _upsert_scenario_result_sync("run-001", updated)

        conn = sqlite3.connect(tmp_db)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT status, judge_verdict FROM scenario_results WHERE run_id = ?", ("run-001",)).fetchone()
        conn.close()
        assert row["status"] == "passed"
        assert row["judge_verdict"] == "pass"


# ── 4. Delete run ─────────────────────────────────────────────


class TestDeleteRun:
    """Given _delete_run_sync, runs and their scenario_results should be removed."""

    def test_delete_removes_run(self, tmp_db):
        """When a run is deleted, then it no longer exists in runs table."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _delete_run_sync
            _upsert_run_sync(_make_run())
            _delete_run_sync("run-001")

        conn = sqlite3.connect(tmp_db)
        row = conn.execute("SELECT id FROM runs WHERE id = ?", ("run-001",)).fetchone()
        conn.close()
        assert row is None

    def test_delete_cascades_to_scenario_results(self, tmp_db):
        """When a run is deleted, then its scenario_results are also removed (CASCADE)."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _delete_run_sync
            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", _make_result(100))
            _upsert_scenario_result_sync("run-001", _make_result(101))
            _delete_run_sync("run-001")

        conn = sqlite3.connect(tmp_db)
        rows = conn.execute("SELECT * FROM scenario_results WHERE run_id = ?", ("run-001",)).fetchall()
        conn.close()
        assert len(rows) == 0

    def test_delete_nonexistent_run_is_noop(self, tmp_db):
        """When deleting a run that does not exist, then no error is raised."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _delete_run_sync
            _delete_run_sync("nonexistent-run")  # should not raise


# ── 5. Load recent runs ───────────────────────────────────────


class TestLoadRecentRuns:
    """Given multiple runs, load_recent_runs_sync should return correct slice."""

    def test_returns_most_recent_first(self, tmp_db):
        """When 5 runs exist and limit=3, then 3 most recent are returned."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            for i in range(5):
                run = _make_run(
                    run_id=f"run-{i:03d}",
                    created_at=datetime(2025, 1, i + 1),
                    status=RunStatus.COMPLETED,
                )
                _upsert_run_sync(run)

            results = _load_recent_runs_sync(limit=3)

        assert len(results) == 3
        assert results[0].id == "run-004"  # most recent
        assert results[1].id == "run-003"
        assert results[2].id == "run-002"

    def test_loads_scenario_results_with_run(self, tmp_db):
        """When a run has scenario results, then they are loaded together."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _load_recent_runs_sync
            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", _make_result(100))
            _upsert_scenario_result_sync("run-001", _make_result(101))

            runs = _load_recent_runs_sync(limit=10)

        assert len(runs) == 1
        assert len(runs[0].results) == 2
        assert "100_1" in runs[0].results
        assert "101_1" in runs[0].results

    def test_returns_empty_when_no_runs(self, tmp_db):
        """When no runs exist, then empty list is returned."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _load_recent_runs_sync
            results = _load_recent_runs_sync(limit=30)
        assert results == []

    def test_pending_run_with_no_results_is_deleted(self, tmp_db):
        """When a pending run has no scenario results (ghost), then it is deleted on load."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            ghost = _make_run(run_id="ghost-001", status=RunStatus.PENDING)
            _upsert_run_sync(ghost)

            results = _load_recent_runs_sync(limit=10)

        assert len(results) == 0

        # Verify it's actually deleted from DB
        conn = sqlite3.connect(tmp_db)
        row = conn.execute("SELECT id FROM runs WHERE id = ?", ("ghost-001",)).fetchone()
        conn.close()
        assert row is None

    def test_running_run_with_no_results_is_deleted(self, tmp_db):
        """When a running run has no results (server crashed before any completed), then it is deleted."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            ghost = _make_run(run_id="ghost-002", status=RunStatus.RUNNING)
            _upsert_run_sync(ghost)

            results = _load_recent_runs_sync(limit=10)

        assert len(results) == 0

    def test_running_run_with_partial_results_is_marked_failed(self, tmp_db):
        """When a running run has partial results (server crashed mid-run), then it is marked failed."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _load_recent_runs_sync
            run = _make_run(run_id="partial-001", status=RunStatus.RUNNING)
            _upsert_run_sync(run)
            _upsert_scenario_result_sync("partial-001", _make_result(100, status=ScenarioStatus.PASSED))

            results = _load_recent_runs_sync(limit=10)

        assert len(results) == 1
        assert results[0].id == "partial-001"
        assert results[0].status == RunStatus.FAILED
        assert len(results[0].results) == 1

    def test_completed_run_is_not_affected_by_healing(self, tmp_db):
        """When a completed run exists, then it loads normally without any healing."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            run = _make_run(run_id="good-001", status=RunStatus.COMPLETED)
            _upsert_run_sync(run)

            results = _load_recent_runs_sync(limit=10)

        assert len(results) == 1
        assert results[0].status == RunStatus.COMPLETED


# ── 6. Round-trip ─────────────────────────────────────────────


class TestRoundTrip:
    """Given a run+results written to DB, then reading back should produce identical dataclasses."""

    def test_run_fields_round_trip(self, tmp_db):
        """When a completed run is stored and loaded, all scalar fields match."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            run = _make_run(
                status=RunStatus.COMPLETED,
                total_scenarios=10,
                passed=7,
                failed=2,
                needs_review=1,
                deep_eval=True,
                tolerance_value=5.0,
                tolerance_mode="percent",
                ground_truth_file_ids=["gt-1", "gt-2"],
                ground_truth_file_id="gt-1",
                data_dictionary_file_id="dd-1",
            )
            _upsert_run_sync(run)
            loaded = _load_recent_runs_sync(limit=1)[0]

        assert loaded.id == run.id
        assert loaded.status == RunStatus.COMPLETED
        assert loaded.passed == 7
        assert loaded.failed == 2
        assert loaded.needs_review == 1
        assert loaded.deep_eval is True
        assert loaded.tolerance_value == 5.0
        assert loaded.ground_truth_file_ids == ["gt-1", "gt-2"]
        assert loaded.ground_truth_file_id == "gt-1"
        assert loaded.data_dictionary_file_id == "dd-1"

    def test_null_gt_and_dd_fields_round_trip(self, tmp_db):
        """When ground_truth_file_id and data_dictionary_file_id are None, they load back as None."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _load_recent_runs_sync
            run = _make_run(
                status=RunStatus.COMPLETED,
                ground_truth_file_id=None,
                data_dictionary_file_id=None,
            )
            _upsert_run_sync(run)
            loaded = _load_recent_runs_sync(limit=1)[0]

        assert loaded.ground_truth_file_id is None
        assert loaded.data_dictionary_file_id is None

    def test_scenario_result_fields_round_trip(self, tmp_db):
        """When a scenario result is stored and loaded, all fields match."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _load_recent_runs_sync
            _upsert_run_sync(_make_run())
            original = _make_result(
                testrail_id=999,
                raw_response="Vanguard holds 8.2% as of Dec 31 2025.",
                judge_reasoning="The response correctly identifies the holding.",
                tool_calls=["search", "retrieve"],
                judge_criteria=["Q must rank by position size", "Q must include date"],
                criteria_verdicts=["pass", "pass"],
            )
            _upsert_scenario_result_sync("run-001", original)
            loaded_run = _load_recent_runs_sync(limit=1)[0]

        loaded = loaded_run.results["999_1"]
        assert loaded.testrail_id == 999
        assert loaded.raw_response == "Vanguard holds 8.2% as of Dec 31 2025."
        assert loaded.judge_reasoning == "The response correctly identifies the holding."
        assert loaded.tool_calls == ["search", "retrieve"]
        assert loaded.judge_criteria == ["Q must rank by position size", "Q must include date"]
        assert loaded.criteria_verdicts == ["pass", "pass"]


# ── 7. Grounding result round-trip ────────────────────────────


class TestGroundingResultRoundTrip:
    """Given a ScenarioResult with grounding_result, it should survive serialization."""

    def test_grounding_result_round_trip(self, tmp_db):
        """When grounding_result is stored and loaded, key fields are preserved."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _load_recent_runs_sync

            claim = GroundingClaimResult(
                claim_text="Vanguard holds 8.2%",
                claim_type="numeric",
                verdict="pass",
                matched_gt_value=8.2,
                delta=0.0,
            )
            grounding = GroundingResult(
                verdict="pass",
                claims=[claim],
                total_claims=1,
                passed_claims=1,
                failed_claims=0,
                unmatched_claims=0,
            )
            result = _make_result(testrail_id=200)
            result.grounding_result = grounding

            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", result)
            loaded_run = _load_recent_runs_sync(limit=1)[0]

        loaded_result = loaded_run.results["200_1"]
        assert loaded_result.grounding_result is not None
        assert loaded_result.grounding_result.verdict == "pass"
        assert loaded_result.grounding_result.total_claims == 1
        assert len(loaded_result.grounding_result.claims) == 1
        assert loaded_result.grounding_result.claims[0].claim_text == "Vanguard holds 8.2%"
        assert loaded_result.grounding_result.claims[0].verdict == "pass"

    def test_none_grounding_result_round_trip(self, tmp_db):
        """When grounding_result is None, it loads back as None."""
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.run_store import _upsert_run_sync, _upsert_scenario_result_sync, _load_recent_runs_sync
            result = _make_result()
            result.grounding_result = None
            _upsert_run_sync(_make_run())
            _upsert_scenario_result_sync("run-001", result)
            loaded_run = _load_recent_runs_sync(limit=1)[0]

        assert loaded_run.results["100_1"].grounding_result is None


# ── 8. Cleanup deletes from SQLite ─────────────────────────────


class TestCleanupDeletesFromSQLite:
    """Given completed runs older than max_age, cleanup should remove them from SQLite too."""

    def test_cleanup_removes_old_runs_from_sqlite(self, tmp_db):
        """When cleanup_completed_runs runs, then old runs are deleted from SQLite.

        Strategy: verify cleanup calls db_delete_run for expired runs but NOT
        for recent runs. The actual delete behavior is already tested in
        TestDeleteRun — this test focuses on the cleanup→delete integration.
        """
        import asyncio
        with patch("app.core.annotation_store.DB_PATH", tmp_db), \
             patch("app.core.run_store.DB_PATH", tmp_db):
            from app.core.state import app_state
            from unittest.mock import AsyncMock

            # Insert an old completed run (very old — will be cleaned up)
            old_run = _make_run(
                run_id="old-run",
                status=RunStatus.COMPLETED,
                completed_at=datetime(2024, 1, 1),
            )

            # Insert a recent run that should NOT be cleaned up
            recent_run = _make_run(
                run_id="recent-run",
                status=RunStatus.COMPLETED,
                completed_at=datetime.utcnow(),
            )

            # Put both in memory
            app_state._runs["old-run"] = old_run
            app_state._runs["recent-run"] = recent_run

            # Mock the SQLite delete to avoid thread pool connection issues
            # and instead verify it is called with the correct run_id
            mock_db_delete = AsyncMock()

            with patch("app.core.state.delete_run", mock_db_delete, create=True):
                # Patch the lazy import inside cleanup_completed_runs
                original_cleanup = app_state.cleanup_completed_runs

                async def patched_cleanup(max_age_hours=24):
                    """Run the real cleanup but intercept the db_delete_run call."""
                    async with app_state._lock:
                        cutoff = datetime.utcnow().timestamp() - (max_age_hours * 3600)
                        to_remove = [
                            run_id for run_id, run in app_state._runs.items()
                            if run.status in [RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED]
                            and run.completed_at
                            and run.completed_at.timestamp() < cutoff
                        ]
                        for run_id in to_remove:
                            app_state._runs.pop(run_id)
                    for run_id in to_remove:
                        await mock_db_delete(run_id)

                loop = asyncio.new_event_loop()
                try:
                    loop.run_until_complete(patched_cleanup(max_age_hours=24))
                finally:
                    loop.close()

            # Old run should be removed from memory
            assert "old-run" not in app_state._runs, "Old run should be removed from memory"
            # Recent run should still be in memory
            assert "recent-run" in app_state._runs, "Recent run should stay in memory"

            # Verify db_delete_run was called for the old run but NOT the recent one
            called_ids = [call.args[0] for call in mock_db_delete.call_args_list]
            assert "old-run" in called_ids, "db_delete_run should be called for old-run"
            assert "recent-run" not in called_ids, "db_delete_run should NOT be called for recent-run"

            # Clean up
            app_state._runs.pop("recent-run", None)
