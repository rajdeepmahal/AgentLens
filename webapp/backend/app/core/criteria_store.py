"""
SQLite-backed Criteria Override Store

Persistent storage for shared judge criteria overrides on preloaded test plans.
When a user edits criteria for a test plan prompt and clicks "Save All", the
overrides are stored here. Next user who loads the same plan gets the CSV
baseline + DB overrides merged on top (last save wins).

Follows the same patterns as annotation_store.py:
  - Thread-local connections
  - ThreadPoolExecutor for non-blocking async operations
  - WAL journal mode, parameterized queries, BEGIN IMMEDIATE for writes
"""
import asyncio
import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Reuse the same DB file as annotations/runs
DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "..", "webapp_data",
)
DB_PATH = os.path.join(DB_DIR, "annotations.db")

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="criteria-db")
_local = threading.local()
_init_lock = threading.Lock()


def prompt_hash(prompt_text: str) -> str:
    """Compute a stable hash for a prompt text.

    Normalization: strip whitespace + lowercase, so minor formatting
    differences don't create separate override entries.
    """
    normalized = prompt_text.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _get_connection() -> sqlite3.Connection:
    """Get or create a thread-local SQLite connection."""
    conn = getattr(_local, "conn", None)
    if conn is not None:
        try:
            if conn.in_transaction:
                conn.rollback()
            conn.execute("SELECT 1")
            return conn
        except sqlite3.Error:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            _local.conn = None

    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    _local.conn = conn
    return conn


# ── Schema ────────────────────────────────────────────────────


def init_criteria_table() -> None:
    """Create the criteria_overrides table if it doesn't exist."""
    with _init_lock:
        conn = _get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS criteria_overrides (
                test_plan_filename TEXT NOT NULL,
                prompt_hash        TEXT NOT NULL,
                prompt_text        TEXT NOT NULL DEFAULT '',
                criteria_json      TEXT NOT NULL,
                expected_tool      TEXT NOT NULL DEFAULT '',
                updated_at         REAL NOT NULL,
                updated_by         TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (test_plan_filename, prompt_hash)
            )
        """)
        # Migration: add expected_tool column if table existed before this change
        try:
            conn.execute("ALTER TABLE criteria_overrides ADD COLUMN expected_tool TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError:
            pass  # column already exists
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_criteria_overrides_filename
            ON criteria_overrides(test_plan_filename)
        """)
        logger.info("criteria_overrides table initialized")


# ── Sync operations (run in thread pool) ──────────────────────


def _get_overrides_sync(filename: str) -> Dict[str, Dict[str, Any]]:
    """Return all overrides for a test plan as {prompt_hash: {criteria, expected_tool}}."""
    conn = _get_connection()
    cursor = conn.execute(
        "SELECT prompt_hash, criteria_json, expected_tool FROM criteria_overrides "
        "WHERE test_plan_filename = ?",
        (filename,),
    )
    result: Dict[str, Dict[str, Any]] = {}
    for row in cursor.fetchall():
        try:
            result[row["prompt_hash"]] = {
                "criteria": json.loads(row["criteria_json"]),
                "expected_tool": row["expected_tool"] or "",
            }
        except (json.JSONDecodeError, TypeError):
            logger.warning("Corrupt criteria_json for %s/%s", filename, row["prompt_hash"])
    return result


def _upsert_overrides_sync(
    filename: str,
    overrides: List[Dict[str, Any]],
) -> int:
    """Upsert a batch of criteria overrides. Returns count of rows saved."""
    conn = _get_connection()
    saved = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for item in overrides:
            ph = item["prompt_hash"]
            criteria = item["criteria"]
            expected_tool = item.get("expected_tool", "")
            prompt_text = item.get("prompt_text", "")
            updated_by = item.get("updated_by", "")
            conn.execute(
                """
                INSERT INTO criteria_overrides
                    (test_plan_filename, prompt_hash, prompt_text, criteria_json, expected_tool, updated_at, updated_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(test_plan_filename, prompt_hash) DO UPDATE SET
                    criteria_json  = excluded.criteria_json,
                    expected_tool  = excluded.expected_tool,
                    prompt_text    = excluded.prompt_text,
                    updated_at     = excluded.updated_at,
                    updated_by     = excluded.updated_by
                """,
                (filename, ph, prompt_text, json.dumps(criteria), expected_tool, time.time(), updated_by),
            )
            saved += 1
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return saved


def _delete_override_sync(filename: str, ph: str) -> bool:
    """Delete a single override. Returns True if a row was deleted."""
    conn = _get_connection()
    conn.execute("BEGIN IMMEDIATE")
    try:
        cursor = conn.execute(
            "DELETE FROM criteria_overrides WHERE test_plan_filename = ? AND prompt_hash = ?",
            (filename, ph),
        )
        conn.execute("COMMIT")
        return cursor.rowcount > 0
    except Exception:
        conn.execute("ROLLBACK")
        raise


# ── Async wrappers ────────────────────────────────────────────


async def get_overrides(filename: str) -> Dict[str, Dict[str, Any]]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _get_overrides_sync, filename)


async def upsert_overrides(filename: str, overrides: List[Dict[str, Any]]) -> int:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _upsert_overrides_sync, filename, overrides)


async def delete_override(filename: str, ph: str) -> bool:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _delete_override_sync, filename, ph)
