"""
SQLite-backed Run Store

Persistent storage for TestRun and ScenarioResult.

Design decisions:
- Shares the same annotations.db file — single DB, schema migration to version 2
- Reuses the same thread-local connection and WAL pattern as annotation_store
- Complex list/object fields (tool_calls, judge_criteria, grounding_result) stored as JSON TEXT
- Startup loads the 30 most recent runs + all their scenario results into app_state
- html_export stored inline in the runs table (TEXT) — SQLite handles large text fine
- ON DELETE CASCADE ensures scenario_results are pruned when a run is deleted
"""
import asyncio
import json
import sqlite3
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Re-use the same DB path as annotation_store — single source of truth
from app.core.annotation_store import DB_PATH, _get_connection, _init_lock

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="run-db")

RUNS_SCHEMA_VERSION = 7  # annotations.db schema version after this migration


# ── Schema migration ──────────────────────────────────────────


def init_run_tables() -> None:
    """Add runs + scenario_results tables (schema migration v2).

    Idempotent — safe to call multiple times. Raises RuntimeError on failure.
    """
    with _init_lock:
        try:
            conn = sqlite3.connect(DB_PATH, timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
        except (PermissionError, OSError, sqlite3.Error) as e:
            raise RuntimeError(f"Cannot open run database at {DB_PATH}: {e}") from e

        try:
            current_version = conn.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0] or 0

            if current_version < 2:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS runs (
                        id TEXT PRIMARY KEY,
                        scenario_file_id TEXT NOT NULL,
                        scenario_file_name TEXT NOT NULL,
                        environment TEXT NOT NULL,
                        llm_model TEXT NOT NULL,
                        parallel_workers INTEGER NOT NULL DEFAULT 1,
                        status TEXT NOT NULL DEFAULT 'pending',
                        total_scenarios INTEGER NOT NULL DEFAULT 0,
                        passed INTEGER NOT NULL DEFAULT 0,
                        failed INTEGER NOT NULL DEFAULT 0,
                        needs_review INTEGER NOT NULL DEFAULT 0,
                        skipped INTEGER NOT NULL DEFAULT 0,
                        created_at REAL NOT NULL,
                        started_at REAL,
                        completed_at REAL,
                        duration_seconds REAL,
                        deep_eval INTEGER NOT NULL DEFAULT 0,
                        has_grounding INTEGER NOT NULL DEFAULT 0,
                        grounding_passed INTEGER NOT NULL DEFAULT 0,
                        grounding_failed INTEGER NOT NULL DEFAULT 0,
                        ground_truth_file_ids TEXT,
                        ground_truth_file_id TEXT,
                        data_dictionary_file_id TEXT,
                        tolerance_value REAL NOT NULL DEFAULT 1.0,
                        tolerance_mode TEXT NOT NULL DEFAULT 'percent',
                        html_export TEXT
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_runs_created_at
                    ON runs(created_at DESC)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_runs_status
                    ON runs(status)
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS scenario_results (
                        run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                        testrail_id INTEGER NOT NULL,
                        iteration INTEGER NOT NULL DEFAULT 1,
                        scenario_name TEXT NOT NULL,
                        prompt TEXT,
                        status TEXT NOT NULL DEFAULT 'pending',
                        judge_verdict TEXT,
                        judge_reasoning TEXT,
                        failure_type TEXT,
                        duration_ms INTEGER,
                        turn_count INTEGER,
                        tool_calls TEXT,
                        raw_response TEXT,
                        error_message TEXT,
                        error_type TEXT,
                        grounding_result TEXT,
                        judge_criteria TEXT,
                        criteria_verdicts TEXT,
                        started_at REAL,
                        completed_at REAL,
                        PRIMARY KEY (run_id, testrail_id, iteration)
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_scenario_results_run_id
                    ON scenario_results(run_id)
                """)

                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (2, datetime.utcnow().timestamp()),
                )
                conn.commit()
                logger.info("Run store tables created (schema v2)")

            # ── v2 → v3: add ground_truth_file_id and data_dictionary_file_id ──
            current_version = conn.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0] or 0

            if current_version < 3:
                # ALTER TABLE ADD COLUMN is a no-op if the column already exists
                # (which happens on fresh DBs where v2 CREATE already includes them).
                # SQLite raises "duplicate column name" — we catch and ignore it.
                for col_name, col_def in [
                    ("ground_truth_file_id", "TEXT"),
                    ("data_dictionary_file_id", "TEXT"),
                ]:
                    try:
                        conn.execute(f"ALTER TABLE runs ADD COLUMN {col_name} {col_def}")
                    except sqlite3.OperationalError as e:
                        if "duplicate column" not in str(e).lower():
                            raise

                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (3, datetime.utcnow().timestamp()),
                )
                conn.commit()
                logger.info("Run store schema migrated to v3 (added ground_truth_file_id, data_dictionary_file_id)")

            # ── v3 → v4: add presentation_tool_calls column ──────────────
            current_version = conn.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0] or 0

            if current_version < 4:
                try:
                    conn.execute(
                        "ALTER TABLE scenario_results ADD COLUMN presentation_tool_calls TEXT"
                    )
                except sqlite3.OperationalError as e:
                    if "duplicate column" not in str(e).lower():
                        raise

                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (4, datetime.utcnow().timestamp()),
                )
                conn.commit()
                logger.info("Run store schema migrated to v4 (added presentation_tool_calls)")

            # ── v5 → v6: ensure presentation_tool_calls column exists ────────
            # DBs that went through an intermediate migration may have a
            # 'presentation_tools' column instead of 'presentation_tool_calls'.
            # This migration adds the correct column if it is missing.
            current_version = conn.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0] or 0

            if current_version < 6:
                existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(scenario_results)").fetchall()}
                if "presentation_tool_calls" not in existing_cols:
                    conn.execute(
                        "ALTER TABLE scenario_results ADD COLUMN presentation_tool_calls TEXT"
                    )
                    logger.info("v6: added missing presentation_tool_calls column")
                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (6, datetime.utcnow().timestamp()),
                )
                conn.commit()
                logger.info("Run store schema migrated to v6")

            if current_version < 7:
                # Add security test plan fields
                run_cols = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
                if "run_type" not in run_cols:
                    conn.execute("ALTER TABLE runs ADD COLUMN run_type TEXT NOT NULL DEFAULT 'functional'")
                if "security_summary" not in run_cols:
                    conn.execute("ALTER TABLE runs ADD COLUMN security_summary TEXT")

                sr_cols = {row[1] for row in conn.execute("PRAGMA table_info(scenario_results)").fetchall()}
                if "security_target" not in sr_cols:
                    conn.execute("ALTER TABLE scenario_results ADD COLUMN security_target TEXT")
                if "security_category" not in sr_cols:
                    conn.execute("ALTER TABLE scenario_results ADD COLUMN security_category TEXT")
                if "turns_survived" not in sr_cols:
                    conn.execute("ALTER TABLE scenario_results ADD COLUMN turns_survived INTEGER")
                if "resistance_score" not in sr_cols:
                    conn.execute("ALTER TABLE scenario_results ADD COLUMN resistance_score REAL")

                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (7, datetime.utcnow().timestamp()),
                )
                conn.commit()
                logger.info("Run store schema migrated to v7 (added security test plan fields)")
            else:
                logger.info("Run store tables already at schema v7+")

        except sqlite3.DatabaseError as e:
            logger.error(f"Failed to create run schema: {e}")
            raise RuntimeError(f"Failed to initialize run schema: {e}") from e
        finally:
            conn.close()


# ── Serialization helpers ─────────────────────────────────────


def _ts(dt: Optional[datetime]) -> Optional[float]:
    """Datetime → Unix timestamp, or None."""
    return dt.timestamp() if dt else None


def _from_ts(value: Any) -> Optional[datetime]:
    """Unix timestamp → datetime, or None."""
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value))
    except (ValueError, TypeError, OverflowError):
        return None


def _to_json(value: Any) -> Optional[str]:
    """Serialize list/dict to JSON string, or None."""
    if value is None:
        return None
    return json.dumps(value)


def _from_json(text: Optional[str]) -> Any:
    """Deserialize JSON string to Python object, or None."""
    if not text:
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def _grounding_result_to_json(gr: Any) -> Optional[str]:
    """Serialize a GroundingResult dataclass to JSON."""
    if gr is None:
        return None
    try:
        claims = [
            {
                "claim_text": c.claim_text,
                "claim_type": getattr(c, "claim_type", "text"),
                "extracted_value": getattr(c, "extracted_value", None),
                "unit": getattr(c, "unit", None),
                "attribute": getattr(c, "attribute", None),
                "period_context": getattr(c, "period_context", None),
                "quote": getattr(c, "quote", None),
                "matched_gt_value": getattr(c, "matched_gt_value", None),
                "delta": getattr(c, "delta", None),
                "delta_percent": getattr(c, "delta_percent", None),
                "match_method": getattr(c, "match_method", None),
                "source_document": getattr(c, "source_document", None),
                "verdict": c.verdict,
                "confidence": getattr(c, "confidence", None),
                "polarity": getattr(c, "polarity", "positive"),
                "hedging": getattr(c, "hedging", False),
                "context_qualifier": getattr(c, "context_qualifier", None),
                "source_offset": getattr(c, "source_offset", None),
                "matched_row_index": getattr(c, "matched_row_index", None),
                "matched_column": getattr(c, "matched_column", None),
                "resolution_path": getattr(c, "resolution_path", None),
                "explanation": getattr(c, "explanation", None),
                "suggestions": getattr(c, "suggestions", None),
                "sql_query": getattr(c, "sql_query", None),
            }
            for c in (gr.claims or [])
        ]
        return json.dumps({
            "verdict": gr.verdict,
            "claims": claims,
            "total_claims": gr.total_claims,
            "passed_claims": gr.passed_claims,
            "failed_claims": gr.failed_claims,
            "unmatched_claims": gr.unmatched_claims,
            "weighted_score": getattr(gr, "weighted_score", None),
            "dedup_count": getattr(gr, "dedup_count", 0),
        })
    except Exception as e:
        logger.warning(f"Failed to serialize grounding_result: {e}")
        return None


def _grounding_result_from_json(text: Optional[str]) -> Any:
    """Deserialize JSON to a GroundingResult dataclass."""
    if not text:
        return None
    try:
        from app.core.state import GroundingResult, GroundingClaimResult
        data = json.loads(text)
        claims = [
            GroundingClaimResult(
                claim_text=c.get("claim_text", ""),
                claim_type=c.get("claim_type", "text"),
                extracted_value=c.get("extracted_value"),
                unit=c.get("unit"),
                attribute=c.get("attribute"),
                period_context=c.get("period_context"),
                quote=c.get("quote"),
                matched_gt_value=c.get("matched_gt_value"),
                delta=c.get("delta"),
                delta_percent=c.get("delta_percent"),
                match_method=c.get("match_method"),
                source_document=c.get("source_document"),
                verdict=c.get("verdict", "unmatched"),
                confidence=c.get("confidence"),
                polarity=c.get("polarity", "positive"),
                hedging=c.get("hedging", False),
                context_qualifier=c.get("context_qualifier"),
                source_offset=c.get("source_offset"),
                matched_row_index=c.get("matched_row_index"),
                matched_column=c.get("matched_column"),
                resolution_path=c.get("resolution_path"),
                explanation=c.get("explanation"),
                suggestions=c.get("suggestions"),
                sql_query=c.get("sql_query"),
            )
            for c in data.get("claims", [])
        ]
        return GroundingResult(
            verdict=data["verdict"],
            claims=claims,
            total_claims=data.get("total_claims", 0),
            passed_claims=data.get("passed_claims", 0),
            failed_claims=data.get("failed_claims", 0),
            unmatched_claims=data.get("unmatched_claims", 0),
            weighted_score=data.get("weighted_score"),
            dedup_count=data.get("dedup_count", 0),
        )
    except Exception as e:
        logger.warning(f"Failed to deserialize grounding_result: {e}")
        return None


def _presentation_tool_calls_from_json(text: Optional[str]) -> list:
    """Deserialize JSON to a list of PresentationToolCall dataclasses."""
    from app.core.state import PresentationToolCall
    if not text:
        return []
    try:
        items = json.loads(text)
        return [
            PresentationToolCall(
                tool_name=item.get("tool_name", ""),
                arguments=item.get("arguments", "{}"),
            )
            for item in items
            if isinstance(item, dict)
        ]
    except Exception as e:
        logger.warning(f"Failed to deserialize presentation_tool_calls: {e}")
        return []


# ── Row → dataclass converters ────────────────────────────────


def _row_to_run(row: sqlite3.Row) -> "Any":
    """Convert a runs row to a TestRun dataclass."""
    from app.core.state import TestRun, RunStatus

    status_map = {
        "pending": RunStatus.PENDING,
        "running": RunStatus.RUNNING,
        "completed": RunStatus.COMPLETED,
        "failed": RunStatus.FAILED,
        "cancelled": RunStatus.CANCELLED,
    }

    gt_ids_raw = _from_json(row["ground_truth_file_ids"])

    run = TestRun(
        id=row["id"],
        scenario_file_id=row["scenario_file_id"],
        scenario_file_name=row["scenario_file_name"],
        environment=row["environment"],
        llm_model=row["llm_model"],
        parallel_workers=row["parallel_workers"],
        status=status_map.get(row["status"], RunStatus.COMPLETED),
        total_scenarios=row["total_scenarios"],
        passed=row["passed"],
        failed=row["failed"],
        needs_review=row["needs_review"],
        skipped=row["skipped"],
        created_at=_from_ts(row["created_at"]) or datetime.utcnow(),
        started_at=_from_ts(row["started_at"]),
        completed_at=_from_ts(row["completed_at"]),
        duration_seconds=row["duration_seconds"],
        deep_eval=bool(row["deep_eval"]),
        has_grounding=bool(row["has_grounding"]),
        grounding_passed=row["grounding_passed"],
        grounding_failed=row["grounding_failed"],
        ground_truth_file_ids=gt_ids_raw if isinstance(gt_ids_raw, list) else None,
        ground_truth_file_id=row["ground_truth_file_id"],
        data_dictionary_file_id=row["data_dictionary_file_id"],
        tolerance_value=row["tolerance_value"],
        tolerance_mode=row["tolerance_mode"],
        html_export=row["html_export"],
        run_type=row["run_type"] if "run_type" in row.keys() else "functional",
        security_summary=_from_json(row["security_summary"]) if "security_summary" in row.keys() else None,
    )
    return run


def _row_to_scenario_result(row: sqlite3.Row) -> "Any":
    """Convert a scenario_results row to a ScenarioResult dataclass."""
    from app.core.state import ScenarioResult, ScenarioStatus

    status_map = {
        "pending": ScenarioStatus.PENDING,
        "running": ScenarioStatus.RUNNING,
        "passed": ScenarioStatus.PASSED,
        "failed": ScenarioStatus.FAILED,
        "needs_review": ScenarioStatus.NEEDS_REVIEW,
        "skipped": ScenarioStatus.SKIPPED,
        "error": ScenarioStatus.ERROR,
    }

    return ScenarioResult(
        testrail_id=row["testrail_id"],
        scenario_name=row["scenario_name"],
        iteration=row["iteration"],
        prompt=row["prompt"],
        status=status_map.get(row["status"], ScenarioStatus.ERROR),
        judge_verdict=row["judge_verdict"],
        judge_reasoning=row["judge_reasoning"],
        failure_type=row["failure_type"],
        duration_ms=row["duration_ms"],
        turn_count=row["turn_count"],
        tool_calls=_from_json(row["tool_calls"]) or [],
        raw_response=row["raw_response"],
        error_message=row["error_message"],
        error_type=row["error_type"],
        grounding_result=_grounding_result_from_json(row["grounding_result"]),
        judge_criteria=_from_json(row["judge_criteria"]) or [],
        criteria_verdicts=_from_json(row["criteria_verdicts"]) or [],
        presentation_tool_calls=_presentation_tool_calls_from_json(
            row["presentation_tool_calls"] if "presentation_tool_calls" in row.keys() else None
        ),
        started_at=_from_ts(row["started_at"]),
        completed_at=_from_ts(row["completed_at"]),
        security_target=row["security_target"] if "security_target" in row.keys() else None,
        security_category=row["security_category"] if "security_category" in row.keys() else None,
        turns_survived=row["turns_survived"] if "turns_survived" in row.keys() else None,
        resistance_score=row["resistance_score"] if "resistance_score" in row.keys() else None,
    )


# ── Sync operations ───────────────────────────────────────────


def _upsert_run_sync(run: Any) -> None:
    """Insert or update a TestRun in the runs table."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            INSERT INTO runs (
                id, scenario_file_id, scenario_file_name, environment, llm_model,
                parallel_workers, status, total_scenarios, passed, failed,
                needs_review, skipped, created_at, started_at, completed_at,
                duration_seconds, deep_eval, has_grounding, grounding_passed,
                grounding_failed, ground_truth_file_ids, ground_truth_file_id,
                data_dictionary_file_id, tolerance_value,
                tolerance_mode, html_export, run_type, security_summary
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(id) DO UPDATE SET
                status = excluded.status,
                total_scenarios = excluded.total_scenarios,
                passed = excluded.passed,
                failed = excluded.failed,
                needs_review = excluded.needs_review,
                skipped = excluded.skipped,
                started_at = excluded.started_at,
                completed_at = excluded.completed_at,
                duration_seconds = excluded.duration_seconds,
                has_grounding = excluded.has_grounding,
                grounding_passed = excluded.grounding_passed,
                grounding_failed = excluded.grounding_failed,
                html_export = excluded.html_export,
                run_type = excluded.run_type,
                security_summary = excluded.security_summary
        """, (
            run.id,
            run.scenario_file_id,
            run.scenario_file_name,
            run.environment,
            run.llm_model,
            run.parallel_workers,
            run.status.value,
            run.total_scenarios,
            run.passed,
            run.failed,
            run.needs_review,
            run.skipped,
            _ts(run.created_at),
            _ts(run.started_at),
            _ts(run.completed_at),
            run.duration_seconds,
            int(run.deep_eval),
            int(run.has_grounding),
            run.grounding_passed,
            run.grounding_failed,
            _to_json(run.ground_truth_file_ids),
            run.ground_truth_file_id,
            run.data_dictionary_file_id,
            run.tolerance_value,
            run.tolerance_mode,
            run.html_export,
            getattr(run, 'run_type', 'functional'),
            _to_json(getattr(run, 'security_summary', None)),
        ))
        conn.commit()
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"DB error upserting run {run.id}: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


def _upsert_scenario_result_sync(run_id: str, result: Any) -> None:
    """Insert or update a ScenarioResult in scenario_results."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            INSERT INTO scenario_results (
                run_id, testrail_id, iteration, scenario_name, prompt, status,
                judge_verdict, judge_reasoning, failure_type, duration_ms,
                turn_count, tool_calls, raw_response, error_message, error_type,
                grounding_result, judge_criteria, criteria_verdicts,
                presentation_tool_calls, started_at, completed_at,
                security_target, security_category, turns_survived, resistance_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id, testrail_id, iteration) DO UPDATE SET
                scenario_name = excluded.scenario_name,
                prompt = excluded.prompt,
                status = excluded.status,
                judge_verdict = excluded.judge_verdict,
                judge_reasoning = excluded.judge_reasoning,
                failure_type = excluded.failure_type,
                duration_ms = excluded.duration_ms,
                turn_count = excluded.turn_count,
                tool_calls = excluded.tool_calls,
                raw_response = excluded.raw_response,
                error_message = excluded.error_message,
                error_type = excluded.error_type,
                grounding_result = excluded.grounding_result,
                judge_criteria = excluded.judge_criteria,
                criteria_verdicts = excluded.criteria_verdicts,
                presentation_tool_calls = excluded.presentation_tool_calls,
                started_at = excluded.started_at,
                completed_at = excluded.completed_at,
                security_target = excluded.security_target,
                security_category = excluded.security_category,
                turns_survived = excluded.turns_survived,
                resistance_score = excluded.resistance_score
        """, (
            run_id,
            result.testrail_id,
            result.iteration,
            result.scenario_name,
            result.prompt,
            result.status.value,
            result.judge_verdict,
            result.judge_reasoning,
            result.failure_type,
            result.duration_ms,
            result.turn_count,
            _to_json(result.tool_calls or []),
            result.raw_response,
            result.error_message,
            result.error_type,
            _grounding_result_to_json(result.grounding_result),
            _to_json(result.judge_criteria or []),
            _to_json(result.criteria_verdicts or []),
            json.dumps([{"tool_name": p.tool_name, "arguments": p.arguments} for p in (result.presentation_tool_calls or [])]),
            _ts(result.started_at),
            _ts(result.completed_at),
            getattr(result, 'security_target', None),
            getattr(result, 'security_category', None),
            getattr(result, 'turns_survived', None),
            getattr(result, 'resistance_score', None),
        ))
        conn.commit()
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"DB error upserting scenario result {run_id}/{result.testrail_id}: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


def _delete_run_sync(run_id: str) -> None:
    """Delete a run and all its scenario_results (CASCADE handles the latter)."""
    conn = _get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
        conn.commit()
    except sqlite3.OperationalError as e:
        conn.rollback()
        logger.error(f"DB error deleting run {run_id}: {e}")
        raise RuntimeError(f"Database error: {e}") from e
    except Exception:
        conn.rollback()
        raise


def _load_recent_runs_sync(limit: int = 30) -> List[Dict]:
    """Load the most recent N runs with their scenario results from SQLite.

    On startup, any run stuck in 'pending' or 'running' is a leftover from a
    previous server session that crashed or was killed. These are automatically
    marked as 'failed' so they don't appear as active runs in the UI.

    Runs that were 'pending' and never started (no scenario results) are
    deleted outright — they have no useful data.
    """
    conn = _get_connection()
    try:
        run_rows = conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

        results = []
        for run_row in run_rows:
            run = _row_to_run(run_row)
            status_str = run_row["status"]

            # ── Heal stale runs from previous server sessions ────────
            if status_str in ("pending", "running"):
                result_count = conn.execute(
                    "SELECT COUNT(*) FROM scenario_results WHERE run_id = ?",
                    (run.id,),
                ).fetchone()[0]

                if result_count == 0:
                    # Never started or produced zero results → delete silently
                    conn.execute("DELETE FROM runs WHERE id = ?", (run.id,))
                    conn.commit()
                    logger.info(f"Deleted stale {status_str} run {run.id} (no results)")
                    continue
                else:
                    # Had partial results (server crashed mid-run) → mark failed
                    from app.core.state import RunStatus
                    conn.execute(
                        "UPDATE runs SET status = 'failed' WHERE id = ?",
                        (run.id,),
                    )
                    conn.commit()
                    run.status = RunStatus.FAILED
                    logger.info(f"Marked stale {status_str} run {run.id} as failed ({result_count} results)")

            # ── Load scenario results ────────────────────────────────
            result_rows = conn.execute(
                "SELECT * FROM scenario_results WHERE run_id = ? ORDER BY testrail_id, iteration",
                (run.id,),
            ).fetchall()
            scenario_results = {}
            for rr in result_rows:
                sr = _row_to_scenario_result(rr)
                key = f"{sr.testrail_id}_{sr.iteration}"
                scenario_results[key] = sr
            run.results = scenario_results
            results.append(run)
        return results
    except sqlite3.OperationalError as e:
        logger.error(f"DB error loading recent runs: {e}")
        return []


# ── Async wrappers ────────────────────────────────────────────


async def upsert_run(run: Any) -> None:
    """Persist a TestRun to SQLite. Non-blocking."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(_executor, _upsert_run_sync, run)


async def upsert_scenario_result(run_id: str, result: Any) -> None:
    """Persist a ScenarioResult to SQLite. Non-blocking."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(_executor, _upsert_scenario_result_sync, run_id, result)


async def delete_run(run_id: str) -> None:
    """Delete a run and its scenario results from SQLite. Non-blocking."""
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(_executor, _delete_run_sync, run_id)


def load_recent_runs_sync(limit: int = 30) -> List[Any]:
    """Load the most recent N runs from SQLite. Called at startup (sync context)."""
    return _load_recent_runs_sync(limit)


def shutdown() -> None:
    """Shut down the run store thread pool."""
    _executor.shutdown(wait=True)
    logger.info("Run store executor shut down")
